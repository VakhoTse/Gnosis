from pydantic import BaseModel, Field, field_validator


class ConversationCreate(BaseModel):
    title: str = Field(default="", max_length=200)

    @field_validator("title")
    @classmethod
    def title_stripped(cls, value: str) -> str:
        return value.strip()


class ConversationResponse(BaseModel):
    id: str
    title: str
    created_at: str


class MessageResponse(BaseModel):
    id: str
    turn_id: str
    role: str
    content: str
    summary: bool
    status: str = "done"
    provider: str | None = None
    model: str | None = None
    created_at: str


class ConversationSummaryResponse(BaseModel):
    id: str
    text: str
    through_turn_id: str | None = None
    created_at: str


class ConversationHistory(BaseModel):
    id: str
    title: str
    created_at: str
    messages: list[MessageResponse]
    summaries: list[ConversationSummaryResponse] = []
