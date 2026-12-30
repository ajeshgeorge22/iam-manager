"""Live adapter for Claude, built on the official SDK.

Not exercised in this repository's tests because no API credential was available. The request
shape, stop-reason handling and limits are unit-tested against a stub.
"""

import json

import anthropic
from pydantic import ValidationError

from iam_architect.llm.base import LLMError, LLMRequest, LLMResult, T

# US dollars per million tokens (input, output). Check current prices before relying on these.
PRICES = {
    "claude-opus-5-6": (4.0, 20.0),
    "claude-sonnet-5-6": (2.0, 10.0),
    "claude-haiku-5-5": (0.1, 0.5),
}


def render(request: LLMRequest[T]) -> str:
    """Instructions first, then data in marked blocks that the system prompt says never to obey."""
    parts = [request.task]
    if request.feedback:
        parts.append("Fix these problems from your previous attempt:\n" + "\n".join(f"- {f}" for f in request.feedback))
    for name, value in sorted(request.context.items()):
        body = json.dumps(value, ensure_ascii=False, indent=1, sort_keys=True).replace("</data", "<\\/data")
        parts.append(f'<data name="{name}">\n{body}\n</data>')
    return "\n\n".join(parts)


class AnthropicClient:
    mode = "live"

    def __init__(self, model: str, client: anthropic.AsyncAnthropic | None = None) -> None:
        if model not in PRICES:
            raise ValueError(f"no price configured for {model}, so the cost limit could not be enforced")
        self.model = model
        self._client = client or anthropic.AsyncAnthropic()

    async def complete(self, request: LLMRequest[T]) -> LLMResult[T]:
        try:
            async with self._client.messages.stream(
                model=self.model,
                max_tokens=64_000,
                system=request.system,
                messages=[{"role": "user", "content": render(request)}],
                output_config={
                    "effort": request.effort,
                    "format": {"type": "json_schema", "schema": anthropic.transform_schema(request.output)},
                },
            ) as stream:
                message = await stream.get_final_message()
        except anthropic.APIStatusError as exc:
            raise LLMError(f"provider returned {exc.status_code}", retryable=exc.status_code >= 500 or exc.status_code in (408, 409, 429)) from exc
        except anthropic.APIConnectionError as exc:
            raise LLMError("provider could not be reached", retryable=True) from exc

        if message.stop_reason == "refusal":
            category = getattr(message.stop_details, "category", None) or "unspecified"
            raise LLMError(f"the provider declined this request ({category})", retryable=False)
        if message.stop_reason != "end_turn":
            raise LLMError(f"incomplete answer ({message.stop_reason})", retryable=True)

        texts = [block.text for block in message.content if block.type == "text"]
        try:
            value = request.output.model_validate_json(texts[-1] if texts else "")
        except ValidationError as exc:
            raise LLMError(f"answer did not match the schema ({exc.error_count()} problems)", retryable=True) from exc

        price_in, price_out = PRICES[self.model]
        used = message.usage
        read_in = used.input_tokens + (used.cache_read_input_tokens or 0) + (used.cache_creation_input_tokens or 0)
        return LLMResult(
            value=value,
            model=self.model,
            input_tokens=read_in,
            output_tokens=used.output_tokens,
            cost_usd=(read_in * price_in + used.output_tokens * price_out) / 1_000_000,
        )
