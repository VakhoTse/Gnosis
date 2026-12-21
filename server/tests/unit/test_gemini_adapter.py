import asyncio
from pathlib import Path

import httpx
import pytest

from gnosis.providers.base import (
    ModelNotInstalled,
    ProviderKeyMissing,
    ProviderKeyRejected,
    ProviderRateLimited,
    ProviderTimeout,
    ProviderUnavailable,
)
from gnosis.providers.gemini import GeminiAdapter

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures"
CHAT_MODEL = "gemini-3.5-flash-lite"
EMBED_MODEL = "gemini-embedding-001"


def fixture(path: str) -> bytes:
    return (FIXTURES / path).read_bytes()


def make_adapter(
    handler,
    *,
    key: str | None = "test-key",
) -> GeminiAdapter:
    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    return GeminiAdapter(lambda: key, client=client)


async def collect_text(adapter: GeminiAdapter) -> list[str]:
    return [
        chunk.text
        async for chunk in adapter.chat_stream(CHAT_MODEL, [{"role": "user", "content": "hi"}])
    ]


def test_missing_key_is_provider_key_missing() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise AssertionError("network call made without a key")

    adapter = make_adapter(handler, key=None)
    with pytest.raises(ProviderKeyMissing, match="Gemini") as missing:
        asyncio.run(collect_text(adapter))
    assert missing.value.kind == "key_missing"
    with pytest.raises(ProviderKeyMissing):
        asyncio.run(adapter.list_models())
    with pytest.raises(ProviderKeyMissing):
        asyncio.run(adapter.embed(EMBED_MODEL, ["text"]))
    blank = make_adapter(handler, key="   ")
    with pytest.raises(ProviderKeyMissing):
        asyncio.run(collect_text(blank))


def test_rejected_key_is_provider_key_rejected_and_hides_key() -> None:
    key = "AIza-secret-test-key"

    def handler(request: httpx.Request) -> httpx.Response:
        assert request.headers.get("x-goog-api-key") == key
        return httpx.Response(400, content=fixture("gemini/bad_key.json"))

    adapter = make_adapter(handler, key=key)
    with pytest.raises(ProviderKeyRejected, match="Gemini") as rejected:
        asyncio.run(collect_text(adapter))
    assert rejected.value.kind == "key_rejected"
    assert rejected.value.kind != ProviderKeyMissing.kind
    assert key not in str(rejected.value)
    assert "API key not valid" not in str(rejected.value)


@pytest.mark.parametrize(
    ("status", "body", "error_type"),
    [
        (401, "{}", ProviderKeyRejected),
        (403, '{"error":{"status":"PERMISSION_DENIED"}}', ProviderKeyRejected),
        (
            400,
            '{"error":{"details":[{"reason":"API_KEY_INVALID"}]}}',
            ProviderKeyRejected,
        ),
        (429, '{"error":{"status":"RESOURCE_EXHAUSTED"}}', ProviderRateLimited),
        (404, '{"error":{"status":"NOT_FOUND"}}', ModelNotInstalled),
        (504, '{"error":{"status":"DEADLINE_EXCEEDED"}}', ProviderTimeout),
        (503, '{"error":{"status":"UNAVAILABLE"}}', ProviderUnavailable),
        (500, "internal error", ProviderUnavailable),
    ],
)
def test_error_mapping_names_provider(
    status: int,
    body: str,
    error_type: type[Exception],
) -> None:
    adapter = make_adapter(lambda request: httpx.Response(500))
    error = adapter.map_errors(status, body)
    assert isinstance(error, error_type)
    assert "Gemini" in str(error)


def test_transport_errors_map_to_unavailable_or_timeout() -> None:
    def refuse(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("connection refused", request=request)

    adapter = make_adapter(refuse)
    with pytest.raises(ProviderUnavailable, match="Gemini"):
        asyncio.run(adapter.list_models())

    def slow(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("timed out", request=request)

    adapter = make_adapter(slow)
    with pytest.raises(ProviderTimeout, match="Gemini"):
        asyncio.run(adapter.embed(EMBED_MODEL, ["text"]))


def test_embedding_capability_is_reported() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path == f"/v1beta/models/{EMBED_MODEL}"
        return httpx.Response(200, content=fixture("gemini/embedding_model.json"))

    adapter = make_adapter(handler)
    capabilities = asyncio.run(adapter.get_capabilities(EMBED_MODEL))
    assert capabilities == frozenset({"embedding"})
