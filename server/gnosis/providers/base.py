from collections.abc import AsyncIterator
from dataclasses import dataclass
from typing import Protocol


class ProviderError(Exception):
    kind = "provider_error"


class ProviderNotRunning(ProviderError):
    kind = "not_running"


class ModelNotInstalled(ProviderError):
    kind = "model_missing"


class ProviderTimeout(ProviderError):
    kind = "timeout"


class OutOfMemory(ProviderError):
    kind = "out_of_memory"


@dataclass(frozen=True)
class ModelInfo:
    name: str
    digest: str
    size: int


@dataclass(frozen=True)
class Usage:
    prompt_tokens: int
    output_tokens: int
    total_duration_ms: int
    load_duration_ms: int
    eval_duration_ms: int


@dataclass(frozen=True)
class StreamChunk:
    text: str = ""
    done: bool = False
    usage: Usage | None = None


class ProviderAdapter(Protocol):
    async def list_models(self) -> list[ModelInfo]: ...

    async def get_capabilities(self, model: str) -> frozenset[str]: ...

    def chat_stream(
        self,
        model: str,
        messages: list[dict[str, str]],
        options: dict[str, object] | None = None,
    ) -> AsyncIterator[StreamChunk]: ...

    async def embed(self, model: str, inputs: list[str]) -> list[list[float]]: ...

    def map_errors(self, status_code: int, body: str) -> ProviderError: ...
