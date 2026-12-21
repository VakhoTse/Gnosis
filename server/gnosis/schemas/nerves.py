import re
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from gnosis.capabilities import CAPABILITIES
from gnosis.nerve_files import (
    ENFORCEMENTS,
    REGIONS,
    SCOPES,
    SLUG_PATTERN,
    STATUSES,
    TRIGGER_TYPES,
)

TRIGGER_KINDS = TRIGGER_TYPES | {"all", "any"}


def _check_trigger(value: Any) -> None:
    if not isinstance(value, dict) or len(value) != 1:
        raise ValueError("trigger must be an object with exactly one key")
    kind, inner = next(iter(value.items()))
    if kind not in TRIGGER_KINDS:
        raise ValueError(f"unknown trigger type: {kind}")
    if kind == "always":
        if not isinstance(inner, bool):
            raise ValueError("always trigger must be true or false")
    elif kind == "keyword":
        if not isinstance(inner, str) or not inner:
            raise ValueError("keyword trigger must be a non-empty pattern")
        try:
            re.compile(inner)
        except re.error as exc:
            raise ValueError(f"invalid regular expression: {exc}") from None
    elif kind in {"all", "any"}:
        if not isinstance(inner, list) or not inner:
            raise ValueError(f"{kind} trigger must be a non-empty list of conditions")
        for condition in inner:
            _check_trigger(condition)
    elif not isinstance(inner, str) or not inner:
        raise ValueError(f"{kind} trigger must be a non-empty string")


class NerveResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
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
    version: int


class NerveEditRequest(BaseModel):
    expected_version: int = Field(ge=1)
    slug: str | None = None
    title: str | None = None
    region: str | None = None
    enforcement: str | None = None
    priority: int | None = Field(default=None, ge=1, le=100)
    scope: str | None = None
    status: str | None = None
    requires: list[str] | None = None
    local_only: bool | None = None
    trigger: dict[str, object] | None = None
    action: str | None = None
    why: str | None = None
    how: str | None = None

    @field_validator("slug")
    @classmethod
    def valid_slug(cls, value: str | None) -> str | None:
        if value is not None and not SLUG_PATTERN.match(value):
            raise ValueError("slug must be lowercase words joined by hyphens")
        return value

    @field_validator("title", "action")
    @classmethod
    def non_empty(cls, value: str | None) -> str | None:
        if value is not None and not value.strip():
            raise ValueError("must be a non-empty string")
        return value

    @field_validator("region")
    @classmethod
    def valid_region(cls, value: str | None) -> str | None:
        if value is not None and value not in REGIONS:
            raise ValueError(f"region must be one of {sorted(REGIONS)}")
        return value

    @field_validator("enforcement")
    @classmethod
    def valid_enforcement(cls, value: str | None) -> str | None:
        if value is not None and value not in ENFORCEMENTS:
            raise ValueError(f"enforcement must be one of {sorted(ENFORCEMENTS)}")
        return value

    @field_validator("scope")
    @classmethod
    def valid_scope(cls, value: str | None) -> str | None:
        if value is not None and value not in SCOPES:
            raise ValueError(f"scope must be one of {sorted(SCOPES)}")
        return value

    @field_validator("status")
    @classmethod
    def valid_status(cls, value: str | None) -> str | None:
        if value is not None and value not in STATUSES:
            raise ValueError(f"status must be one of {sorted(STATUSES)}")
        return value

    @field_validator("requires")
    @classmethod
    def valid_requires(cls, value: list[str] | None) -> list[str] | None:
        if value is not None:
            unknown = [item for item in value if item not in CAPABILITIES]
            if unknown:
                raise ValueError(f"unknown capability: {unknown[0]}")
        return value

    @field_validator("trigger")
    @classmethod
    def valid_trigger(cls, value: dict[str, object] | None) -> dict[str, object] | None:
        if value is not None:
            _check_trigger(value)
        return value

    @model_validator(mode="after")
    def at_least_one_change(self) -> "NerveEditRequest":
        editable = self.model_fields_set - {"expected_version"}
        if not any(getattr(self, name) is not None for name in editable):
            raise ValueError("at least one field must be provided")
        return self


class NerveRestoreRequest(BaseModel):
    version: int = Field(ge=1)
    expected_version: int = Field(ge=1)


class NerveVersionResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    version: int
    valid_from: str
    valid_to: str | None
    reason: str | None
    snapshot: dict[str, object]
