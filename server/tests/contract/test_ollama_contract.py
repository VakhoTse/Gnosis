import asyncio
from pathlib import Path

import httpx
import pytest

from gnosis.providers.base import ProviderNotRunning, StreamChunk
from gnosis.providers.ollama import OllamaAdapter

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures" / "ollama"
CHAT_MODEL = "hf.co/adriandj3/Liquid-Fusion-VL-2B:Q4_K_M"
EMBED_MODEL = "nomic-embed-text:v1.5"


def recorded(request: httpx.Request) -> httpx.Response:
    files = {
        "/api/chat": "chat_stream.ndjson",
        "/api/embed": "embed.json",
        "/api/tags": "tags.json",
        "/api/show": "show.json",
    }
    name = files.get(request.url.path)
    if name is None:
        return httpx.Response(404, json={"error": "not found"})
    return httpx.Response(200, content=(FIXTURES / name).read_bytes())


def make_adapter(handler=recorded) -> OllamaAdapter:
    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    return OllamaAdapter("http://127.0.0.1:11434", client=client)


async def collect_stream(adapter: OllamaAdapter) -> list[StreamChunk]:
    messages = [{"role": "user", "content": "Reply with exactly: ready"}]
    return [c async for c in adapter.chat_stream(CHAT_MODEL, messages, {"seed": 42})]


def test_text_streams_in_order() -> None:
    chunks = asyncio.run(collect_stream(make_adapter()))
    text = "".join(c.text for c in chunks if not c.done)
    assert text == "ready"
    assert sum(1 for c in chunks if c.text) == 1
    assert chunks[-1].done is True


def test_usage_is_reported() -> None:
    chunks = asyncio.run(collect_stream(make_adapter()))
    usage = chunks[-1].usage
    assert usage is not None
    assert usage.prompt_tokens == 15
    assert usage.output_tokens == 53
    assert usage.total_duration_ms > 0


def test_embed_returns_vectors() -> None:
    vectors = asyncio.run(
        make_adapter().embed(EMBED_MODEL, ["Brain keeps your data on your computer."])
    )
    assert len(vectors) == 2
    assert len(vectors[0]) == 768


def test_list_models_reports_digest_and_size() -> None:
    models = asyncio.run(make_adapter().list_models())
    model = next(m for m in models if m.name == CHAT_MODEL)
    assert model.digest.startswith("f3a61edac0d9")
    assert model.size > 0


def test_capabilities_are_reported() -> None:
    caps = asyncio.run(make_adapter().get_capabilities(CHAT_MODEL))
    assert {"tool_calling", "vision", "completion"} <= caps


def test_ollama_not_running_gives_clear_error() -> None:
    def refuse(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("connection refused", request=request)

    adapter = make_adapter(refuse)
    with pytest.raises(ProviderNotRunning, match="127.0.0.1:11434"):
        asyncio.run(collect_stream(adapter))
    with pytest.raises(ProviderNotRunning):
        asyncio.run(adapter.embed(EMBED_MODEL, ["x"]))
    with pytest.raises(ProviderNotRunning):
        asyncio.run(adapter.list_models())
