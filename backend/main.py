"""FastAPI application entrypoint for VERITAS."""

from contextlib import asynccontextmanager
import os
from pathlib import Path
import sys

# Ensure backend directory is on sys.path when invoked from project root or VS Code
BACKEND_DIR = Path(__file__).resolve().parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from api.ask import router as ask_router
from api.auth import router as auth_router
from api.claims import router as claims_router
from api.health import router as health_router
from config import get_settings
from database.session import init_db
from services.ml_nlp_engine import warmup_ml_models_async


@asynccontextmanager
async def lifespan(_: FastAPI):
    init_db()
    if not os.getenv("PYTEST_CURRENT_TEST"):
        warmup_ml_models_async()
    yield


settings = get_settings()

app = FastAPI(
    title=settings.app_name,
    version=settings.app_version,
    description=(
        "VERITAS – Multi-Agent AI-Powered Fact Verification System using LangGraph, "
        "FastAPI, PostgreSQL + pgvector, and specialized verification agents."
    ),
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(health_router)
app.include_router(auth_router)
app.include_router(ask_router)
app.include_router(claims_router)


@app.get("/")
def root():
    return {
        "name": "VERITAS",
        "message": "Multi-Agent AI Fact Verification API is running. Visit /docs for OpenAPI UI.",
    }
