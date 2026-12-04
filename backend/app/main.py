"""FastAPI application entry point."""
from __future__ import annotations

import logging
import time
import uuid
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api import ai_tools, documents, projects, versions
from app.config import get_settings
from app.services.documents import purge_old_uploads
from app.ai.client import get_ai_client
from app.store import db

settings = get_settings()

logging.basicConfig(
    level=getattr(logging, settings.log_level.upper(), logging.INFO),
    format='{"ts":"%(asctime)s","level":"%(levelname)s","logger":"%(name)s","msg":"%(message)s"}',
)
logger = logging.getLogger("app")


@asynccontextmanager
async def lifespan(app: FastAPI):
    db.init_db()
    removed = purge_old_uploads()
    stale = db.fail_stale_jobs()
    logger.info("startup complete (purged %d stale uploads, %d interrupted jobs)", removed, stale)
    yield
    try:
        await get_ai_client().aclose()
    except Exception:  # noqa: BLE001
        pass
    logger.info("shutdown")


app = FastAPI(
    title="Resume Studio API",
    description="AI resume builder and JD optimiser powered by DeepSeek via AgentRouter.",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_list(),
    allow_credentials=False,
    allow_methods=["GET", "POST", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["*"],
    expose_headers=["Content-Disposition"],
)


@app.middleware("http")
async def request_context(request: Request, call_next):
    rid = uuid.uuid4().hex[:8]
    started = time.perf_counter()
    response = await call_next(request)
    response.headers["X-Request-ID"] = rid
    logger.info("%s %s -> %s (%dms) rid=%s", request.method, request.url.path,
                response.status_code, (time.perf_counter() - started) * 1000, rid)
    return response


@app.exception_handler(Exception)
async def unhandled(request: Request, exc: Exception):
    logger.exception("unhandled error on %s %s", request.method, request.url.path)
    return JSONResponse(status_code=500, content={"error": "Internal server error",
                                                  "detail": exc.__class__.__name__})


@app.get("/api/health")
def health():
    return {"ok": True, "service": "resume-studio", "version": app.version,
            "model": settings.agentrouter_model,
            "ai_configured": bool(settings.agentrouter_api_key)}


@app.get("/api/config")
def config():
    return {
        "model": settings.agentrouter_model,
        "max_upload_mb": settings.upload_max_mb,
        "max_supporting_docs": settings.max_supporting_docs,
        "allowed_types": [".pdf", ".docx", ".doc", ".tex", ".txt", ".md"],
        "templates": [
            {"id": "modern", "name": "Modern ATS", "description": "Single column, rule headings, accent colour."},
            {"id": "classic", "name": "Classic Professional", "description": "Serif-friendly, conservative."},
            {"id": "compact", "name": "Compact One-Page", "description": "Tighter spacing for dense experience."},
            {"id": "technical", "name": "Technical / SWE", "description": "Skills-forward, project-heavy."},
            {"id": "research", "name": "Research / Academic", "description": "Publications and education first."},
        ],
        "latex_available": __import__("app.services.latex", fromlist=["find_compiler"]).find_compiler() is not None,
    }


for router in (documents.router, projects.router, versions.router, ai_tools.router):
    app.include_router(router, prefix=settings.api_prefix)
