from __future__ import annotations

from functools import lru_cache
from typing import List, Optional

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application configuration loaded from environment variables and .env."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "Talent Market Scout"
    app_env: str = "development"
    log_level: str = "INFO"
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"

    # Database
    database_url: str = "sqlite:///./talent_scout.db"

    # LangGraph Checkpointer: "sqlite" (durable local), "memory", or "postgres"
    checkpointer_type: str = "sqlite"
    checkpointer_sqlite_path: str = "./talent_scout_checkpoints.db"
    checkpointer_postgres_uri: Optional[str] = None

    # LLM Provider ("gemini", "groq", or "openai")
    llm_provider: str = "gemini"
    llm_model: str = "gemini-3.5-flash-lite"
    llm_temperature: float = 0.1
    gemini_api_key: Optional[str] = Field(default=None, validation_alias="GEMINI_API_KEY")
    google_api_key: Optional[str] = Field(default=None, validation_alias="GOOGLE_API_KEY")
    groq_api_key: Optional[str] = Field(default=None, validation_alias="GROQ_API_KEY")
    groq_model: str = "openai/gpt-oss-120b"
    openai_api_key: Optional[str] = Field(default=None, validation_alias="OPENAI_API_KEY")
    openai_model: str = "gpt-4o-mini"

    # Jobs API Provider ("auto", "jooble", "free", or "adzuna")
    # "auto" uses Adzuna if set, else Jooble if JOOBLE_API_KEY is set, else free public APIs (Jobicy + Remotive + Arbeitnow)
    job_provider: str = "auto"

    # Jooble REST API (free registration at https://jooble.org/api/about)
    jooble_api_key: Optional[str] = Field(default=None, validation_alias="JOOBLE_API_KEY")

    # Adzuna API (optional)
    adzuna_app_id: Optional[str] = Field(default=None, validation_alias="ADZUNA_APP_ID")
    adzuna_app_key: Optional[str] = Field(default=None, validation_alias="ADZUNA_APP_KEY")
    adzuna_default_country: str = "in"
    adzuna_timeout_seconds: float = 15.0

    # Agent & Analysis Configuration
    target_min_postings: int = 15
    max_search_retries: int = 2
    batch_analysis_threshold: int = 200
    batch_size: int = 50
    require_plan_approval: bool = False

    # Optional Redis
    redis_url: Optional[str] = None
    cache_ttl_seconds: int = 900

    @property
    def cors_origin_list(self) -> List[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def effective_gemini_key(self) -> Optional[str]:
        return self.gemini_api_key or self.google_api_key

    @property
    def has_llm_credentials(self) -> bool:
        provider = self.llm_provider.lower()
        if provider == "groq":
            return bool(self.groq_api_key)
        if provider == "openai":
            return bool(self.openai_api_key)
        return bool(self.effective_gemini_key)

    @property
    def has_adzuna_credentials(self) -> bool:
        return bool(self.adzuna_app_id and self.adzuna_app_key)

    @property
    def has_jooble_credentials(self) -> bool:
        return bool(self.jooble_api_key)

    @property
    def active_jobs_provider_name(self) -> str:
        mode = self.job_provider.lower()
        if mode == "adzuna" or (mode == "auto" and self.has_adzuna_credentials):
            return "Adzuna Jobs API"
        if mode == "jooble":
            return "Jooble Jobs API"
        if mode == "auto" and self.has_jooble_credentials:
            return "Jooble + Free Public APIs (Jobicy + Remotive + Arbeitnow)"
        return "Free Public APIs (Jobicy + Remotive + Arbeitnow)"

    @property
    def jobs_configured(self) -> bool:
        mode = self.job_provider.lower()
        if mode == "adzuna":
            return self.has_adzuna_credentials
        if mode == "jooble":
            return self.has_jooble_credentials
        return True


@lru_cache
def get_settings() -> Settings:
    return Settings()
