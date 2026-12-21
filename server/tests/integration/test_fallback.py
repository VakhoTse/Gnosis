import asyncio
from pathlib import Path

import pytest
from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.orm import Session

from gnosis.config import Settings
from gnosis.db.connection import migrate
from gnosis.db.repositories import TurnRepository, UsageRepository
from gnosis.engine.types import Nerve
from gnosis.models import Message, Turn
from gnosis.providers.base import (
    ModelNotInstalled,
    NoLocalModel,
    ProviderNotRunning,
    ProviderRateLimited,
    ProviderTimeout,
    ProviderUnavailable,
    StreamChunk,
    Usage,
)
from gnosis.services.turns import run_turn

BOTH_PROVIDERS = {
    "chat": ["ollama:local-1", "gemini:cloud-1"],
}


class ScriptedAdapter:
    def __init__(
        self,
        provider: str,
        *,
        capabilities: frozenset[str] = frozenset({"completion"}),
        tokens: tuple[str, ...] = ("fresh",),
        error: Exception | None = None,
        fail_after: int | None = None,
        capability_error: Exception | None = None,
    ) -> None:
        self.provider = provider
        self.capabilities = capabilities
        self.tokens = tokens
        self.error = error
        self.fail_after = fail_after
        self.capability_error = capability_error
        self.capability_calls: list[str] = []
        self.chat_calls: list[str] = []

    async def get_capabilities(self, model: str) -> frozenset[str]:
        self.capability_calls.append(model)
        if self.capability_error is not None:
            raise self.capability_error
        return self.capabilities

    def chat_stream(self, model, messages, options=None, tools=None):
        return self._stream(model)

    async def _stream(self, model: str):
        self.chat_calls.append(model)
        for index, text in enumerate(self.tokens):
            if self.fail_after == index:
                assert self.error is not None
                raise self.error
            yield StreamChunk(text=text)
        if self.error is not None and (
            self.fail_after is None or self.fail_after == len(self.tokens)
        ):
            raise self.error
        yield StreamChunk(done=True, usage=Usage(10, 3, 0, 0, 0))


def run_scenario(
    tmp_path: Path,
    roles: dict[str, list[str]],
    adapters: dict[str, ScriptedAdapter],
    *,
    message: str = "hello",
    nerves: tuple[Nerve, ...] = (),
    local_only: bool = False,
):
    settings = Settings(
        gnosis_data_dir=str(tmp_path / "data"),
        model_roles=roles,
    )
    engine = migrate(settings.gnosis_data_dir)
    result = None
    error = None
    try:
        with Session(engine) as session:
            try:
                result = asyncio.run(
                    run_turn(
                        session=session,
                        adapters=adapters,
                        settings=settings,
                        message=message,
                        nerves=nerves,
                        local_only=local_only,
                    )
                )
                session.commit()
            except Exception as exc:
                error = exc
                session.rollback()
        with Session(engine) as session:
            turn_id = result.turn_id if result is not None else session.scalar(select(Turn.id))
            assert turn_id is not None
            trace = TurnRepository(session).trace_events(turn_id)
            rows = session.scalars(
                select(Message).where(Message.turn_id == turn_id).order_by(Message.sequence)
            ).all()
            messages = [
                (row.role, row.content, row.status, row.provider, row.model) for row in rows
            ]
            turn = session.get(Turn, turn_id)
            assert turn is not None
            usage = UsageRepository(session).for_turn(turn_id)
            usage_info = (
                (usage.provider, usage.model, usage.input_tokens, usage.output_tokens)
                if usage is not None
                else None
            )
            return result, error, trace, messages, (turn.status, turn.model), usage_info
    finally:
        engine.dispose()


TRIGGERS = [
    (ProviderNotRunning("local server is not running"), "not_running"),
    (ProviderTimeout("request timed out"), "timeout"),
    (ProviderRateLimited("rate limited"), "rate_limit"),
    (ModelNotInstalled("model is missing"), "model_missing"),
    (ProviderUnavailable("cloud is down"), "unavailable"),
]


@pytest.mark.parametrize(("failure", "reason"), TRIGGERS)
def test_fallback_moves_to_next_model_for_each_trigger(
    tmp_path: Path, failure: Exception, reason: str
) -> None:
    first = ScriptedAdapter("ollama", error=failure, tokens=())
    second = ScriptedAdapter("gemini")
    result, error, trace, messages, turn, usage = run_scenario(
        tmp_path, BOTH_PROVIDERS, {"ollama": first, "gemini": second}
    )

    assert error is None
    assert result is not None
    assert result.provider == "gemini"
    assert result.model == "cloud-1"
    assert result.reply == "fresh"
    assert [kind for kind, _ in trace] == [
        "attempt",
        "prompt",
        "fallback",
        "attempt",
        "prompt",
        "token",
        "usage",
        "done",
    ]
    assert trace[0][1] == {"attempt": 1, "provider": "ollama", "model": "local-1"}
    assert trace[2][1] == {
        "attempt": 1,
        "provider": "ollama",
        "model": "local-1",
        "reason": reason,
        "message": str(failure),
        "next_provider": "gemini",
        "next_model": "cloud-1",
    }
    assert trace[3][1] == {"attempt": 2, "provider": "gemini", "model": "cloud-1"}
    assert first.capability_calls == ["local-1"]
    assert first.chat_calls == ["local-1"]
    assert second.capability_calls == ["cloud-1"]
    assert second.chat_calls == ["cloud-1"]
    assert messages == [
        ("user", "hello", "done", None, None),
        ("assistant", "fresh", "done", "gemini", "cloud-1"),
    ]
    assert turn == ("done", "cloud-1")
    assert usage == ("gemini", "cloud-1", 10, 3)


def test_connection_failure_reading_capabilities_falls_back(tmp_path: Path) -> None:
    first = ScriptedAdapter(
        "ollama",
        capability_error=ProviderNotRunning("Ollama is not running"),
    )
    second = ScriptedAdapter("gemini")
    result, error, trace, _, _, _ = run_scenario(
        tmp_path, BOTH_PROVIDERS, {"ollama": first, "gemini": second}
    )

    assert error is None
    assert result is not None and result.reply == "fresh"
    assert [kind for kind, _ in trace] == [
        "attempt",
        "fallback",
        "attempt",
        "prompt",
        "token",
        "usage",
        "done",
    ]
    assert trace[1][1]["reason"] == "not_running"
    assert first.chat_calls == []


def test_missing_capability_falls_back_to_model_that_has_it(tmp_path: Path) -> None:
    first = ScriptedAdapter("ollama", capabilities=frozenset({"completion"}))
    second = ScriptedAdapter("gemini", capabilities=frozenset({"completion", "tool_calling"}))
    nerve = Nerve(
        slug="use-weather",
        title="Check weather with a tool",
        trigger={"always": True},
        action="Call the weather tool before answering.",
        requires=("tool_calling",),
    )
    result, error, trace, _, _, _ = run_scenario(
        tmp_path,
        BOTH_PROVIDERS,
        {"ollama": first, "gemini": second},
        nerves=(nerve,),
    )

    assert error is None
    assert result is not None
    assert result.provider == "gemini"
    assert result.injected == ("use-weather",)
    assert result.unavailable == ()
    assert first.chat_calls == []
    assert [kind for kind, _ in trace] == [
        "attempt",
        "fallback",
        "attempt",
        "prompt",
        "injected",
        "token",
        "usage",
        "done",
    ]
    assert trace[1][1] == {
        "attempt": 1,
        "provider": "ollama",
        "model": "local-1",
        "reason": "missing_capability",
        "missing": ["tool_calling"],
        "next_provider": "gemini",
        "next_model": "cloud-1",
    }


@pytest.mark.parametrize("local_only_request", [True, False])
def test_local_only_turn_skips_cloud_models(tmp_path: Path, local_only_request: bool) -> None:
    cloud = ScriptedAdapter("gemini")
    local = ScriptedAdapter("ollama")
    nerve = Nerve(
        slug="stay-local",
        title="Stay local",
        trigger={"always": True},
        action="Never leave this device.",
        local_only=True,
    )
    result, error, trace, _, _, _ = run_scenario(
        tmp_path,
        {"chat": ["gemini:cloud-1", "ollama:local-1"]},
        {"gemini": cloud, "ollama": local},
        nerves=() if local_only_request else (nerve,),
        local_only=local_only_request,
    )

    assert error is None
    assert result is not None
    assert result.provider == "ollama"
    assert result.model == "local-1"
    assert result.reply == "fresh"
    assert cloud.capability_calls == []
    assert cloud.chat_calls == []
    assert local.chat_calls == ["local-1"]
    assert [data["model"] for kind, data in trace if kind == "attempt"] == ["local-1"]


def test_local_only_turn_with_no_local_model_returns_clear_error(tmp_path: Path) -> None:
    cloud = ScriptedAdapter("gemini")
    result, error, trace, messages, turn, usage = run_scenario(
        tmp_path,
        {"chat": ["gemini:cloud-1"]},
        {"gemini": cloud},
        local_only=True,
    )

    assert result is None
    assert isinstance(error, NoLocalModel)
    assert cloud.capability_calls == []
    assert cloud.chat_calls == []
    assert [kind for kind, _ in trace] == ["error"]
    assert trace[0][1]["kind"] == "no_local_model"
    assert "local-only" in trace[0][1]["message"]
    assert "no local model" in trace[0][1]["message"]
    assert turn[0] == "error"
    assert messages == [("user", "hello", "done", None, None)]
    assert usage is None


def test_partial_reply_is_kept_interrupted_and_next_model_starts_new_reply(
    tmp_path: Path,
) -> None:
    first = ScriptedAdapter(
        "ollama",
        tokens=("half ",),
        error=ProviderTimeout("timed out"),
        fail_after=1,
    )
    second = ScriptedAdapter("gemini", tokens=("fresh",))
    result, error, trace, messages, turn, usage = run_scenario(
        tmp_path, BOTH_PROVIDERS, {"ollama": first, "gemini": second}
    )

    assert error is None
    assert result is not None
    assert result.reply == "fresh"
    assert result.provider == "gemini"
    assert result.model == "cloud-1"
    assert [kind for kind, _ in trace] == [
        "attempt",
        "prompt",
        "token",
        "interrupted",
        "fallback",
        "attempt",
        "prompt",
        "token",
        "usage",
        "done",
    ]
    assert trace[3][1] == {
        "provider": "ollama",
        "model": "local-1",
        "reason": "timeout",
        "text": "half ",
    }
    assert trace[4][1]["reason"] == "timeout"
    assert trace[4][1]["next_provider"] == "gemini"
    assert messages == [
        ("user", "hello", "done", None, None),
        ("assistant", "half ", "interrupted", "ollama", "local-1"),
        ("assistant", "fresh", "done", "gemini", "cloud-1"),
    ]
    assert all("half fresh" not in content for _, content, _, _, _ in messages)
    assert turn == ("done", "cloud-1")
    assert usage == ("gemini", "cloud-1", 10, 3)


def test_partial_reply_without_fallback_stays_interrupted_and_turn_errors(
    tmp_path: Path,
) -> None:
    first = ScriptedAdapter(
        "ollama",
        tokens=("half ",),
        error=ProviderTimeout("timed out"),
        fail_after=1,
    )
    result, error, trace, messages, turn, usage = run_scenario(
        tmp_path, {"chat": ["ollama:local-1"]}, {"ollama": first}
    )

    assert result is None
    assert isinstance(error, ProviderTimeout)
    assert [kind for kind, _ in trace] == [
        "attempt",
        "prompt",
        "token",
        "interrupted",
        "error",
    ]
    assert trace[4][1] == {"kind": "timeout", "message": "timed out"}
    assert messages == [
        ("user", "hello", "done", None, None),
        ("assistant", "half ", "interrupted", "ollama", "local-1"),
    ]
    assert turn == ("error", "local-1")
    assert usage is None


def test_model_roles_configuration_is_ordered_and_validated() -> None:
    settings = Settings()
    assert settings.model_chain("chat") == [("ollama", settings.chat_model)]

    configured = Settings(model_roles=BOTH_PROVIDERS)
    assert configured.model_chain("chat") == [
        ("ollama", "local-1"),
        ("gemini", "cloud-1"),
    ]
    with pytest.raises(ValueError, match="no models"):
        configured.model_chain("embeddings")
    with pytest.raises(ValidationError):
        Settings(model_roles={"chat": ["missing-provider-prefix"]})
    with pytest.raises(ValidationError):
        Settings(model_roles={"chat": [":model"]})
