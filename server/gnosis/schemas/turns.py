from pydantic import BaseModel, Field, field_validator


class SendMessageRequest(BaseModel):
    message: str = Field(min_length=1, max_length=32000)
    local_only: bool = False

    @field_validator("message")
    @classmethod
    def message_not_blank(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("message is required")
        return value


class TraceEvent(BaseModel):
    sequence: int
    kind: str
    data: dict[str, object]


class TurnCreatedResponse(BaseModel):
    conversation_id: str
    turn_id: str
    status: str


class TurnTraceResponse(BaseModel):
    turn_id: str
    events: list[TraceEvent]
