"""A stand-in for a live model, used because no LLM credential is available.

It returns prepared expert content shaped by the words of the request. It does not reason, and
the interface labels every run that uses it. Two first drafts contain deliberate mistakes so
that the correction loops run for real:

- the first authorization policy lets a store manager read other regions, which the
  human-written invariant tests catch;
- if the request asks for SMS as a fallback, the first authentication design includes it, which
  a design rule blocks.
"""

import asyncio
import hashlib

from iam_architect.llm import scripted_content as content
from iam_architect.llm.base import LLMError, LLMRequest, LLMResult, T


class ScriptedClient:
    mode = "scripted"
    model = "scripted-expert-1"

    def __init__(self, delay_seconds: float = 0.0) -> None:
        self._delay = delay_seconds

    async def complete(self, request: LLMRequest[T]) -> LLMResult[T]:
        if self._delay:
            spread = int(hashlib.sha256(request.role.encode()).hexdigest()[:4], 16) / 0xFFFF
            await asyncio.sleep(self._delay * (0.6 + 0.8 * spread))
        try:
            build = content.BUILDERS[request.output.__name__]
        except KeyError:
            raise LLMError(f"no script for {request.output.__name__}", retryable=False) from None
        data = build(content.Brief.from_context(request.context, request.feedback))
        return LLMResult(value=request.output.model_validate(data), model=self.model)
