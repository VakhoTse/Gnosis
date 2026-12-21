"""Settings for the server.

This is the only module that reads environment variables (INV-06). Secrets do not
live in settings; provider keys go to the keychain or the encrypted key file.
"""

import os
from typing import Literal

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    gnosis_access_mode: Literal["private", "network"] = "private"
    gnosis_port: int = Field(8080, ge=1, le=65535)
    gnosis_data_dir: str = "./data"
    ollama_base_url: str = "http://127.0.0.1:11434"
    chat_model: str = "hf.co/adriandj3/Liquid-Fusion-VL-2B:Q4_K_M"
    embed_model: str = "nomic-embed-text:v1.5"
    gemini_chat_model: str = "gemini-3.5-flash-lite"
    model_capabilities: dict[str, list[str]] = Field(default_factory=dict)
    model_roles: dict[str, list[str]] = Field(default_factory=dict)
    max_nerves_per_turn: int = Field(12, ge=1)
    nerve_token_budget: int = Field(1200, ge=1)
    compaction_threshold: float = Field(0.8, gt=0, lt=1)
    retention_days: int = Field(90, ge=7)
    session_ttl_hours: int = Field(12, ge=1)
    login_max_attempts: int = Field(5, ge=1)
    login_window_seconds: int = Field(300, ge=1)
    num_ctx: int = Field(8192, ge=1)
    identity: str = (
        "You are Gnosis, a self-hosted AI assistant. Help with the user's request "
        "honestly and clearly."
    )
    safety_baseline: str = (
        "Safety comes first: never help with harm to people, illegal activity, "
        "or hiding destructive actions."
    )

    @field_validator("model_roles")
    @classmethod
    def valid_model_roles(cls, value: dict[str, list[str]]) -> dict[str, list[str]]:
        for role, entries in value.items():
            for entry in entries:
                provider, sep, model = entry.partition(":")
                if not sep or not provider.strip() or not model.strip():
                    raise ValueError(f"model role {role} entry must be provider:model: {entry!r}")
        return value

    def model_chain(self, role: str = "chat") -> list[tuple[str, str]]:
        entries = self.model_roles.get(role)
        if entries is None:
            entries = [f"ollama:{self.chat_model}"] if role == "chat" else []
        chain: list[tuple[str, str]] = []
        for entry in entries:
            provider, _, model = entry.partition(":")
            chain.append((provider.strip(), model.strip()))
        if not chain:
            raise ValueError(f"model role {role} has no models configured")
        return chain


def key_passphrase() -> str | None:
    value = os.environ.get("GNOSIS_KEY_PASSPHRASE")
    return value or None
