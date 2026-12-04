"""Application configuration.

All secrets are read from environment variables (see .env.example). The API key
is never exposed to the frontend and never logged.
"""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT_DIR = Path(__file__).resolve().parents[2]
BACKEND_DIR = ROOT_DIR / "backend"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(BACKEND_DIR / ".env", ROOT_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    # ---- AgentRouter / DeepSeek -------------------------------------------
    agentrouter_base_url: str = "https://agentrouter.org/v1"
    agentrouter_api_key: str = ""
    # Optional: additional keys (comma or newline separated). They are used
    # round-robin with automatic failover on 401/403/429.
    agentrouter_api_keys: str = ""
    agentrouter_model: str = "deepseek-v4.1-flash"
    # AgentRouter's WAF rejects requests that do not look like a known coding
    # client. This fingerprint is required; it is not a bypass, just a client
    # identifier the gateway allow-lists. See README "Verified API behaviour".
    agentrouter_user_agent: str = "opencode/0.5.0"
    agentrouter_timeout_s: float = 180.0
    agentrouter_max_retries: int = 3
    agentrouter_retry_base_delay: float = 2.0
    # Max concurrent DeepSeek calls during the multi-stage pipeline.
    agentrouter_max_concurrency: int = 3
    # DeepSeek is a reasoning model: 'medium' balances quality and token burn.
    # Accepted by the gateway: minimal | low | medium | high | "" (empty = default)
    agentrouter_reasoning_effort: str = "medium"

    # ---- Storage ----------------------------------------------------------
    storage_dir: Path = ROOT_DIR / "storage"
    upload_max_mb: int = 15
    max_text_chars: int = 120_000
    max_supporting_docs: int = 6
    retention_hours: int = 72  # temp upload cleanup window

    # ---- HTTP / CORS ------------------------------------------------------
    cors_origins: str = "http://localhost:3000,http://127.0.0.1:3000"
    api_prefix: str = "/api"
    log_level: str = "INFO"

    # ---- LaTeX ------------------------------------------------------------
    latex_compiler: str = ""  # auto-detected if empty (pdflatex/xelatex/latexmk)
    latex_timeout_s: int = 60

    @property
    def api_keys(self) -> list[str]:
        """All configured AgentRouter keys, primary first, de-duplicated."""
        raw = ",".join(x for x in (self.agentrouter_api_key, self.agentrouter_api_keys) if x)
        keys: list[str] = []
        for part in raw.replace("\n", ",").split(","):
            k = part.strip().strip('"').strip("'")
            if k and k not in keys:
                keys.append(k)
        return keys

    def cors_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def uploads_dir(self) -> Path:
        return self.storage_dir / "uploads"

    @property
    def generated_dir(self) -> Path:
        return self.storage_dir / "generated"

    @property
    def db_path(self) -> Path:
        return self.storage_dir / "app.db"

    def ensure_dirs(self) -> None:
        for d in (self.storage_dir, self.uploads_dir, self.generated_dir):
            d.mkdir(parents=True, exist_ok=True)

    @property
    def max_upload_bytes(self) -> int:
        return self.upload_max_mb * 1024 * 1024


@lru_cache
def get_settings() -> Settings:
    s = Settings()
    s.ensure_dirs()
    return s
