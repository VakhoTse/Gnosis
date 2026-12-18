import asyncio

import httpx
import pytest

from gnosis.providers.base import ModelNotInstalled, OutOfMemory, ProviderTimeout
from gnosis.providers.ollama import OllamaAdapter


def adapter() -> OllamaAdapter:
    client = httpx.AsyncClient(transport=httpx.MockTransport(lambda r: httpx.Response(500)))
    return OllamaAdapter("http://127.0.0.1:11434", client=client)


def test_model_not_found_is_model_not_installed() -> None:
    err = adapter().map_errors(404, '{"error":"model \\"x\\" not found"}')
    assert isinstance(err, ModelNotInstalled)


def test_out_of_memory_is_mapped() -> None:
    err = adapter().map_errors(500, '{"error":"model requires more system memory than available"}')
    assert isinstance(err, OutOfMemory)


def test_timeout_in_body_is_mapped() -> None:
    err = adapter().map_errors(500, '{"error":"request timed out"}')
    assert isinstance(err, ProviderTimeout)


def test_connect_timeout_is_mapped() -> None:
    def slow(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("timed out", request=request)

    client = httpx.AsyncClient(transport=httpx.MockTransport(slow))
    with pytest.raises(ProviderTimeout):
        asyncio.run(OllamaAdapter("http://127.0.0.1:11434", client=client).embed("m", ["x"]))
