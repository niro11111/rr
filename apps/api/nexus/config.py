"""Runtime configuration. All values come from environment variables (prefix NEXUS_)."""

from __future__ import annotations

from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="NEXUS_", env_file=".env", extra="ignore")

    env: str = "development"  # development | test | staging | production
    database_url: str = "sqlite:///./nexus_dev.db"
    db_pool_size: int = 10
    db_max_overflow: int = 20
    jwt_secret: str = "dev-only-change-me-please-32-bytes-min"
    jwt_ttl_minutes: int = 60 * 12
    cors_origins: list[str] = ["http://localhost:3000"]
    cookie_secure: bool = False

    # AI provider: "anthropic" (live) or "offline" (deterministic demo, no external calls).
    # "auto" picks anthropic when credentials are present.
    ai_provider: str = "auto"
    model_high: str = "claude-opus-5-5"
    model_low: str = "claude-haiku-5-5"
    enable_web_search: bool = True
    web_search_max_uses: int = 5

    # Orchestration guardrails (section 26 / 40)
    default_mission_budget_usd: float = 2.0
    default_max_steps: int = 12
    max_tasks_per_plan: int = 8
    task_max_attempts: int = 3
    job_max_attempts: int = 5
    llm_timeout_s: float = 300.0

    # Worker
    inprocess_worker: bool = True
    worker_poll_s: float = 1.0
    scheduler_poll_s: float = 30.0

    storage_dir: str = "./storage"
    max_upload_mb: int = 15

    @property
    def is_production(self) -> bool:
        return self.env == "production"


@lru_cache
def get_settings() -> Settings:
    s = Settings()
    if s.is_production and s.jwt_secret.startswith("dev-only"):
        raise RuntimeError("NEXUS_JWT_SECRET must be set in production")
    return s
