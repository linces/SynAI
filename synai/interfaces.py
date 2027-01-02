from __future__ import annotations

from dataclasses import dataclass
from typing import Optional, Protocol


class SynAIExecutionError(RuntimeError):
    """Base typed exception for SynAI runtime execution failures."""


class ToolNotRegisteredError(SynAIExecutionError):
    """Raised when a TOOL node references an unregistered tool name."""


class ToolExecutionError(SynAIExecutionError):
    """Raised when a registered TOOL raises an exception during execution."""


class AllProvidersFailedError(SynAIExecutionError):
    """Raised when every candidate LLM provider or profile model fails."""


@dataclass
class ProviderResponse:
    """Uniform optional result returned by LLM providers with usage and cost."""

    content: str
    provider: str = ""
    model: str = ""
    input_tokens: Optional[int] = None
    output_tokens: Optional[int] = None
    cost_usd: Optional[float] = None
    duration_ms: Optional[float] = None
    call_id: str = ""


class LLMProvider(Protocol):
    """
    Protocol that any AI provider driver implements for SynAI.
    Drivers may return either a plain `str` or a `ProviderResponse`.
    """

    provider_name: str

    def is_available(self) -> bool:
        ...

    async def generate(self, prompt: str, model: str, **kwargs) -> str | ProviderResponse:
        ...

    async def get_embedding(self, text: str) -> Optional[list[float]]:
        ...
