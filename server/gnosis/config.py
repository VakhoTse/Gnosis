"""Settings for the server.

This is the only module that reads environment variables (INV-06). Secrets do not
live in settings; provider keys go to the keychain or the encrypted key file.
"""

from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    gnosis_access_mode: Literal["private", "network"] = "private"
    gnosis_port: int = Field(8080, ge=1, le=65535)
    gnosis_data_dir: str = "./data"
    ollama_base_url: str = "http://127.0.0.1:11434"
    chat_model: str = "hf.co/adriandj3/Liquid-Fusion-VL-2B:Q4_K_M"
    embed_model: str = "nomic-embed-text:v1.5"
    max_nerves_per_turn: int = Field(12, ge=1)
    nerve_token_budget: int = Field(1200, ge=1)
    compaction_threshold: float = Field(0.8, gt=0, lt=1)
    retention_days: int = Field(90, ge=7)
