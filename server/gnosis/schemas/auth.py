from pydantic import BaseModel, Field, field_validator


class SetupRequest(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    password: str = Field(min_length=8, max_length=1024)

    @field_validator("name")
    @classmethod
    def name_not_blank(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("name is required")
        return value


class LoginRequest(BaseModel):
    password: str = Field(min_length=1, max_length=1024)


class SetupResponse(BaseModel):
    name: str
    access_mode: str
    csrf_token: str


class LoginResponse(BaseModel):
    name: str
    csrf_token: str


class LogoutResponse(BaseModel):
    logged_out: bool


class SessionStatus(BaseModel):
    setup_required: bool
    authenticated: bool
    name: str | None
    access_mode: str | None
    csrf_token: str | None
