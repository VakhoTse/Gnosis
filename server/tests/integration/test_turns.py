import asyncio
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from gnosis.cli import format_summary
from gnosis.config import Settings
from gnosis.db.connection import migrate
from gnosis.db.repositories import TurnRepository
from gnosis.engine.prompt import prompt_hash
from gnosis.engine.types import Nerve
from gnosis.models import Message, Turn
from gnosis.nerve_files import load_nerve_dir
from gnosis.providers.base import StreamChunk, Usage
from gnosis.services.turns import run_turn

CORE = Path(__file__).resolve().parents[3] / "nerves" / "core"


class FakeAdapter:
    provider = "ollama"

    def __init__(
        self, capabilities: frozenset[str] = frozenset({"completion", "tool_calling"})
    ) -> None:
        self.capabilities = capabilities
        self.calls: list[tuple[str, list[dict[str, str]], dict[str, object] | None]] = []

    async def get_capabilities(self, model: str) -> frozenset[str]:
        return self.capabilities

    async def chat_stream(self, model, messages, options=None):
        self.calls.append((model, messages, options))
        for text in ("rea", "dy"):
            yield StreamChunk(text=text)
        yield StreamChunk(done=True, usage=Usage(12, 2, 100, 10, 20))


def test_turn_saves_reply_messages_and_ordered_trace(tmp_path: Path) -> None:
    settings = Settings(gnosis_data_dir=str(tmp_path / "data"), max_nerves_per_turn=2)
    engine = migrate(settings.gnosis_data_dir)
    adapter = FakeAdapter()
    nerves = load_nerve_dir(CORE)
    try:
        with Session(engine) as session:
            result = asyncio.run(
                run_turn(
                    session=session,
                    adapters={"ollama": adapter},
                    settings=settings,
                    message="please delete the logs",
                    nerves=nerves,
                )
            )
            session.commit()

        assert result.reply == "ready"
        assert result.injected == ("safety-baseline", "file-delete-safety")
        assert result.suppressed == (("plain-replies", "count_limit"),)
        assert result.unavailable == ()
        assert result.usage is not None and result.usage.prompt_tokens == 12

        model, messages, options = adapter.calls[0]
        assert model == settings.chat_model
        assert options == {"num_ctx": 8192}
        assert prompt_hash(messages) == result.prompt_hash

        with Session(engine) as session:
            rows = session.scalars(
                select(Message).where(Message.turn_id == result.turn_id).order_by(Message.sequence)
            ).all()
            assert [(row.role, row.content) for row in rows] == [
                ("user", "please delete the logs"),
                ("assistant", "ready"),
            ]
            trace = TurnRepository(session).trace_events(result.turn_id)
            assert [kind for kind, _ in trace] == [
                "attempt",
                "prompt",
                "injected",
                "injected",
                "suppressed",
                "token",
                "token",
                "usage",
                "done",
            ]
            assert trace[0][1] == {
                "attempt": 1,
                "provider": "ollama",
                "model": settings.chat_model,
            }
            assert trace[1][1] == {"hash": result.prompt_hash}
            assert [data["slug"] for kind, data in trace if kind == "injected"] == [
                "safety-baseline",
                "file-delete-safety",
            ]
            assert trace[4][1] == {"slug": "plain-replies", "reason": "count_limit"}
            assert [data["text"] for kind, data in trace if kind == "token"] == ["rea", "dy"]
            assert trace[7][1] == {
                "provider": "ollama",
                "model": settings.chat_model,
                "input_tokens": 12,
                "output_tokens": 2,
                "estimated_cost": 0.0,
            }
            assert trace[8][1] == {"status": "done"}
            turn = session.get(Turn, result.turn_id)
            assert turn is not None
            assert turn.prompt_hash == result.prompt_hash
            assert turn.status == "done"

        summary = format_summary(result, settings.chat_model)
        assert f"Prompt hash: {result.prompt_hash}" in summary
        assert "Injected (2): safety-baseline, file-delete-safety" in summary
        assert "Suppressed (1): plain-replies (count_limit)" in summary
        assert "Unavailable (0): (none)" in summary
    finally:
        engine.dispose()


def test_turning_a_nerve_off_changes_injected_set_and_hash(tmp_path: Path) -> None:
    settings = Settings(gnosis_data_dir=str(tmp_path / "data"))
    engine = migrate(settings.gnosis_data_dir)
    nerves = load_nerve_dir(CORE)
    try:
        with Session(engine) as session:
            on = asyncio.run(
                run_turn(
                    session=session,
                    adapters={"ollama": FakeAdapter()},
                    settings=settings,
                    message="please delete the logs",
                    nerves=nerves,
                )
            )
            session.commit()
        with Session(engine) as session:
            off = asyncio.run(
                run_turn(
                    session=session,
                    adapters={"ollama": FakeAdapter()},
                    settings=settings,
                    message="please delete the logs",
                    nerves=nerves,
                    disabled={"file-delete-safety"},
                )
            )
            session.commit()

        assert "file-delete-safety" in on.injected
        assert "file-delete-safety" not in off.injected
        assert on.injected != off.injected
        assert on.prompt_hash != off.prompt_hash
        with Session(engine) as session:
            injected = [
                data["slug"]
                for kind, data in TurnRepository(session).trace_events(off.turn_id)
                if kind == "injected"
            ]
            assert injected == list(off.injected)
            assert "file-delete-safety" not in injected
    finally:
        engine.dispose()


def _weather_nerve() -> Nerve:
    return Nerve(
        slug="use-weather",
        title="Check weather with a tool",
        region="skills_tools",
        trigger={"always": True},
        priority=95,
        action="Call the weather tool before answering.",
        requires=("tool_calling",),
    )


def test_nerve_requiring_missing_capability_is_traced_and_reported(tmp_path: Path) -> None:
    settings = Settings(gnosis_data_dir=str(tmp_path / "data"))
    engine = migrate(settings.gnosis_data_dir)
    adapter = FakeAdapter(capabilities=frozenset({"completion"}))
    nerve = _weather_nerve()
    try:
        with Session(engine) as session:
            result = asyncio.run(
                run_turn(
                    session=session,
                    adapters={"ollama": adapter},
                    settings=settings,
                    message="what is the weather?",
                    nerves=[nerve],
                )
            )
            session.commit()
            trace = TurnRepository(session).trace_events(result.turn_id)

        assert result.injected == ()
        assert result.unavailable == (("use-weather", ("tool_calling",)),)
        assert result.reply.startswith("ready\n\nSkipped 1 nerve")
        assert "Check weather with a tool needs tool calling." in result.reply
        assert "Check weather with a tool" not in adapter.calls[0][1][0]["content"]
        kinds = [kind for kind, _ in trace]
        assert kinds == [
            "attempt",
            "prompt",
            "unavailable",
            "token",
            "token",
            "usage",
            "done",
        ]
        assert trace[2][1] == {
            "slug": "use-weather",
            "reason": "missing_capability",
            "missing": ["tool_calling"],
        }
        summary = format_summary(result, settings.chat_model)
        assert "Unavailable (1): use-weather (missing tool_calling)" in summary
    finally:
        engine.dispose()


def test_model_with_tool_calling_injects_the_nerve(tmp_path: Path) -> None:
    settings = Settings(gnosis_data_dir=str(tmp_path / "data"))
    engine = migrate(settings.gnosis_data_dir)
    adapter = FakeAdapter(capabilities=frozenset({"completion", "tool_calling"}))
    try:
        with Session(engine) as session:
            result = asyncio.run(
                run_turn(
                    session=session,
                    adapters={"ollama": adapter},
                    settings=settings,
                    message="what is the weather?",
                    nerves=[_weather_nerve()],
                )
            )
            session.commit()
        assert result.injected == ("use-weather",)
        assert result.unavailable == ()
        assert result.reply == "ready"
    finally:
        engine.dispose()


def test_manual_capability_fills_what_adapter_does_not_report(tmp_path: Path) -> None:
    model = Settings().chat_model
    settings = Settings(
        gnosis_data_dir=str(tmp_path / "data"),
        model_capabilities={model: ["tool_calling"]},
    )
    engine = migrate(settings.gnosis_data_dir)
    adapter = FakeAdapter(capabilities=frozenset({"completion"}))
    try:
        with Session(engine) as session:
            result = asyncio.run(
                run_turn(
                    session=session,
                    adapters={"ollama": adapter},
                    settings=settings,
                    message="what is the weather?",
                    nerves=[_weather_nerve()],
                )
            )
            session.commit()
        assert result.injected == ("use-weather",)
        assert result.unavailable == ()
        assert result.reply == "ready"
    finally:
        engine.dispose()
