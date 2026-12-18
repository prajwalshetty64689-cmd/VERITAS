"""Health, capability diagnostics, and runtime AI provider configuration endpoints."""

from typing import Dict, Optional

from fastapi import APIRouter, Depends
from pydantic import BaseModel

from auth.deps import get_current_user
from config import ENV_FILE_PATH, get_settings, reload_settings
from database.models import User
from orchestrator.graph import LANGGRAPH_AVAILABLE
from services.ml_nlp_engine import get_ml_nlp_status

router = APIRouter(prefix="/api", tags=["System"])


class ProviderConfigRequest(BaseModel):
    llm_provider: str = "auto"  # auto | gemini | groq | openrouter | openai | ollama | heuristic
    gemini_api_key: Optional[str] = None
    groq_api_key: Optional[str] = None
    openrouter_api_key: Optional[str] = None
    openai_api_key: Optional[str] = None
    ollama_base_url: Optional[str] = None
    ollama_model: Optional[str] = None


def _write_env_updates(updates: Dict[str, str]) -> None:
    existing: Dict[str, str] = {}
    if ENV_FILE_PATH.exists():
        for line in ENV_FILE_PATH.read_text(encoding="utf-8").splitlines():
            stripped = line.strip()
            if not stripped or stripped.startswith("#") or "=" not in stripped:
                continue
            k, v = stripped.split("=", 1)
            existing[k.strip()] = v.strip()

    for k, v in updates.items():
        if v is not None:
            existing[k] = v

    lines = [f"{k}={v}" for k, v in existing.items()]
    ENV_FILE_PATH.write_text("\n".join(lines) + "\n", encoding="utf-8")


@router.get("/health")
def health_check():
    settings = get_settings()
    return {
        "status": "ok",
        "service": settings.app_name,
        "version": settings.app_version,
        "database_backend": "postgresql+pgvector" if settings.is_postgres else "sqlite-dev",
        "langgraph_enabled": LANGGRAPH_AVAILABLE,
        "llm_provider": settings.active_llm_provider(),
        "search_provider": settings.active_search_provider(),
        "configured_providers": {
            "gemini": bool(settings.gemini_api_key),
            "groq": bool(settings.groq_api_key),
            "openrouter": bool(settings.openrouter_api_key),
            "openai": bool(settings.openai_api_key),
            "ollama_url": settings.ollama_base_url,
        },
        "ml_nlp_stack": get_ml_nlp_status(),
    }


@router.post("/health/configure")
def configure_ai_providers(
    payload: ProviderConfigRequest,
    _: User = Depends(get_current_user),
):
    updates: Dict[str, str] = {"LLM_PROVIDER": payload.llm_provider}
    if payload.gemini_api_key is not None and payload.gemini_api_key.strip():
        updates["GEMINI_API_KEY"] = payload.gemini_api_key.strip()
    if payload.groq_api_key is not None and payload.groq_api_key.strip():
        updates["GROQ_API_KEY"] = payload.groq_api_key.strip()
    if payload.openrouter_api_key is not None and payload.openrouter_api_key.strip():
        updates["OPENROUTER_API_KEY"] = payload.openrouter_api_key.strip()
    if payload.openai_api_key is not None and payload.openai_api_key.strip():
        updates["OPENAI_API_KEY"] = payload.openai_api_key.strip()
    if payload.ollama_base_url is not None and payload.ollama_base_url.strip():
        updates["OLLAMA_BASE_URL"] = payload.ollama_base_url.strip()
    if payload.ollama_model is not None and payload.ollama_model.strip():
        updates["OLLAMA_MODEL"] = payload.ollama_model.strip()

    _write_env_updates(updates)
    new_settings = reload_settings()
    return {
        "status": "updated",
        "llm_provider": new_settings.active_llm_provider(),
        "configured_providers": {
            "gemini": bool(new_settings.gemini_api_key),
            "groq": bool(new_settings.groq_api_key),
            "openrouter": bool(new_settings.openrouter_api_key),
            "openai": bool(new_settings.openai_api_key),
            "ollama_url": new_settings.ollama_base_url,
        },
    }
