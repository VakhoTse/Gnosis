import json
from collections.abc import AsyncIterator, Callable, Sequence
from urllib.parse import quote

import httpx

from gnosis.providers.base import (
    ModelInfo,
    ModelNotInstalled,
    ProviderError,
    ProviderKeyMissing,
    ProviderKeyRejected,
    ProviderRateLimited,
    ProviderTimeout,
    ProviderUnavailable,
    StreamChunk,
    ToolCall,
    ToolSpec,
    Usage,
)

PROVIDER_NAME = "Gemini"


class GeminiAdapter:
    provider = "gemini"

    def __init__(
        self,
        key_loader: Callable[[], str | None],
        base_url: str = "https://generativelanguage.googleapis.com",
        client: httpx.AsyncClient | None = None,
        timeout: float = 180.0,
        api_version: str = "v1beta",
        embed_dimensions: int | None = 768,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.api_version = api_version
        self.embed_dimensions = embed_dimensions
        self._key_loader = key_loader
        self._owns_client = client is None
        self._client = client or httpx.AsyncClient(timeout=httpx.Timeout(timeout, connect=2.0))

    async def aclose(self) -> None:
        if self._owns_client:
            await self._client.aclose()

    def _url(self, path: str) -> str:
        return f"{self.base_url}/{self.api_version}{path}"

    def _model_path(self, model: str, suffix: str) -> str:
        return f"/models/{quote(model, safe='.-_')}:{suffix}"

    def _require_key(self) -> str:
        key = self._key_loader()
        if key is None or not key.strip():
            raise ProviderKeyMissing(
                f"{PROVIDER_NAME} API key is missing. Add or update the key in Gnosis settings."
            )
        return key.strip()

    def _transport_error(self, exc: httpx.HTTPError) -> ProviderError:
        if isinstance(exc, httpx.TimeoutException):
            return ProviderTimeout(f"{PROVIDER_NAME} timed out")
        return ProviderUnavailable(f"Could not reach {PROVIDER_NAME}")

    async def _request_json(
        self,
        method: str,
        path: str,
        *,
        payload: dict[str, object] | None = None,
        params: dict[str, object] | None = None,
    ) -> object:
        key = self._require_key()
        try:
            response = await self._client.request(
                method,
                self._url(path),
                json=payload,
                params=params,
                headers={"x-goog-api-key": key},
            )
        except httpx.HTTPError as exc:
            raise self._transport_error(exc) from exc
        if response.status_code >= 400:
            raise self.map_errors(response.status_code, response.text)
        return response.json()

    async def list_models(self) -> list[ModelInfo]:
        models: list[ModelInfo] = []
        page_token: str | None = None
        while True:
            params: dict[str, object] = {"pageSize": 1000}
            if page_token:
                params["pageToken"] = page_token
            body = await self._request_json("GET", "/models", params=params)
            if not isinstance(body, dict):
                break
            for item in body.get("models", []):
                name = str(item.get("name", "")).removeprefix("models/")
                if not name:
                    continue
                models.append(
                    ModelInfo(
                        name=name,
                        digest=str(item.get("version", "")),
                        size=0,
                    )
                )
            page_token = body.get("nextPageToken")
            if not page_token:
                break
        return models

    async def get_capabilities(self, model: str) -> frozenset[str]:
        path = f"/models/{quote(model, safe='.-_')}"
        body = await self._request_json("GET", path)
        methods = body.get("supportedGenerationMethods", []) if isinstance(body, dict) else []
        caps: set[str] = set()
        if "generateContent" in methods:
            caps.update({"completion", "tool_calling"})
        if "batchEmbedContents" in methods or "embedContent" in methods:
            caps.add("embedding")
        return frozenset(caps)

    def _response_object(self, text: str) -> dict[str, object]:
        try:
            parsed = json.loads(text)
        except json.JSONDecodeError:
            return {"result": text}
        if isinstance(parsed, dict):
            return parsed
        return {"result": parsed}

    def _build_request(
        self,
        messages: list[dict[str, object]],
        options: dict[str, object] | None,
        tools: Sequence[ToolSpec] | None,
    ) -> dict[str, object]:
        system_parts: list[str] = []
        contents: list[dict[str, object]] = []
        for message in messages:
            role = message.get("role")
            content = str(message.get("content", ""))
            if role == "system":
                if content.strip():
                    system_parts.append(content)
            elif role == "user":
                contents.append({"role": "user", "parts": [{"text": content}]})
            elif role == "assistant":
                parts: list[dict[str, object]] = []
                if content:
                    parts.append({"text": content})
                for call in message.get("tool_calls") or []:
                    function_call: dict[str, object] = {
                        "name": call["name"],
                        "args": call.get("arguments", {}),
                    }
                    if call.get("id"):
                        function_call["id"] = call["id"]
                    part: dict[str, object] = {"functionCall": function_call}
                    if call.get("thought_signature"):
                        part["thoughtSignature"] = call["thought_signature"]
                    parts.append(part)
                if not parts:
                    parts.append({"text": ""})
                contents.append({"role": "model", "parts": parts})
            elif role == "tool":
                name = message.get("name")
                if isinstance(name, str) and name:
                    function_response: dict[str, object] = {
                        "name": name,
                        "response": self._response_object(content),
                    }
                    if message.get("tool_call_id"):
                        function_response["id"] = message["tool_call_id"]
                    contents.append(
                        {"role": "user", "parts": [{"functionResponse": function_response}]}
                    )
                else:
                    contents.append({"role": "user", "parts": [{"text": content}]})
            else:
                raise ValueError(f"unsupported message role: {role}")
        body: dict[str, object] = {"contents": contents}
        if system_parts:
            body["systemInstruction"] = {"parts": [{"text": "\n\n".join(system_parts)}]}
        generation: dict[str, object] = {}
        if options:
            if "temperature" in options:
                generation["temperature"] = options["temperature"]
            if "seed" in options:
                generation["seed"] = options["seed"]
            if "max_output_tokens" in options:
                generation["maxOutputTokens"] = options["max_output_tokens"]
        if generation:
            body["generationConfig"] = generation
        if tools:
            body["tools"] = [
                {
                    "functionDeclarations": [
                        {
                            "name": tool.name,
                            "description": tool.description,
                            "parameters": tool.parameters,
                        }
                        for tool in tools
                    ]
                }
            ]
        return body

    async def chat_stream(
        self,
        model: str,
        messages: list[dict[str, object]],
        options: dict[str, object] | None = None,
        tools: Sequence[ToolSpec] | None = None,
    ) -> AsyncIterator[StreamChunk]:
        key = self._require_key()
        body = self._build_request(messages, options, tools)
        url = self._url(self._model_path(model, "streamGenerateContent"))
        usage: Usage | None = None
        try:
            async with self._client.stream(
                "POST",
                url,
                json=body,
                params={"alt": "sse"},
                headers={"x-goog-api-key": key},
            ) as response:
                if response.status_code >= 400:
                    raw = (await response.aread()).decode(errors="replace")
                    raise self.map_errors(response.status_code, raw)
                async for line in response.aiter_lines():
                    if not line.startswith("data:"):
                        continue
                    payload = line[5:].strip()
                    if not payload or payload == "[DONE]":
                        continue
                    data = json.loads(payload)
                    if "error" in data:
                        error = data["error"]
                        if isinstance(error, dict):
                            code = int(error.get("code", 500))
                            raw = json.dumps(error)
                        else:
                            code = 500
                            raw = str(error)
                        raise self.map_errors(code, raw)
                    metadata = data.get("usageMetadata")
                    if isinstance(metadata, dict):
                        usage = Usage(
                            prompt_tokens=int(metadata.get("promptTokenCount", 0)),
                            output_tokens=int(metadata.get("candidatesTokenCount", 0))
                            + int(metadata.get("thoughtsTokenCount", 0)),
                            total_duration_ms=0,
                            load_duration_ms=0,
                            eval_duration_ms=0,
                        )
                    for candidate in data.get("candidates") or []:
                        content = candidate.get("content") or {}
                        for part in content.get("parts") or []:
                            if part.get("thought"):
                                continue
                            text = part.get("text")
                            if text:
                                yield StreamChunk(text=text)
                            function_call = part.get("functionCall")
                            if isinstance(function_call, dict) and function_call.get("name"):
                                arguments = function_call.get("args") or {}
                                if not isinstance(arguments, dict):
                                    arguments = {}
                                signature = part.get("thoughtSignature")
                                yield StreamChunk(
                                    tool_call=ToolCall(
                                        name=str(function_call["name"]),
                                        arguments=arguments,
                                        id=function_call.get("id"),
                                        thought_signature=(
                                            signature if isinstance(signature, str) else None
                                        ),
                                    )
                                )
            yield StreamChunk(done=True, usage=usage)
        except httpx.HTTPError as exc:
            raise self._transport_error(exc) from exc

    async def embed(self, model: str, inputs: list[str]) -> list[list[float]]:
        if not inputs:
            return []
        requests: list[dict[str, object]] = []
        for text in inputs:
            request: dict[str, object] = {
                "model": f"models/{model}",
                "content": {"parts": [{"text": text}]},
            }
            if self.embed_dimensions is not None:
                request["outputDimensionality"] = self.embed_dimensions
            requests.append(request)
        body = await self._request_json(
            "POST",
            self._model_path(model, "batchEmbedContents"),
            payload={"requests": requests},
        )
        if not isinstance(body, dict):
            return []
        embeddings = []
        for item in body.get("embeddings", []):
            embeddings.append([float(x) for x in item.get("values", [])])
        return embeddings

    def map_errors(self, status_code: int, body: str) -> ProviderError:
        text = body.lower()
        if (
            status_code in (401, 403)
            or "api_key_invalid" in text
            or "api key not valid" in text
            or "api key expired" in text
            or "invalid api key" in text
            or "permission_denied" in text
            or "unauthenticated" in text
        ):
            return ProviderKeyRejected(
                f"{PROVIDER_NAME} rejected the API key. Update the key in provider settings."
            )
        if status_code == 429 or "resource_exhausted" in text or "rate limit" in text:
            return ProviderRateLimited(f"{PROVIDER_NAME} rate limit reached. Wait and try again.")
        if status_code == 404 or "not_found" in text or ("model" in text and "not found" in text):
            return ModelNotInstalled(f"{PROVIDER_NAME} model not available: {body}")
        if status_code in (408, 504) or "timeout" in text or "deadline_exceeded" in text:
            return ProviderTimeout(f"{PROVIDER_NAME} timed out: {body}")
        if status_code >= 500 or "unavailable" in text or "overloaded" in text:
            return ProviderUnavailable(f"{PROVIDER_NAME} is unavailable")
        return ProviderError(body or f"{PROVIDER_NAME} request failed with status {status_code}")
