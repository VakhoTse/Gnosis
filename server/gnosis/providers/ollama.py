import json
from collections.abc import AsyncIterator, Sequence

import httpx

from gnosis.providers.base import (
    ModelInfo,
    ModelNotInstalled,
    OutOfMemory,
    ProviderError,
    ProviderNotRunning,
    ProviderRateLimited,
    ProviderTimeout,
    StreamChunk,
    ToolCall,
    ToolSpec,
    Usage,
)

_NS_PER_MS = 1_000_000


class OllamaAdapter:
    provider = "ollama"

    def __init__(
        self,
        base_url: str = "http://127.0.0.1:11434",
        client: httpx.AsyncClient | None = None,
        timeout: float = 180.0,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self._owns_client = client is None
        self._client = client or httpx.AsyncClient(timeout=httpx.Timeout(timeout, connect=2.0))

    async def aclose(self) -> None:
        if self._owns_client:
            await self._client.aclose()

    def _url(self, path: str) -> str:
        return f"{self.base_url}{path}"

    def _transport_error(self, exc: httpx.HTTPError) -> ProviderError:
        if isinstance(exc, httpx.TimeoutException):
            return ProviderTimeout(f"Ollama timed out at {self.base_url}")
        return ProviderNotRunning(f"Ollama is not running at {self.base_url}")

    async def _post_json(self, path: str, payload: dict[str, object]) -> object:
        try:
            response = await self._client.post(self._url(path), json=payload)
        except httpx.HTTPError as exc:
            raise self._transport_error(exc) from exc
        if response.status_code >= 400:
            raise self.map_errors(response.status_code, response.text)
        return response.json()

    async def list_models(self) -> list[ModelInfo]:
        try:
            response = await self._client.get(self._url("/api/tags"))
        except httpx.HTTPError as exc:
            raise self._transport_error(exc) from exc
        if response.status_code >= 400:
            raise self.map_errors(response.status_code, response.text)
        models = response.json().get("models", [])
        return [ModelInfo(name=m["name"], digest=m["digest"], size=m["size"]) for m in models]

    async def get_capabilities(self, model: str) -> frozenset[str]:
        body = await self._post_json("/api/show", {"model": model})
        assert isinstance(body, dict)
        raw = body.get("capabilities", [])
        return frozenset("tool_calling" if name == "tools" else name for name in raw)

    async def embed(self, model: str, inputs: list[str]) -> list[list[float]]:
        body = await self._post_json("/api/embed", {"model": model, "input": inputs})
        assert isinstance(body, dict)
        return [[float(x) for x in row] for row in body.get("embeddings", [])]

    def _map_messages(self, messages: list[dict[str, object]]) -> list[dict[str, object]]:
        mapped: list[dict[str, object]] = []
        for message in messages:
            role = message.get("role")
            entry: dict[str, object] = {
                "role": role,
                "content": message.get("content", ""),
            }
            if role == "assistant" and message.get("tool_calls"):
                entry["tool_calls"] = [
                    {
                        "function": {
                            "name": call["name"],
                            "arguments": call.get("arguments", {}),
                        }
                    }
                    for call in message["tool_calls"]
                ]
            if role == "tool" and message.get("name"):
                entry["tool_name"] = message["name"]
            mapped.append(entry)
        return mapped

    def _tool_specs(self, tools: Sequence[ToolSpec]) -> list[dict[str, object]]:
        return [
            {
                "type": "function",
                "function": {
                    "name": tool.name,
                    "description": tool.description,
                    "parameters": tool.parameters,
                },
            }
            for tool in tools
        ]

    async def chat_stream(
        self,
        model: str,
        messages: list[dict[str, object]],
        options: dict[str, object] | None = None,
        tools: Sequence[ToolSpec] | None = None,
    ) -> AsyncIterator[StreamChunk]:
        payload: dict[str, object] = {
            "model": model,
            "messages": self._map_messages(messages),
            "stream": True,
        }
        if options:
            payload["options"] = options
        if tools:
            payload["tools"] = self._tool_specs(tools)
        try:
            async with self._client.stream(
                "POST", self._url("/api/chat"), json=payload
            ) as response:
                if response.status_code >= 400:
                    body = (await response.aread()).decode(errors="replace")
                    raise self.map_errors(response.status_code, body)
                async for line in response.aiter_lines():
                    if not line.strip():
                        continue
                    data = json.loads(line)
                    if "error" in data:
                        raise self.map_errors(500, str(data["error"]))
                    message = data.get("message") or {}
                    text = message.get("content", "")
                    if text:
                        yield StreamChunk(text=text)
                    for call in message.get("tool_calls") or []:
                        function = call.get("function") or {}
                        name = function.get("name")
                        if not name:
                            continue
                        arguments = function.get("arguments") or {}
                        if isinstance(arguments, str):
                            try:
                                arguments = json.loads(arguments)
                            except json.JSONDecodeError:
                                arguments = {}
                        if not isinstance(arguments, dict):
                            arguments = {}
                        yield StreamChunk(
                            tool_call=ToolCall(
                                name=str(name),
                                arguments=arguments,
                                id=call.get("id"),
                            )
                        )
                    if data.get("done"):
                        usage = Usage(
                            prompt_tokens=int(data.get("prompt_eval_count", 0)),
                            output_tokens=int(data.get("eval_count", 0)),
                            total_duration_ms=int(data.get("total_duration", 0)) // _NS_PER_MS,
                            load_duration_ms=int(data.get("load_duration", 0)) // _NS_PER_MS,
                            eval_duration_ms=int(data.get("eval_duration", 0)) // _NS_PER_MS,
                        )
                        yield StreamChunk(done=True, usage=usage)
        except httpx.HTTPError as exc:
            raise self._transport_error(exc) from exc

    def map_errors(self, status_code: int, body: str) -> ProviderError:
        text = body.lower()
        if "out of memory" in text or "not enough memory" in text or "system memory" in text:
            return OutOfMemory(body)
        if "timed out" in text or "timeout" in text:
            return ProviderTimeout(body)
        if status_code == 429 or "rate limit" in text:
            return ProviderRateLimited(body)
        if status_code == 404 or ("model" in text and "not found" in text):
            return ModelNotInstalled(body)
        return ProviderError(body)
