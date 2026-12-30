"""The only way agents reach a model. Provider details stay inside the adapters."""

from dataclasses import dataclass, field
from typing import Any, Generic, Literal, Protocol, TypeVar

from pydantic import BaseModel

T = TypeVar("T", bound=BaseModel)
Effort = Literal["low", "medium", "high"]


@dataclass(frozen=True)
class LLMRequest(Generic[T]):
    role: str
    system: str
    # Trusted instructions for this call.
    task: str
    # Data the model may use. User text, documents and tool results are untrusted.
    context: dict[str, Any]
    output: type[T]
    effort: Effort = "medium"
    # What was wrong with the previous attempt, if there was one.
    feedback: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class LLMResult(Generic[T]):
    value: T
    model: str
    input_tokens: int = 0
    output_tokens: int = 0
    cost_usd: float = 0.0


class LLMError(Exception):
    """The model gave no usable answer. `retryable` says whether asking again could help."""

    def __init__(self, reason: str, *, retryable: bool) -> None:
        super().__init__(reason)
        self.reason = reason
        self.retryable = retryable


class LLMClient(Protocol):
    mode: str
    model: str

    async def complete(self, request: LLMRequest[T]) -> LLMResult[T]: ...


def get_client() -> LLMClient:
    from iam_architect.core.config import settings

    if settings().llm_provider == "anthropic":
        from iam_architect.llm.anthropic_client import AnthropicClient

        return AnthropicClient(settings().llm_model)
    from iam_architect.llm.scripted import ScriptedClient

    return ScriptedClient(settings().scripted_delay_seconds)
