from pydantic import BaseModel


class HealthResponse(BaseModel):
    status: str
    version: str
    settings_loaded: bool
