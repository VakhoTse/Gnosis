import asyncio
from pathlib import Path

import httpx
import pytest
from sqlalchemy.orm import Session

from gnosis.config import Settings
from gnosis.db.connection import migrate
from gnosis.db.repositories import PriceRepository, UsageRepository
from gnosis.providers.gemini import GeminiAdapter
from gnosis.providers.ollama import OllamaAdapter
from gnosis.services.turns import run_turn

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures"
CHAT_MODELS = {
    "ollama": "hf.co/adriandj3/Liquid-Fusion-VL-2B:Q4_K_M",
    "gemini": "gemini-3.5-flash-lite",
}


def fixture(path: str) -> bytes:
    return (FIXTURES / path).read_bytes()


def test_price_table_is_dated_and_editable(tmp_path: Path) -> None:
    engine = migrate(str(tmp_path / "data"))
    try:
        with Session(engine) as session:
            prices = PriceRepository(session)
            prices.set(
                provider="gemini",
                model="gemini-3.5-flash-lite",
                input_per_million=1.0,
                output_per_million=2.0,
                effective_from="2026-01-01",
            )
            prices.set(
                provider="gemini",
                model="gemini-3.5-flash-lite",
                input_per_million=3.0,
                output_per_million=4.0,
                effective_from="2026-01-15",
            )
            prices.set(
                provider="gemini",
                model="gemini-3.5-flash-lite",
                input_per_million=1.5,
                output_per_million=2.5,
                effective_from="2026-01-01",
            )
            session.commit()

        with Session(engine) as session:
            entries = PriceRepository(session).entries("gemini", "gemini-3.5-flash-lite")
            actual = [
                (e.effective_from, e.input_per_million, e.output_per_million) for e in entries
            ]
            assert actual == [
                ("2026-01-01", 1.5, 2.5),
                ("2026-01-15", 3.0, 4.0),
            ]
    finally:
        engine.dispose()


@pytest.mark.parametrize("provider", ["ollama", "gemini"])
def test_turn_records_usage_for_each_provider(tmp_path: Path, provider: str) -> None:
    model = CHAT_MODELS[provider]

    def respond(request: httpx.Request) -> httpx.Response:
        if provider == "ollama":
            if request.url.path == "/api/show":
                return httpx.Response(200, content=fixture("ollama/show.json"))
            if request.url.path == "/api/chat":
                return httpx.Response(200, content=fixture("ollama/chat_stream.ndjson"))
        else:
            assert request.headers.get("x-goog-api-key") == "test-key"
            if request.url.path == f"/v1beta/models/{model}":
                return httpx.Response(200, content=fixture("gemini/model.json"))
            if request.url.path.endswith(":streamGenerateContent"):
                return httpx.Response(200, content=fixture("gemini/chat_stream.sse"))
        return httpx.Response(404, json={"error": "not found"})

    client = httpx.AsyncClient(transport=httpx.MockTransport(respond))
    if provider == "ollama":
        adapter = OllamaAdapter("http://127.0.0.1:11434", client=client)
    else:
        adapter = GeminiAdapter(lambda: "test-key", client=client)
    settings = Settings(
        gnosis_data_dir=str(tmp_path / "data"),
        chat_model=model,
        model_roles={"chat": [f"{provider}:{model}"]},
    )
    engine = migrate(settings.gnosis_data_dir)
    try:
        with Session(engine) as session:
            PriceRepository(session).set(
                provider=provider,
                model=model,
                input_per_million=99.0 if provider == "ollama" else 1.0,
                output_per_million=99.0 if provider == "ollama" else 2.0,
                effective_from="2000-01-01",
            )
            result = asyncio.run(
                run_turn(
                    session=session,
                    adapters={provider: adapter},
                    settings=settings,
                    message="Reply with exactly: ready",
                    nerves=[],
                )
            )
            session.commit()

        with Session(engine) as session:
            record = UsageRepository(session).for_turn(result.turn_id)
            assert record is not None
            assert record.provider == provider
            assert record.model == model
            if provider == "ollama":
                assert (record.input_tokens, record.output_tokens) == (15, 53)
                assert record.estimated_cost == 0.0
                assert record.price_effective_from is None
            else:
                assert (record.input_tokens, record.output_tokens) == (15, 2)
                assert record.estimated_cost == pytest.approx(1.9e-05)
                assert record.price_effective_from == "2000-01-01"
    finally:
        engine.dispose()
        asyncio.run(client.aclose())
