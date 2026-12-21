import json
import uuid
from datetime import UTC, datetime

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from gnosis.cost import Price, validate_price
from gnosis.models import (
    Account,
    AuditEntry,
    AuthSession,
    Conversation,
    Memory,
    Message,
    Nerve,
    NerveVersion,
    PriceEntry,
    Setting,
    TraceEvent,
    Turn,
    UsageRecord,
)


def _now() -> str:
    return datetime.now(UTC).isoformat()


class AccountRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def get(self) -> Account | None:
        return self.session.scalar(select(Account))

    def create(self, account: Account) -> Account:
        self.session.add(account)
        self.session.flush()
        return account


class AuthSessionRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def create(
        self,
        *,
        account_id: str,
        token_hash: str,
        csrf_token: str,
        created_at: str,
        expires_at: str,
    ) -> None:
        self.session.add(
            AuthSession(
                token_hash=token_hash,
                account_id=account_id,
                csrf_token=csrf_token,
                created_at=created_at,
                expires_at=expires_at,
            )
        )
        self.session.flush()

    def find(self, token_hash: str, now: str) -> AuthSession | None:
        return self.session.scalar(
            select(AuthSession).where(
                AuthSession.token_hash == token_hash,
                AuthSession.expires_at > now,
            )
        )

    def delete(self, token_hash: str) -> None:
        self.session.execute(delete(AuthSession).where(AuthSession.token_hash == token_hash))
        self.session.flush()

    def delete_expired(self, now: str) -> None:
        self.session.execute(delete(AuthSession).where(AuthSession.expires_at <= now))
        self.session.flush()


class SettingsRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def get(self, key: str) -> str | None:
        return self.session.scalar(select(Setting.json_value).where(Setting.key == key))

    def set(self, key: str, json_value: str) -> None:
        row = self.session.get(Setting, key)
        if row is None:
            self.session.add(Setting(key=key, json_value=json_value))
        else:
            row.json_value = json_value
        self.session.flush()


class ConversationRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def create(self, title: str = "") -> Conversation:
        row = Conversation(id=str(uuid.uuid4()), title=title, created_at=_now())
        self.session.add(row)
        self.session.flush()
        return row

    def get(self, conversation_id: str) -> Conversation | None:
        return self.session.get(Conversation, conversation_id)

    def messages(self, conversation_id: str) -> list[Message]:
        rows = self.session.scalars(
            select(Message)
            .join(Turn, Message.turn_id == Turn.id)
            .where(Turn.conversation_id == conversation_id)
            .order_by(Turn.created_at, Turn.id, Message.sequence)
        ).all()
        return list(rows)

    def history(self, conversation_id: str, *, exclude_turn_id: str) -> list[Message]:
        rows = self.session.scalars(
            select(Message)
            .join(Turn, Message.turn_id == Turn.id)
            .where(
                Turn.conversation_id == conversation_id,
                Message.turn_id != exclude_turn_id,
            )
            .order_by(Turn.created_at, Turn.id, Message.sequence)
        ).all()
        return list(rows)


class MemoryRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def add(
        self,
        *,
        type: str,
        source: str,
        text: str,
        conversation_id: str | None = None,
        through_turn_id: str | None = None,
    ) -> Memory:
        row = Memory(
            id=str(uuid.uuid4()),
            type=type,
            source=source,
            text=text,
            conversation_id=conversation_id,
            through_turn_id=through_turn_id,
            created_at=_now(),
        )
        self.session.add(row)
        self.session.flush()
        return row

    def latest_summary(self, conversation_id: str) -> Memory | None:
        return self.session.scalar(
            select(Memory)
            .where(
                Memory.conversation_id == conversation_id,
                Memory.type == "conversation_summary",
            )
            .order_by(Memory.created_at.desc(), Memory.id.desc())
            .limit(1)
        )

    def entries(
        self,
        *,
        type: str | None = None,
        conversation_id: str | None = None,
    ) -> list[Memory]:
        query = select(Memory).order_by(Memory.created_at, Memory.id)
        if type is not None:
            query = query.where(Memory.type == type)
        if conversation_id is not None:
            query = query.where(Memory.conversation_id == conversation_id)
        return list(self.session.scalars(query).all())


class NerveRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def create(
        self,
        *,
        slug: str,
        title: str,
        region: str,
        trigger: dict[str, object],
        action: str,
        priority: int = 50,
        score: float = 0.5,
        requires: tuple[str, ...] = (),
        enforcement: str = "advisory",
        scope: str = "global",
        local_only: bool = False,
        status: str = "draft",
        version: int = 1,
        why: str = "",
        how: str = "",
        project_id: str | None = None,
    ) -> Nerve:
        row = Nerve(
            id=str(uuid.uuid4()),
            slug=slug,
            title=title,
            region=region,
            trigger_json=json.dumps(trigger, sort_keys=True),
            action=action,
            why=why,
            how=how,
            priority=priority,
            score=score,
            requires_json=json.dumps(list(requires)),
            enforcement=enforcement,
            scope=scope,
            project_id=project_id,
            local_only=local_only,
            status=status,
            version=version,
        )
        self.session.add(row)
        self.session.flush()
        return row

    def get(self, nerve_id: str) -> Nerve | None:
        return self.session.get(Nerve, nerve_id)

    def get_by_slug(self, slug: str) -> Nerve | None:
        return self.session.scalar(select(Nerve).where(Nerve.slug == slug))

    def list_all(self) -> list[Nerve]:
        rows = self.session.scalars(select(Nerve).order_by(Nerve.priority.desc(), Nerve.slug)).all()
        return list(rows)

    def update_fields(self, nerve_id: str, fields: dict[str, object]) -> Nerve:
        row = self.session.get(Nerve, nerve_id)
        if row is None:
            raise KeyError(nerve_id)
        for key, value in fields.items():
            if key == "trigger":
                row.trigger_json = json.dumps(value, sort_keys=True)
            elif key == "requires":
                row.requires_json = json.dumps(list(value))
            else:
                setattr(row, key, value)
        self.session.flush()
        return row

    def add_version(
        self,
        *,
        nerve_id: str,
        version: int,
        snapshot: dict[str, object],
        valid_from: str,
        valid_to: str | None = None,
        reason: str | None = None,
    ) -> NerveVersion:
        row = NerveVersion(
            nerve_id=nerve_id,
            version=version,
            snapshot_json=json.dumps(snapshot, sort_keys=True),
            valid_from=valid_from,
            valid_to=valid_to,
            reason=reason,
        )
        self.session.add(row)
        self.session.flush()
        return row

    def close_version(self, nerve_id: str, version: int, valid_to: str) -> None:
        row = self.session.get(NerveVersion, (nerve_id, version))
        if row is None:
            return
        row.valid_to = valid_to
        self.session.flush()

    def versions(self, nerve_id: str) -> list[NerveVersion]:
        rows = self.session.scalars(
            select(NerveVersion)
            .where(NerveVersion.nerve_id == nerve_id)
            .order_by(NerveVersion.version)
        ).all()
        return list(rows)

    def get_version(self, nerve_id: str, version: int) -> NerveVersion | None:
        return self.session.get(NerveVersion, (nerve_id, version))


class AuditRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def add(
        self,
        *,
        action: str,
        entity_type: str,
        entity_id: str,
        data: dict[str, object],
        actor: str | None = None,
    ) -> AuditEntry:
        row = AuditEntry(
            id=str(uuid.uuid4()),
            actor=actor,
            action=action,
            entity_type=entity_type,
            entity_id=entity_id,
            data_json=json.dumps(data, sort_keys=True),
            created_at=_now(),
        )
        self.session.add(row)
        self.session.flush()
        return row

    def entries(
        self,
        *,
        entity_type: str | None = None,
        entity_id: str | None = None,
    ) -> list[AuditEntry]:
        query = select(AuditEntry).order_by(AuditEntry.created_at, AuditEntry.id)
        if entity_type is not None:
            query = query.where(AuditEntry.entity_type == entity_type)
        if entity_id is not None:
            query = query.where(AuditEntry.entity_id == entity_id)
        return list(self.session.scalars(query).all())


class TurnRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def create_turn(self, *, conversation_id: str, model: str, user_message: str) -> str:
        now = _now()
        if self.session.get(Conversation, conversation_id) is None:
            self.session.add(Conversation(id=conversation_id, title="", created_at=now))
        turn_id = str(uuid.uuid4())
        self.session.add(
            Turn(
                id=turn_id,
                conversation_id=conversation_id,
                model=model,
                prompt_hash="",
                status="running",
                created_at=now,
            )
        )
        self.session.add(
            Message(
                id=str(uuid.uuid4()),
                turn_id=turn_id,
                sequence=1,
                role="user",
                content=user_message,
                created_at=now,
            )
        )
        self.session.flush()
        return turn_id

    def add_event(self, turn_id: str, sequence: int, kind: str, data: dict[str, object]) -> None:
        self.session.add(
            TraceEvent(
                turn_id=turn_id,
                sequence=sequence,
                kind=kind,
                data_json=json.dumps(data, sort_keys=True),
            )
        )
        self.session.flush()

    def set_prompt_hash(self, turn_id: str, prompt_hash: str) -> None:
        turn = self.session.get(Turn, turn_id)
        if turn is None:
            raise KeyError(turn_id)
        turn.prompt_hash = prompt_hash
        self.session.flush()

    def set_model(self, turn_id: str, model: str) -> None:
        turn = self.session.get(Turn, turn_id)
        if turn is None:
            raise KeyError(turn_id)
        turn.model = model
        self.session.flush()

    def add_message(
        self,
        turn_id: str,
        role: str,
        content: str,
        *,
        status: str = "done",
        provider: str | None = None,
        model: str | None = None,
    ) -> Message:
        current = self.session.scalar(
            select(func.max(Message.sequence)).where(Message.turn_id == turn_id)
        )
        message = Message(
            id=str(uuid.uuid4()),
            turn_id=turn_id,
            sequence=(current or 0) + 1,
            role=role,
            content=content,
            status=status,
            provider=provider,
            model=model,
            created_at=_now(),
        )
        self.session.add(message)
        self.session.flush()
        return message

    def finish_turn(
        self,
        turn_id: str,
        *,
        status: str,
        reply: str | None = None,
        provider: str | None = None,
        model: str | None = None,
    ) -> None:
        turn = self.session.get(Turn, turn_id)
        if turn is None:
            raise KeyError(turn_id)
        turn.status = status
        if reply is not None:
            self.add_message(
                turn_id, "assistant", reply, status="done", provider=provider, model=model
            )
        self.session.flush()

    def get(self, turn_id: str) -> Turn | None:
        return self.session.get(Turn, turn_id)

    def trace_events(self, turn_id: str, after: int = 0) -> list[tuple[str, dict[str, object]]]:
        return [(kind, data) for _, kind, data in self.trace_events_after(turn_id, after)]

    def trace_events_after(
        self, turn_id: str, after: int
    ) -> list[tuple[int, str, dict[str, object]]]:
        rows = self.session.scalars(
            select(TraceEvent)
            .where(TraceEvent.turn_id == turn_id, TraceEvent.sequence > after)
            .order_by(TraceEvent.sequence)
        ).all()
        return [(row.sequence, row.kind, json.loads(row.data_json)) for row in rows]


class PriceRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def set(
        self,
        *,
        provider: str,
        model: str,
        input_per_million: float,
        output_per_million: float,
        effective_from: str,
    ) -> Price:
        price = validate_price(
            provider=provider,
            model=model,
            input_per_million=input_per_million,
            output_per_million=output_per_million,
            effective_from=effective_from,
        )
        row = self.session.scalar(
            select(PriceEntry).where(
                PriceEntry.provider == price.provider,
                PriceEntry.model == price.model,
                PriceEntry.effective_from == price.effective_from,
            )
        )
        if row is None:
            self.session.add(
                PriceEntry(
                    id=str(uuid.uuid4()),
                    provider=price.provider,
                    model=price.model,
                    input_per_million=price.input_per_million,
                    output_per_million=price.output_per_million,
                    effective_from=price.effective_from,
                    created_at=_now(),
                )
            )
        else:
            row.input_per_million = price.input_per_million
            row.output_per_million = price.output_per_million
        self.session.flush()
        return price

    def entries(self, provider: str, model: str) -> list[Price]:
        rows = self.session.scalars(
            select(PriceEntry)
            .where(PriceEntry.provider == provider, PriceEntry.model == model)
            .order_by(PriceEntry.effective_from)
        ).all()
        return [
            Price(
                provider=row.provider,
                model=row.model,
                input_per_million=row.input_per_million,
                output_per_million=row.output_per_million,
                effective_from=row.effective_from,
            )
            for row in rows
        ]


class UsageRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def record(
        self,
        *,
        turn_id: str,
        provider: str,
        model: str,
        input_tokens: int,
        output_tokens: int,
        estimated_cost: float,
        price_effective_from: str | None = None,
    ) -> str:
        if input_tokens < 0 or output_tokens < 0:
            raise ValueError("token counts must not be negative")
        if estimated_cost < 0:
            raise ValueError("estimated cost must not be negative")
        record_id = str(uuid.uuid4())
        self.session.add(
            UsageRecord(
                id=record_id,
                turn_id=turn_id,
                provider=provider,
                model=model,
                input_tokens=input_tokens,
                output_tokens=output_tokens,
                estimated_cost=estimated_cost,
                price_effective_from=price_effective_from,
                created_at=_now(),
            )
        )
        self.session.flush()
        return record_id

    def for_turn(self, turn_id: str) -> UsageRecord | None:
        return self.session.scalar(select(UsageRecord).where(UsageRecord.turn_id == turn_id))
