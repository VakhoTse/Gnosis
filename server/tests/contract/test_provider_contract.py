import asyncio
import json
from collections.abc import AsyncIterator, Callable
from pathlib import Path

import httpx
import pytest

from gnosis.providers.base import (
    ProviderAdapter,
    ProviderRateLimited,
    ToolSpec,
)
from gnosis.providers.gemini import GeminiAdapter
from gnosis.providers.ollama import OllamaAdapter

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures"
PROVIDERS = ("ollama", "gemini")
CHAT_MODELS = {
    "ollama": "hf.co/adriandj3/Liquid-Fusion-VL-2B:Q4_K_M",
    "gemini": "gemini-3.5-flash-lite",
}
EMBED_MODELS = {
    "ollama": "nomic-embed-text:v1.5",
    "gemini": "gemini-embedding-001",
}
GEMINI_KEY = "test-key"
WEATHER_TOOL = ToolSpec(
    name="get_weather",
    description="Get the current weather for a city.",
    parameters={
        "type": "object",
        "properties": {"city": {"type": "string"}},
        "required": ["city"],
    },
)


def fixture(path: str) -> bytes:
    return (FIXTURES / path).read_bytes()


def ollama_handler(request: httpx.Request) -> httpx.Response:
    path = request.url.path
    if path == "/api/chat":
        payload = json.loads(request.content)
        messages = payload.get("messages")
        assert isinstance(messages, list)
        if any(message.get("role") == "tool" for message in messages):
            assistant = next(m for m in reversed(messages) if m.get("role") == "assistant")
            tool_message = next(m for m in reversed(messages) if m.get("role") == "tool")
            function = assistant["tool_calls"][0]["function"]
            assert function["name"] == "get_weather"
            assert function["arguments"] == {"city": "Tbilisi"}
            assert tool_message["tool_name"] == "get_weather"
            assert json.loads(tool_message["content"]) == {"temperature_c": 21}
            assert payload["tools"][0]["function"]["name"] == "get_weather"
            return httpx.Response(200, content=fixture("ollama/chat_tool_followup.ndjson"))
        if payload.get("tools"):
            assert payload["tools"][0]["function"]["name"] == "get_weather"
            assert payload["tools"][0]["function"]["parameters"]["required"] == ["city"]
            return httpx.Response(200, content=fixture("ollama/chat_tool_call.ndjson"))
        assert payload["stream"] is True
        return httpx.Response(200, content=fixture("ollama/chat_stream.ndjson"))
    if path == "/api/embed":
        payload = json.loads(request.content)
        assert payload["input"] == ["first", "second"]
        return httpx.Response(200, content=fixture("ollama/embed.json"))
    if path == "/api/tags":
        return httpx.Response(200, content=fixture("ollama/tags.json"))
    if path == "/api/show":
        return httpx.Response(200, content=fixture("ollama/show.json"))
    return httpx.Response(404, json={"error": "not found"})


def gemini_handler(request: httpx.Request) -> httpx.Response:
    assert request.headers.get("x-goog-api-key") == GEMINI_KEY
    path = request.url.path
    if request.method == "GET" and path == "/v1beta/models":
        return httpx.Response(200, content=fixture("gemini/models.json"))
    if request.method == "GET" and path == f"/v1beta/models/{CHAT_MODELS['gemini']}":
        return httpx.Response(200, content=fixture("gemini/model.json"))
    if request.method == "GET" and path == f"/v1beta/models/{EMBED_MODELS['gemini']}":
        return httpx.Response(200, content=fixture("gemini/embedding_model.json"))
    if path.endswith(":batchEmbedContents"):
        payload = json.loads(request.content)
        requests = payload.get("requests")
        assert isinstance(requests, list) and len(requests) == 2
        assert all(item.get("outputDimensionality") == 768 for item in requests)
        return httpx.Response(200, content=fixture("gemini/embed.json"))
    if path.endswith(":streamGenerateContent"):
        assert request.url.params.get("alt") == "sse"
        payload = json.loads(request.content)
        contents = payload.get("contents")
        assert isinstance(contents, list)
        parts = [part for content in contents for part in content.get("parts", [])]
        if any(isinstance(part, dict) and "functionResponse" in part for part in parts):
            responses = [
                part["functionResponse"]
                for part in parts
                if isinstance(part, dict) and "functionResponse" in part
            ]
            assert len(responses) == 1
            function_response = responses[0]
            assert function_response["name"] == "get_weather"
            assert function_response["id"] == "call_weather_1"
            assert function_response["response"] == {"temperature_c": 21}
            assert any(
                isinstance(part, dict)
                and part.get("functionCall", {}).get("name") == "get_weather"
                and part.get("thoughtSignature") == "sig-weather-1"
                for part in parts
            )
            declarations = payload["tools"][0]["functionDeclarations"]
            assert declarations[0]["name"] == "get_weather"
            return httpx.Response(200, content=fixture("gemini/chat_tool_followup.sse"))
        if payload.get("tools"):
            declarations = payload["tools"][0]["functionDeclarations"]
            assert declarations[0]["name"] == "get_weather"
            return httpx.Response(200, content=fixture("gemini/chat_tool_call.sse"))
        return httpx.Response(200, content=fixture("gemini/chat_stream.sse"))
    return httpx.Response(
        404,
        json={"error": {"code": 404, "message": "not found", "status": "NOT_FOUND"}},
    )


def recorded_handler(provider: str) -> Callable[[httpx.Request], httpx.Response]:
    return ollama_handler if provider == "ollama" else gemini_handler


def make_adapter(
    provider: str,
    handler: Callable[[httpx.Request], httpx.Response],
) -> ProviderAdapter:
    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    if provider == "ollama":
        return OllamaAdapter("http://127.0.0.1:11434", client=client)
    return GeminiAdapter(lambda: GEMINI_KEY, client=client)


async def collect(
    adapter: ProviderAdapter,
    provider: str,
    messages: list[dict[str, object]],
    options: dict[str, object] | None = None,
    tools: list[ToolSpec] | None = None,
) -> list:
    return [
        chunk
        async for chunk in adapter.chat_stream(CHAT_MODELS[provider], messages, options, tools)
    ]


@pytest.mark.parametrize("provider", PROVIDERS)
def test_text_streams_in_order(provider: str) -> None:
    adapter = make_adapter(provider, recorded_handler(provider))
    chunks = asyncio.run(
        collect(
            adapter,
            provider,
            [{"role": "user", "content": "Reply with exactly: ready"}],
            {"temperature": 0},
        )
    )
    assert "".join(chunk.text for chunk in chunks) == "ready"
    assert chunks[-1].done is True
    assert all(chunk.tool_call is None for chunk in chunks)


@pytest.mark.parametrize("provider", PROVIDERS)
def test_usage_is_reported(provider: str) -> None:
    adapter = make_adapter(provider, recorded_handler(provider))
    chunks = asyncio.run(
        collect(adapter, provider, [{"role": "user", "content": "Reply with exactly: ready"}])
    )
    usage = chunks[-1].usage
    assert usage is not None
    assert usage.prompt_tokens == 15
    assert usage.output_tokens > 0


@pytest.mark.parametrize("provider", PROVIDERS)
def test_embed_returns_vectors(provider: str) -> None:
    adapter = make_adapter(provider, recorded_handler(provider))
    vectors = asyncio.run(adapter.embed(EMBED_MODELS[provider], ["first", "second"]))
    assert len(vectors) == 2
    assert all(len(vector) == 768 for vector in vectors)
    assert all(isinstance(value, float) for value in vectors[0][:8])


@pytest.mark.parametrize("provider", PROVIDERS)
def test_list_models_reports_chat_model(provider: str) -> None:
    adapter = make_adapter(provider, recorded_handler(provider))
    models = asyncio.run(adapter.list_models())
    assert all(model.name for model in models)
    model = next(m for m in models if m.name == CHAT_MODELS[provider])
    assert model.digest
    assert model.size >= 0


@pytest.mark.parametrize("provider", PROVIDERS)
def test_capabilities_are_reported(provider: str) -> None:
    adapter = make_adapter(provider, recorded_handler(provider))
    capabilities = asyncio.run(adapter.get_capabilities(CHAT_MODELS[provider]))
    assert {"completion", "tool_calling"} <= capabilities


@pytest.mark.parametrize("provider", PROVIDERS)
def test_rate_limits_are_handled(provider: str) -> None:
    body = (
        b'{"error":"rate limit exceeded"}'
        if provider == "ollama"
        else fixture("gemini/rate_limit.json")
    )

    def respond(request: httpx.Request) -> httpx.Response:
        return httpx.Response(429, content=body)

    adapter = make_adapter(provider, respond)
    with pytest.raises(ProviderRateLimited):
        asyncio.run(
            collect(adapter, provider, [{"role": "user", "content": "Reply with exactly: ready"}])
        )


@pytest.mark.parametrize("provider", PROVIDERS)
def test_tool_call_and_result_work(provider: str) -> None:
    adapter = make_adapter(provider, recorded_handler(provider))

    async def run() -> None:
        first = await collect(
            adapter,
            provider,
            [{"role": "user", "content": "What is the weather in Tbilisi?"}],
            tools=[WEATHER_TOOL],
        )
        calls = [chunk.tool_call for chunk in first if chunk.tool_call is not None]
        assert len(calls) == 1
        call = calls[0]
        assert call.name == "get_weather"
        assert call.arguments == {"city": "Tbilisi"}
        assert call.id
        messages: list[dict[str, object]] = [
            {"role": "user", "content": "What is the weather in Tbilisi?"},
            {
                "role": "assistant",
                "content": "",
                "tool_calls": [
                    {
                        "name": call.name,
                        "arguments": call.arguments,
                        "id": call.id,
                        "thought_signature": call.thought_signature,
                    }
                ],
            },
            {
                "role": "tool",
                "name": "get_weather",
                "content": json.dumps({"temperature_c": 21}),
                "tool_call_id": call.id,
            },
        ]
        second = await collect(adapter, provider, messages, tools=[WEATHER_TOOL])
        assert "".join(chunk.text for chunk in second) == "It is 21 C in Tbilisi."
        assert second[-1].done is True

    asyncio.run(run())


class BlockingStream(httpx.AsyncByteStream):
    def __init__(self, first: bytes) -> None:
        self._first = first
        self.closed = False

    async def __aiter__(self) -> AsyncIterator[bytes]:
        yield self._first
        await asyncio.Event().wait()

    async def aclose(self) -> None:
        self.closed = True


@pytest.mark.parametrize("provider", PROVIDERS)
def test_cancellation_stops_cleanly(provider: str) -> None:
    first_line = {
        "ollama": b'{"message":{"role":"assistant","content":"first"},"done":false}\n',
        "gemini": b'data: {"candidates":[{"content":{"parts":[{"text":"first"}]}}]}\n\n',
    }[provider]
    stream = BlockingStream(first_line)

    def respond(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, stream=stream)

    adapter = make_adapter(provider, respond)

    async def run() -> None:
        generator = adapter.chat_stream(CHAT_MODELS[provider], [{"role": "user", "content": "hi"}])
        chunk = await anext(generator)
        assert chunk.text == "first"
        assert stream.closed is False
        await generator.aclose()
        assert stream.closed is True
        with pytest.raises(StopAsyncIteration):
            await anext(generator)

    asyncio.run(run())
