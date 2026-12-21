import asyncio
from pathlib import Path

from sqlalchemy.orm import Session

from gnosis.config import Settings
from gnosis.db.connection import migrate
from gnosis.db.repositories import (
    ConversationRepository,
    MemoryRepository,
    TurnRepository,
)
from gnosis.providers.base import StreamChunk, Usage
from gnosis.services.conversations import conversation_history
from gnosis.services.turns import SUMMARY_SYSTEM, run_turn


class RecordingAdapter:
    provider = "ollama"

    def __init__(self, reply: str = "ok") -> None:
        self.reply = reply
        self.calls: list[list[dict[str, str]]] = []

    async def get_capabilities(self, model: str) -> frozenset[str]:
        return frozenset({"completion"})

    def chat_stream(self, model, messages, options=None):
        self.calls.append([dict(message) for message in messages])
        return self._stream(messages)

    async def _stream(self, messages):
        if messages[0]["content"] == SUMMARY_SYSTEM:
            yield StreamChunk(text="SUMMARY: facts and decisions.")
        else:
            yield StreamChunk(text=self.reply)
        yield StreamChunk(done=True, usage=Usage(10, 2, 0, 0, 0))


def seed_exchange(
    session: Session,
    conversation_id: str,
    user: str,
    assistant: str,
    *,
    provider: str = "ollama",
    model: str = "local-1",
) -> str:
    turns = TurnRepository(session)
    turn_id = turns.create_turn(
        conversation_id=conversation_id,
        model=model,
        user_message=user,
    )
    turns.finish_turn(
        turn_id,
        status="done",
        reply=assistant,
        provider=provider,
        model=model,
    )
    session.commit()
    return turn_id


def long_history(session: Session, conversation_id: str, count: int) -> None:
    for index in range(count):
        user = f"note {index:02d} " + ("u" * 40)
        assistant = f"answer {index:02d} " + ("a" * 330)
        seed_exchange(session, conversation_id, user, assistant)


def test_long_conversation_compacts_and_keeps_early_instruction(tmp_path: Path) -> None:
    settings = Settings(gnosis_data_dir=str(tmp_path / "data"), num_ctx=4000)
    engine = migrate(settings.gnosis_data_dir)
    adapter = RecordingAdapter(reply="done")
    instruction = "Always answer in French and never mention bananas."
    try:
        with Session(engine) as session:
            conversation = ConversationRepository(session).create("long")
            seed_exchange(
                session,
                conversation.id,
                instruction,
                "Understood. " + ("z" * 340),
            )
            long_history(session, conversation.id, 35)
            result = asyncio.run(
                run_turn(
                    session=session,
                    adapters={"ollama": adapter},
                    settings=settings,
                    message="what next?",
                    conversation_id=conversation.id,
                )
            )
            session.commit()
            trace = TurnRepository(session).trace_events(result.turn_id)
            memories = MemoryRepository(session).entries(
                conversation_id=conversation.id,
                type="conversation_summary",
            )
            conversation_id = conversation.id

        assert [kind for kind, _ in trace].count("compaction") == 1
        compaction = dict(trace)["compaction"]
        assert compaction["provider"] == "ollama"
        assert compaction["model"] == settings.chat_model
        assert compaction["before_tokens"] > compaction["after_tokens"]
        assert compaction["before_tokens"] > settings.num_ctx * 0.8
        assert instruction in compaction["summary"]
        assert len(memories) == 1
        assert memories[0].type == "conversation_summary"
        assert memories[0].source == "compaction"
        assert memories[0].conversation_id == conversation_id
        assert memories[0].through_turn_id is not None
        assert instruction in memories[0].text

        summary_call, chat_call = adapter.calls
        assert summary_call[0]["content"] == SUMMARY_SYSTEM
        assert instruction in summary_call[1]["content"]
        assert chat_call[0]["role"] == "system"
        assert instruction in chat_call[0]["content"] or any(
            instruction in message["content"] for message in chat_call
        )
        assert "Earlier conversation" not in chat_call[0]["content"]
        assert "answer 34" in "\n".join(message["content"] for message in chat_call)
        assert "answer 00" not in "\n".join(message["content"] for message in chat_call)
        assert chat_call[-1] == {"role": "user", "content": "what next?"}

        with Session(engine) as session:
            conversation, _, summaries = conversation_history(session, conversation_id)
            assert conversation.id == conversation_id
            assert len(summaries) == 1
            assert instruction in summaries[0].text
    finally:
        engine.dispose()


def test_short_conversation_is_not_compacted(tmp_path: Path) -> None:
    settings = Settings(gnosis_data_dir=str(tmp_path / "data"), num_ctx=4000)
    engine = migrate(settings.gnosis_data_dir)
    adapter = RecordingAdapter()
    try:
        with Session(engine) as session:
            conversation = ConversationRepository(session).create("short")
            seed_exchange(session, conversation.id, "hello", "hi there")
            result = asyncio.run(
                run_turn(
                    session=session,
                    adapters={"ollama": adapter},
                    settings=settings,
                    message="again",
                    conversation_id=conversation.id,
                )
            )
            session.commit()
            trace = TurnRepository(session).trace_events(result.turn_id)
            memories = MemoryRepository(session).entries(
                conversation_id=conversation.id,
                type="conversation_summary",
            )

        assert all(kind != "compaction" for kind, _ in trace)
        assert memories == []
        assert len(adapter.calls) == 1
        assert adapter.calls[0][0]["content"].find("Conversation summary") == -1
        assert {"role": "user", "content": "hello"} in adapter.calls[0]
    finally:
        engine.dispose()


def test_local_only_compaction_uses_local_model(tmp_path: Path) -> None:
    settings = Settings(
        gnosis_data_dir=str(tmp_path / "data"),
        num_ctx=4000,
        model_roles={"chat": ["gemini:cloud-1", "ollama:local-1"]},
    )
    engine = migrate(settings.gnosis_data_dir)
    cloud = RecordingAdapter()
    cloud.provider = "gemini"
    local = RecordingAdapter()
    try:
        with Session(engine) as session:
            conversation = ConversationRepository(session).create("private")
            long_history(session, conversation.id, 36)
            result = asyncio.run(
                run_turn(
                    session=session,
                    adapters={"ollama": local, "gemini": cloud},
                    settings=settings,
                    message="stay local",
                    conversation_id=conversation.id,
                    local_only=True,
                )
            )
            session.commit()
            trace = TurnRepository(session).trace_events(result.turn_id)

        assert cloud.calls == []
        assert len(local.calls) == 2
        assert local.calls[0][0]["content"] == SUMMARY_SYSTEM
        compaction = dict(trace)["compaction"]
        assert compaction["provider"] == "ollama"
        assert compaction["model"] == "local-1"
        assert result.provider == "ollama"
    finally:
        engine.dispose()


def test_latest_summary_is_reused_and_hides_summarized_turns(tmp_path: Path) -> None:
    settings = Settings(gnosis_data_dir=str(tmp_path / "data"), num_ctx=4000)
    engine = migrate(settings.gnosis_data_dir)
    adapter = RecordingAdapter()
    try:
        with Session(engine) as session:
            conversation = ConversationRepository(session).create("resumed")
            old_turn = seed_exchange(session, conversation.id, "old secret", "old reply")
            recent_turn = seed_exchange(session, conversation.id, "recent hello", "recent reply")
            MemoryRepository(session).add(
                type="conversation_summary",
                source="compaction",
                text="Earlier summary with the old decision.",
                conversation_id=conversation.id,
                through_turn_id=old_turn,
            )
            session.commit()
            result = asyncio.run(
                run_turn(
                    session=session,
                    adapters={"ollama": adapter},
                    settings=settings,
                    message="continue",
                    conversation_id=conversation.id,
                )
            )
            session.commit()
            assert result.conversation_id == conversation.id
            assert recent_turn != old_turn

        sent = adapter.calls[0]
        joined = "\n".join(message["content"] for message in sent)
        assert "Earlier summary with the old decision." in sent[1]["content"]
        assert "old secret" not in joined
        assert "recent hello" in joined
        assert sent[-1] == {"role": "user", "content": "continue"}
    finally:
        engine.dispose()
