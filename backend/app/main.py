import threading
from contextlib import asynccontextmanager

from fastapi import APIRouter, FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text

from app.ai.provider import get_provider
from app.api.deps import DB
from app.api.v1 import (
    assistant,
    auth,
    candidates,
    evaluation,
    insights,
    jobs,
    matching,
    nlp,
    resumes,
    users,
    workspace,
)
from app.core import logs
from app.core.body_limit import BodyLimit
from app.core.config import get_settings
from app.core.db import session_scope
from app.core.errors import register_error_handlers
from app.nlp import resources, warm_up
from app.nlp.embeddings import embedder
from app.services import processing, skills

logs.configure()
settings = get_settings()


@asynccontextmanager
async def lifespan(_: FastAPI):
    with session_scope() as db:
        skills.sync_taxonomy(db)
    # Loading the language models takes a while; the API answers other requests meanwhile.
    threading.Thread(target=warm_up, name="warm-up", daemon=True).start()
    processing.start()
    yield
    processing.stop()


app = FastAPI(
    title="ResumeRanker API", version="2.2.0", lifespan=lifespan,
    description="Resume parsing, explainable matching and recruitment workflow. Sign in at `/api/v1/auth/login`, then "
                "send the access token as `Authorization: Bearer <token>`.",
    docs_url="/api/docs" if settings.show_api_docs else None, redoc_url=None,
    openapi_url="/api/openapi.json" if settings.show_api_docs else None,
)
app.add_middleware(BodyLimit)
app.add_middleware(CORSMiddleware, allow_origins=settings.cors_origin_list, allow_credentials=True,
                   allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"], allow_headers=["Authorization", "Content-Type"],
                   expose_headers=["Content-Disposition"])
register_error_handlers(app)


@app.middleware("http")
async def security_headers(request: Request, call_next):
    response = await call_next(request)
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("Referrer-Policy", "same-origin")
    response.headers.setdefault("X-Frame-Options", "DENY")
    if request.url.path.startswith("/api/v1"):
        response.headers.setdefault("Cache-Control", "no-store")
        response.headers.setdefault("Content-Security-Policy", "default-src 'none'; frame-ancestors 'none'")
    if settings.environment == "production" and settings.secure_cookies:
        response.headers.setdefault("Strict-Transport-Security", "max-age=31536000")
    return response


v1 = APIRouter(prefix="/api/v1")
for router in (
    auth.router, users.router, workspace.router, workspace.portal, resumes.router, resumes.parsing, jobs.router,
    candidates.router, matching.ranking, matching.semantic, matching.gap, matching.comparison, evaluation.analysis,
    evaluation.improvement, evaluation.interviews, assistant.router, insights.analytics, insights.reports, nlp.router,
):
    v1.include_router(router)
app.include_router(v1)


@app.get("/api/health", tags=["Health"])
def health(db: DB):
    """Database and model status, for monitoring and container health checks."""
    db.execute(text("select 1"))
    provider = get_provider()
    return {"status": "ok", "version": app.version, "semantic_model": embedder.available, "ocr": resources.ocr_available(),
            "ai_provider": provider.name if provider else "none"}
