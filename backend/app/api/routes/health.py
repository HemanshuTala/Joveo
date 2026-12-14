from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.agents.graph import get_checkpointer_backend_name
from app.config import get_settings
from app.database.session import get_db
from app.schemas.responses import HealthResponse
from app.services.cache_service import get_cache_service

router = APIRouter(prefix="/api", tags=["Health"])


@router.get("/health", response_model=HealthResponse)
def health_check(db: Session = Depends(get_db)) -> HealthResponse:
    """Return service, database, LLM, and Adzuna credential readiness."""
    settings = get_settings()
    db_ok = False
    try:
        db.execute(text("SELECT 1"))
        db_ok = True
    except Exception:
        db_ok = False

    cache = get_cache_service()
    provider = settings.llm_provider.lower()
    if provider == "groq":
        active_model = settings.groq_model
    elif provider == "openai":
        active_model = settings.openai_model
    else:
        active_model = settings.llm_model

    return HealthResponse(
        status="ok" if db_ok else "degraded",
        app_name=settings.app_name,
        environment=settings.app_env,
        database_connected=db_ok,
        llm_configured=settings.has_llm_credentials,
        llm_provider=settings.llm_provider,
        llm_model=active_model,
        adzuna_configured=settings.has_adzuna_credentials,
        jooble_configured=settings.has_jooble_credentials,
        jobs_configured=settings.jobs_configured,
        jobs_provider=settings.active_jobs_provider_name,
        cache_backend=cache.backend_name,
        checkpointer_backend=get_checkpointer_backend_name(),
    )
