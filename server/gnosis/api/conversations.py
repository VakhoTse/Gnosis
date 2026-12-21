import asyncio
import json
from collections.abc import AsyncIterator, Sequence

from fastapi import APIRouter, Header, HTTPException, Query, Request, status
from fastapi.responses import StreamingResponse
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session

from gnosis.api.deps import DbSession, SessionAuth, WriteAuth
from gnosis.db.repositories import TurnRepository
from gnosis.schemas.conversations import (
    ConversationCreate,
    ConversationHistory,
    ConversationResponse,
    ConversationSummaryResponse,
    MessageResponse,
)
from gnosis.schemas.turns import (
    SendMessageRequest,
    TraceEvent,
    TurnCreatedResponse,
    TurnTraceResponse,
)
from gnosis.services.conversations import (
    ConversationNotFoundError,
    conversation_history,
    create_conversation,
)
from gnosis.services.nerves import engine_nerves
from gnosis.services.turns import (
    TurnNotFoundError,
    require_turn,
    run_turn,
    start_turn,
    turn_trace,
)

router = APIRouter(prefix="/api")


def _trace_events(trace: Sequence[tuple[str, dict[str, object]]]) -> list[TraceEvent]:
    return [
        TraceEvent(sequence=sequence, kind=kind, data=data)
        for sequence, (kind, data) in enumerate(trace, start=1)
    ]


@router.post(
    "/conversations",
    status_code=status.HTTP_201_CREATED,
    response_model=ConversationResponse,
)
def create_conversation_route(
    payload: ConversationCreate,
    _auth: WriteAuth,
    db: DbSession,
) -> ConversationResponse:
    conversation = create_conversation(db, payload.title)
    db.commit()
    return ConversationResponse(
        id=conversation.id,
        title=conversation.title,
        created_at=conversation.created_at,
    )


@router.get("/conversations/{conversation_id}", response_model=ConversationHistory)
def conversation_history_route(
    conversation_id: str,
    _auth: SessionAuth,
    db: DbSession,
) -> ConversationHistory:
    try:
        conversation, messages, summaries = conversation_history(db, conversation_id)
    except ConversationNotFoundError:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="conversation not found"
        ) from None
    return ConversationHistory(
        id=conversation.id,
        title=conversation.title,
        created_at=conversation.created_at,
        messages=[
            MessageResponse(
                id=message.id,
                turn_id=message.turn_id,
                role=message.role,
                content=message.content,
                summary=False,
                status=message.status,
                provider=message.provider,
                model=message.model,
                created_at=message.created_at,
            )
            for message in messages
        ],
        summaries=[
            ConversationSummaryResponse(
                id=summary.id,
                text=summary.text,
                through_turn_id=summary.through_turn_id,
                created_at=summary.created_at,
            )
            for summary in summaries
        ],
    )


async def _run_turn(app, turn_id: str, message: str, local_only: bool) -> None:
    with Session(app.state.engine) as session:
        try:
            await run_turn(
                session=session,
                adapters=app.state.adapters,
                settings=app.state.settings,
                message=message,
                nerves=engine_nerves(session),
                turn_id=turn_id,
                local_only=local_only,
            )
        except Exception:
            return


@router.post(
    "/conversations/{conversation_id}/turns",
    status_code=status.HTTP_201_CREATED,
    response_model=TurnCreatedResponse,
)
async def send_message_route(
    conversation_id: str,
    payload: SendMessageRequest,
    request: Request,
    _auth: WriteAuth,
    db: DbSession,
) -> TurnCreatedResponse:
    settings = request.app.state.settings
    try:
        turn_id = start_turn(db, settings, conversation_id, payload.message)
    except ConversationNotFoundError:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="conversation not found"
        ) from None
    db.commit()
    task = asyncio.create_task(_run_turn(request.app, turn_id, payload.message, payload.local_only))
    request.app.state.turn_tasks.add(task)
    task.add_done_callback(request.app.state.turn_tasks.discard)
    return TurnCreatedResponse(
        conversation_id=conversation_id,
        turn_id=turn_id,
        status="running",
    )


def _format_event(sequence: int, kind: str, data: dict[str, object]) -> str:
    payload = json.dumps({"sequence": sequence, "kind": kind, "data": data}, sort_keys=True)
    return f"id: {sequence}\nevent: {kind}\ndata: {payload}\n\n"


async def _event_stream(engine: Engine, turn_id: str, after: int) -> AsyncIterator[str]:
    last = after
    while True:
        with Session(engine) as session:
            turns = TurnRepository(session)
            rows = turns.trace_events_after(turn_id, last)
            turn = turns.get(turn_id)
        for sequence, kind, data in rows:
            yield _format_event(sequence, kind, data)
            last = sequence
        if any(kind in ("done", "error") for _, kind, _ in rows):
            return
        if turn is None or turn.status in ("done", "error"):
            return
        await asyncio.sleep(0.05)


def _last_sequence(header: str | None, query: int) -> int:
    after = query
    if header is not None and header.isdigit():
        after = max(after, int(header))
    return after


@router.get(
    "/turns/{turn_id}/events",
    responses={200: {"content": {"text/event-stream": {}}}},
)
async def turn_events_route(
    turn_id: str,
    request: Request,
    _auth: SessionAuth,
    db: DbSession,
    last_event_id: str | None = Header(default=None, alias="Last-Event-ID"),
    last_sequence: int = Query(0, ge=0),
) -> StreamingResponse:
    try:
        require_turn(db, turn_id)
    except TurnNotFoundError:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="turn not found"
        ) from None
    after = _last_sequence(last_event_id, last_sequence)
    return StreamingResponse(
        _event_stream(request.app.state.engine, turn_id, after),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@router.get("/turns/{turn_id}/trace", response_model=TurnTraceResponse)
def turn_trace_route(
    turn_id: str,
    _auth: SessionAuth,
    db: DbSession,
) -> TurnTraceResponse:
    try:
        trace = turn_trace(db, turn_id)
    except TurnNotFoundError:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="turn not found"
        ) from None
    return TurnTraceResponse(turn_id=turn_id, events=_trace_events(trace))
