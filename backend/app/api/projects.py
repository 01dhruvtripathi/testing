"""Projects and analysis/optimisation job endpoints."""
from __future__ import annotations

import asyncio
import json
import logging

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import StreamingResponse

from app.api.common import require_project, supporting_text
from app.config import get_settings
from app.models.schemas import AnalyzeRequest, ProjectCreate
from app.services import jobs as job_service
from app.services import documents as doc_service
from app.store import db

router = APIRouter(tags=["projects"])
logger = logging.getLogger("app.api.projects")


# ---------------------------------------------------------------------------
# Projects
# ---------------------------------------------------------------------------
@router.post("/projects")
def create_project(payload: ProjectCreate):
    if not payload.name.strip():
        raise HTTPException(422, "Project name is required.")
    project = db.create_project(
        name=payload.name.strip(),
        resume_document_id=payload.resume_document_id,
        jd_document_id=payload.jd_document_id,
        supporting_ids=payload.supporting_document_ids,
    )
    return project


@router.get("/projects")
def list_projects(limit: int = 50):
    return {"items": db.list_projects(limit=min(limit, 200))}


@router.get("/projects/{project_id}")
def get_project(project_id: str):
    project = require_project(project_id)
    resume_doc = db.get_document(project["resume_document_id"]) if project["resume_document_id"] else None
    jd_doc = db.get_document(project["jd_document_id"]) if project["jd_document_id"] else None
    versions = db.list_versions(project_id)
    return {
        **project,
        "resume_document": _doc_summary(resume_doc),
        "jd_document": _doc_summary(jd_doc),
        "versions": versions,
    }


@router.patch("/projects/{project_id}")
def update_project(project_id: str, payload: dict):
    require_project(project_id)
    fields = {k: v for k, v in payload.items() if k in {"name", "resume_document_id", "jd_document_id",
                                                        "supporting_ids"}}
    if fields:
        db.touch_project(project_id, **fields)
    return db.get_project(project_id)


@router.delete("/projects/{project_id}")
def delete_project(project_id: str):
    project = require_project(project_id)
    doc_ids = {project.get("resume_document_id"), project.get("jd_document_id"),
               *(project.get("supporting_ids") or [])}
    db.delete_project(project_id)
    removed = 0
    for doc_id in [d for d in doc_ids if d]:
        if db.document_referenced(doc_id):
            continue  # still used by another project
        doc = db.get_document(doc_id)
        if not doc:
            continue
        db.delete_document(doc_id)
        stored = (doc.get("meta") or {}).get("stored_path")
        if stored:
            doc_service.delete_stored(stored)
        removed += 1
    return {"deleted": True, "id": project_id, "documents_removed": removed}


def _doc_summary(doc: dict | None) -> dict | None:
    if not doc:
        return None
    return {"id": doc["id"], "filename": doc.get("filename"), "kind": doc.get("kind"),
            "chars": len(doc.get("text") or ""), "preview": (doc.get("text") or "")[:280]}


# ---------------------------------------------------------------------------
# Analysis / optimisation
# ---------------------------------------------------------------------------
@router.post("/analysis/run")
async def run_analysis(payload: AnalyzeRequest):
    resume_text = _resolve(payload.resume_document_id, payload.resume_text, "resume")
    jd_text = _resolve(payload.jd_document_id, payload.jd_text, "job description")
    if len(resume_text) < 60:
        raise HTTPException(422, "The resume text is too short to analyse.")
    if len(jd_text) < 60:
        raise HTTPException(422, "The job description is too short to analyse.")
    if len(payload.supporting_document_ids) > get_settings().max_supporting_docs:
        raise HTTPException(422, "Too many supporting documents.")
    job = job_service.start_analysis_job({
        "resume_text": resume_text, "jd_text": jd_text,
        "supporting_text": supporting_text(payload.supporting_document_ids),
        "target_role": payload.target_role, "project_id": payload.project_id,
    })
    return {"job_id": job["id"], "status": job["status"]}


@router.post("/projects/{project_id}/optimise")
async def optimise(project_id: str, payload: dict):
    project = require_project(project_id)
    resume_text = payload.get("resume_text") or _doc_text(project["resume_document_id"])
    jd_text = payload.get("jd_text") or _doc_text(project["jd_document_id"])
    if not resume_text or not jd_text:
        raise HTTPException(422, "This project needs a resume and a job description.")
    job = job_service.start_optimize_job({
        "resume_text": resume_text, "jd_text": jd_text,
        "supporting_text": supporting_text(project["supporting_ids"]),
        "project_id": project_id,
        "label": payload.get("label") or "",
        "role_family": payload.get("role_family"),
        "layout": payload.get("layout") or {},
        "analysis": payload.get("analysis"),
        "source": payload.get("source"),
    })
    return {"job_id": job["id"], "status": job["status"]}


@router.get("/jobs/{job_id}")
def get_job(job_id: str):
    job = db.get_job(job_id)
    if not job:
        raise HTTPException(404, "Job not found or expired.")
    return job


@router.get("/jobs/{job_id}/events")
async def job_events(job_id: str, request: Request):
    if not db.get_job(job_id):
        raise HTTPException(404, "Job not found or expired.")

    async def event_stream():
        last = None
        idle = 0
        while True:
            if await request.is_disconnected():
                break
            job = db.get_job(job_id)
            if not job:
                yield "event: error\ndata: {\"error\":\"job not found\"}\n\n"
                break
            snapshot = json.dumps({k: job[k] for k in ("status", "stage", "progress", "stages",
                                                       "error", "result")}, default=str)
            if snapshot != last:
                yield f"event: progress\ndata: {snapshot}\n\n"
                last = snapshot
            if job["status"] in {"done", "failed"}:
                yield f"event: complete\ndata: {snapshot}\n\n"
                break
            idle += 1
            if idle > 1200:  # ~10 minutes
                yield "event: error\ndata: {\"error\":\"timeout\"}\n\n"
                break
            await asyncio.sleep(0.5)

    return StreamingResponse(event_stream(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


def _resolve(doc_id: str | None, text: str | None, label: str) -> str:
    if text and text.strip():
        return text.strip()
    if not doc_id:
        raise HTTPException(422, f"Missing {label}.")
    doc = db.get_document(doc_id)
    if not doc:
        raise HTTPException(404, f"{label} not found.")
    return doc["text"]


def _doc_text(doc_id: str | None) -> str:
    if not doc_id:
        return ""
    doc = db.get_document(doc_id)
    return doc["text"] if doc else ""


@router.delete("/privacy/purge")
def purge_uploads(hours: int | None = None):
    removed = doc_service.purge_old_uploads(hours)
    return {"removed_files": removed}
