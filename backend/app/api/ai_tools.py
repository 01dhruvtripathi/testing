"""AI status, standalone tools and streaming explanation endpoints."""
from __future__ import annotations

import logging

from fastapi import APIRouter, HTTPException
from fastapi.responses import StreamingResponse

from app.ai import prompts
from app.ai.client import AIError, get_ai_client
from app.api.common import require_project, require_version
from app.models.schemas import ResumeContent, ToolRequest
from app.store import db

router = APIRouter(prefix="/ai", tags=["ai"])
logger = logging.getLogger("app.api.ai")


@router.get("/status")
async def ai_status():
    return await get_ai_client().health()


@router.get("/models")
async def ai_models():
    return {"model": get_ai_client().settings.agentrouter_model,
            "base_url": get_ai_client().settings.agentrouter_base_url}


@router.post("/tools")
async def run_tool(payload: ToolRequest):
    profile, jd = _context(payload)
    messages = prompts.tool_messages(payload.tool, profile, jd, payload.extra or "")
    try:
        raw = await get_ai_client().complete_json(
            messages, system=prompts.BASE_SYSTEM, max_tokens=3000, temperature=0.4,
            purpose=f"tool-{payload.tool}")
    except AIError as exc:
        raise HTTPException(502, str(exc)) from exc
    return {"tool": payload.tool, "result": raw}


@router.post("/explain/stream")
async def explain_change(payload: dict):
    version = require_version(payload.get("version_id", ""))
    changes = version.get("changes") or []
    change_id = payload.get("change_id")
    change = next((c for c in changes if c.get("id") == change_id), None)
    if not change:
        raise HTTPException(404, "Change not found.")
    jd = (version.get("jd") or {}).get("jd") or {}
    prompt = (
        "Explain this resume modification to the candidate in 3-5 sentences: what changed, why it "
        "helps for this job, which source fact supports it, and what they could add if they have more "
        "evidence. Be direct. No markdown headers.\n\n"
        f"BEFORE: {change.get('before')}\nAFTER: {change.get('after')}\n"
        f"RATIONALE (engine): {change.get('rationale')}\nEVIDENCE: {change.get('evidence')}\n"
        f"JOB: {jd.get('title')} — {', '.join((jd.get('technical_skills') or [])[:8])}"
    )

    async def gen():
        try:
            async for chunk in get_ai_client().stream(
                    [{"role": "user", "content": prompt}], system=prompts.BASE_SYSTEM,
                    max_tokens=700, purpose="explain"):
                yield chunk
        except AIError as exc:
            yield f"\n\n[explanation unavailable: {exc}]"

    return StreamingResponse(gen(), media_type="text/plain; charset=utf-8",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


@router.post("/chat/stream")
async def chat_stream(payload: dict):
    """Streaming career assistant constrained to the verified profile."""
    message = (payload.get("message") or "").strip()
    if not message:
        raise HTTPException(422, "message is required")
    context = ""
    if payload.get("version_id"):
        v = db.get_version(payload["version_id"])
        if v:
            context = (f"CANDIDATE RESUME:\n{ResumeContent.model_validate(v.get('content') or {}).model_dump_json()}\n"
                       f"TARGET JOB:\n{(v.get('jd') or {}).get('jd', {}).get('title', '')}")
    system = prompts.BASE_SYSTEM + (
        "\nYou are a career coach answering questions about the candidate's resume. Never invent "
        "experience; if something is missing, say so and suggest how to verify it.")

    async def gen():
        try:
            async for chunk in get_ai_client().stream(
                    [{"role": "user", "content": f"{context}\n\nQUESTION: {message}"}],
                    system=system, max_tokens=1200, purpose="chat"):
                yield chunk
        except AIError as exc:
            yield f"\n\n[assistant unavailable: {exc}]"

    return StreamingResponse(gen(), media_type="text/plain; charset=utf-8",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


def _context(payload: ToolRequest) -> tuple[dict, dict]:
    profile: dict = {}
    jd: dict = {}
    if payload.version_id:
        v = db.get_version(payload.version_id)
        if not v:
            raise HTTPException(404, "Version not found.")
        profile = v.get("content") or {}
        jd = (v.get("jd") or {}).get("jd") or {}
    elif payload.project_id:
        project = require_project(payload.project_id)
        versions = db.list_versions(project["project_id"]) if "project_id" in project else []
        resume_doc = db.get_document(project["resume_document_id"]) if project.get("resume_document_id") else None
        jd_doc = db.get_document(project["jd_document_id"]) if project.get("jd_document_id") else None
        if resume_doc:
            profile = {"raw_text": resume_doc["text"][:12000]}
        if jd_doc:
            jd = {"raw_text": jd_doc["text"][:6000]}
        if versions:
            latest = db.get_version(versions[0]["id"])
            if latest:
                profile = latest.get("content") or profile
                jd = (latest.get("jd") or {}).get("jd") or jd
    if payload.resume_text:
        profile = {"raw_text": payload.resume_text}
    if payload.jd_text:
        jd = {"raw_text": payload.jd_text}
    if not profile:
        raise HTTPException(422, "Provide version_id, project_id or resume_text.")
    if not jd:
        raise HTTPException(422, "Provide a job description (jd_text or a project/version with one).")
    return profile, jd
