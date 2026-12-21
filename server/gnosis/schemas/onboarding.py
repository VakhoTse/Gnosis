from typing import Literal

from pydantic import BaseModel, Field, field_validator

USES = {"writing", "coding", "research", "design", "learning", "business", "personal", "other"}


class OnboardingAnswers(BaseModel):
    uses: list[str] = Field(default_factory=list)
    sub_topics: dict[str, str] = Field(default_factory=dict)
    tools: list[str] = Field(default_factory=list)
    detail_level: str | None = None
    tone: str | None = None
    ask_before_large_tasks: bool | None = None
    approval_level: str | None = None
    save_memories: bool = True
    language: str | None = None

    @field_validator("uses")
    @classmethod
    def valid_uses(cls, value: list[str]) -> list[str]:
        cleaned: list[str] = []
        for item in value:
            name = item.strip().lower()
            if name not in USES:
                raise ValueError(f"unknown use: {item}")
            if name not in cleaned:
                cleaned.append(name)
        return cleaned

    @field_validator("tools")
    @classmethod
    def clean_tools(cls, value: list[str]) -> list[str]:
        cleaned = [item.strip() for item in value if item.strip()]
        if any(len(item) > 100 for item in cleaned):
            raise ValueError("tool name is too long")
        return cleaned

    @field_validator("sub_topics")
    @classmethod
    def clean_sub_topics(cls, value: dict[str, str]) -> dict[str, str]:
        cleaned: dict[str, str] = {}
        for key, text in value.items():
            name = key.strip().lower()
            if name not in USES:
                raise ValueError(f"unknown use: {key}")
            cleaned[name] = text.strip()[:300]
        return cleaned

    @field_validator("detail_level", "tone", "approval_level", "language")
    @classmethod
    def clean_short_text(cls, value: str | None) -> str | None:
        if value is None:
            return None
        value = value.strip()
        if not value:
            return None
        if len(value) > 100:
            raise ValueError("answer is too long")
        return value


class OnboardingRequest(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    path: Literal["questions", "manual"]
    answers: OnboardingAnswers = Field(default_factory=OnboardingAnswers)

    @field_validator("name")
    @classmethod
    def name_not_blank(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("name is required")
        return value


class OnboardingConfirmRequest(OnboardingRequest):
    selected: list[str]


class OnboardingNerve(BaseModel):
    slug: str
    title: str
    region: str
    enforcement: str
    priority: int
    scope: str
    status: str
    requires: list[str]
    local_only: bool
    trigger: dict[str, object]
    action: str
    why: str
    how: str


class OnboardingMemory(BaseModel):
    type: str
    source: str
    text: str


class OnboardingItem(BaseModel):
    key: str
    kind: Literal["nerve", "memory"]
    pack: str
    pack_version: int
    title: str
    nerve: OnboardingNerve | None = None
    memory: OnboardingMemory | None = None


class OnboardingPack(BaseModel):
    id: str
    title: str
    version: int
    items: list[OnboardingItem]


class OnboardingPreview(BaseModel):
    name: str
    path: Literal["questions", "manual"]
    packs: list[OnboardingPack]


class OnboardingCreatedItem(BaseModel):
    key: str
    kind: Literal["nerve", "memory"]
    id: str


class OnboardingConfirmResponse(BaseModel):
    name: str
    path: Literal["questions", "manual"]
    created: list[OnboardingCreatedItem]
