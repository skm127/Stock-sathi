"""Application configuration loaded from environment variables."""

from __future__ import annotations

import os
from pathlib import Path
from typing import List

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parents[1]
REPO_ROOT = BACKEND_DIR.parent


class Settings(BaseSettings):
    """Runtime settings for StockSaathi."""

    stocksaathi_db_path: str = Field(
        default_factory=lambda: (
            "/tmp/stocksaathi.db"
            if os.environ.get("VERCEL")
            else str(BACKEND_DIR / "stocksaathi.db")
        )
    )
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173,http://localhost:4173,https://skm127.github.io"

    # Optional LLM config (Phase 3 explainer)
    nvidia_api_key: str = ""
    llm_api_key: str = ""
    llm_base_url: str = "https://integrate.api.nvidia.com/v1"
    llm_model: str = "nvidia/nemotron-3-ultra-550b-a55b"
    llm_timeout_seconds: float = 12.0
    llm_enable_thinking: bool = False

    # Optional WhatsApp Cloud API config (works in built-in Sandbox mode if unset)
    whatsapp_provider: str = "sandbox"
    whatsapp_access_token: str = ""
    whatsapp_phone_number_id: str = ""
    whatsapp_verify_token: str = "stocksaathi_verify_token"
    whatsapp_app_secret: str = ""
    whatsapp_graph_api_version: str = "v21.0"

    model_config = SettingsConfigDict(
        env_file=(str(REPO_ROOT / ".env"), str(BACKEND_DIR / ".env")),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    @property
    def resolved_whatsapp_provider(self) -> str:
        if (
            (self.whatsapp_provider or "").lower() == "meta_cloud" or bool(self.whatsapp_access_token)
        ) and bool(self.whatsapp_access_token) and bool(self.whatsapp_phone_number_id):
            return "meta_cloud"
        return "sandbox"

    @property
    def db_path(self) -> Path:
        p = Path(self.stocksaathi_db_path)
        if not p.is_absolute():
            p = REPO_ROOT / p
        return p

    @property
    def cors_origin_list(self) -> List[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def resolved_llm_api_key(self) -> str:
        return self.llm_api_key or self.nvidia_api_key or os.environ.get("NVIDIA_API_KEY", "")


settings = Settings()
