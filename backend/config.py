"""Application configuration loaded from environment variables and .env."""

from functools import lru_cache
from pathlib import Path
from typing import List

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


ROOT_DIR = Path(__file__).resolve().parent.parent
ENV_FILE_PATH = ROOT_DIR / ".env"


class Settings(BaseSettings):
    """Runtime settings for the VERITAS backend."""

    model_config = SettingsConfigDict(
        env_file=str(ENV_FILE_PATH),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "VERITAS Fact Verification API"
    app_version: str = "1.0.0"

    # Database: PostgreSQL + pgvector in production/Docker; SQLite for zero-config local dev
    database_url: str = Field(default="sqlite:///./veritas_dev.db")
    embedding_dim: int = Field(default=384)

    # JWT Authentication
    jwt_secret_key: str = Field(default="veritas-dev-secret-change-in-production")
    jwt_algorithm: str = Field(default="HS256")
    access_token_expire_minutes: int = Field(default=1440)

    # LLM providers (auto | gemini | groq | openrouter | openai | ollama | heuristic)
    llm_provider: str = Field(default="auto")
    gemini_api_key: str = Field(default="")
    gemini_model: str = Field(default="gemini-3.1-flash-lite")
    groq_api_key: str = Field(default="")
    groq_model: str = Field(default="llama-3.3-70b-versatile")
    openrouter_api_key: str = Field(default="")
    openrouter_model: str = Field(default="meta-llama/llama-3.3-70b-instruct:free")
    openai_api_key: str = Field(default="")
    openai_model: str = Field(default="gpt-4o-mini")
    ollama_base_url: str = Field(default="http://localhost:11434")
    ollama_model: str = Field(default="llama3.2")

    # Search providers (auto | tavily | serper | web_free)
    search_provider: str = Field(default="auto")
    tavily_api_key: str = Field(default="")
    serper_api_key: str = Field(default="")

    # Orchestrator controls
    max_orchestrator_loops: int = Field(default=2, ge=1, le=5)
    cors_origins: str = Field(default="http://localhost:5173,http://127.0.0.1:5173")

    @property
    def cors_origin_list(self) -> List[str]:
        return [item.strip() for item in self.cors_origins.split(",") if item.strip()]

    @property
    def is_postgres(self) -> bool:
        return self.database_url.startswith("postgresql")

    def active_llm_provider(self) -> str:
        mode = self.llm_provider.lower().strip()
        if mode == "heuristic":
            return "heuristic"
        if mode == "gemini" and self.gemini_api_key:
            return "gemini"
        if mode == "groq" and self.groq_api_key:
            return "groq"
        if mode == "openrouter" and self.openrouter_api_key:
            return "openrouter"
        if mode == "openai" and self.openai_api_key:
            return "openai"
        if mode == "ollama":
            return "ollama"
        if mode == "auto":
            if self.gemini_api_key:
                return "gemini"
            if self.groq_api_key:
                return "groq"
            if self.openrouter_api_key:
                return "openrouter"
            if self.openai_api_key:
                return "openai"
        return "free-multi-agent"

    def active_search_provider(self) -> str:
        mode = self.search_provider.lower().strip()
        if mode == "tavily" and self.tavily_api_key:
            return "tavily"
        if mode == "serper" and self.serper_api_key:
            return "serper"
        if mode == "auto":
            if self.tavily_api_key:
                return "tavily"
            if self.serper_api_key:
                return "serper"
        return "web_free"


@lru_cache
def get_settings() -> Settings:
    return Settings()


def reload_settings() -> Settings:
    """Clear cached settings so runtime .env updates take effect immediately."""
    get_settings.cache_clear()
    return get_settings()
