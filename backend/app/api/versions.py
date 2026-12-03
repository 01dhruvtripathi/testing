"""Resume version editing, change review, regeneration and export."""
from __future__ import annotations

import json
import logging
import re
import time

from fastapi import APIRouter, HTTPException, Response
from fastapi.responses import StreamingResponse

from app.ai import prompts
from app.ai.client import AIError, get_ai_client
from app.ai.pipeline import normalise_content, revert_change, reapply_change
from app.api.common import require_version
from app.models.schemas import ResumeChange, ResumeContent
from app.services import ats as ats_service
from app.services import exporters, latex as latex_service
from app.store import db

router = APIRouter(tags=["versions"])
logger = logging.getLogger("app.api.versions")

SECTION_TITLES = {
    "summary": "Professional Summary", "headline": "Headline", "skills": "Skills",
    "experience": "Experience", "projects": "Projects", "education": "Education",
    "certifications": "Certifications", "publications": "Publications", "awards": "Awards",
}


def _version_or_404(vid: str) -> dict:
    return require_version(vid)


def _snapshot(v: dict, kind: str, note: str = "") -> dict:
    return {"at": time.time(), "kind": kind, "note": note, "label": v.get("label"),
            "content": v.get("content"), "layout": v.get("layout"), "latex": v.get("latex")}


def _rescore(v: dict) -> dict:
    content = ResumeContent.model_validate(v.get("content") or {})
    bundle = v.get("jd") or {}
    report = ats_service.score_resume(content, bundle.get("jd") or {}, bundle.get("match"))
    scores = dict(v.get("scores") or {})
    scores["ats"] = report.score
    return {"ats_report": report.model_dump(), "scores": scores}


# ---------------------------------------------------------------------------
# Read / update
# ---------------------------------------------------------------------------
@router.get("/versions/{version_id}")
def get_version(version_id: str):
    return _version_or_404(version_id)


@router.patch("/versions/{version_id}")
def patch_version(version_id: str, payload: dict):
    v = _version_or_404(version_id)
    content = payload.get("content")
    layout = payload.get("layout")
    latex = payload.get("latex")
    label = payload.get("label")
    if content is not None:
        try:
            model = ResumeContent.model_validate(content)
        except Exception as exc:  # noqa: BLE001
            raise HTTPException(422, f"Invalid resume content: {exc}") from exc
        content = model.model_dump()
    hist = _snapshot(v, "manual-edit", "Manual edit")
    updated = db.update_version(version_id, content=content, layout=layout,
                                latex=latex, label=label, history_append=hist)
    if content is not None:
        rescored = _rescore(updated)  # type: ignore[arg-type]
        updated = db.update_version(version_id, scores=rescored["scores"])  # type: ignore[arg-type]
    return updated


@router.post("/versions/{version_id}/duplicate")
def duplicate_version(version_id: str, payload: dict | None = None):
    v = _version_or_404(version_id)
    payload = payload or {}
    copy = db.create_version(
        project_id=v["project_id"], label=payload.get("label") or f"{v['label']} (copy)",
        template=v["template"], layout=v.get("layout") or {}, content=v.get("content") or {},
        source=v.get("source") or {}, jd=v.get("jd") or {}, scores=v.get("scores") or {},
        changes=v.get("changes") or [], latex=v.get("latex") or "",
        role_family=v.get("role_family"),
    )
    return copy


@router.delete("/versions/{version_id}")
def delete_version(version_id: str):
    _version_or_404(version_id)
    db.delete_version(version_id)
    return {"deleted": True}


@router.post("/versions/{version_id}/restore/{index}")
def restore_version(version_id: str, index: int):
    v = _version_or_404(version_id)
    history = v.get("history") or []
    if index < 0 or index >= len(history):
        raise HTTPException(404, "History entry not found.")
    entry = history[index]
    current = _snapshot(v, "restore", f"Restored entry {index}")
    updated = db.update_version(version_id, content=entry.get("content"),
                                layout=entry.get("layout"), latex=entry.get("latex"),
                                label=entry.get("label"), history_append=current)
    return updated


# ---------------------------------------------------------------------------
# Diff
# ---------------------------------------------------------------------------
@router.get("/versions/{version_id}/diff")
def version_diff(version_id: str, section: str | None = None):
    v = _version_or_404(version_id)
    source = ResumeContent.model_validate(v.get("source") or {})
    current = ResumeContent.model_validate(v.get("content") or {})
    changes = v.get("changes") or []
    out = []
    for key in SECTION_TITLES:
        if section and key != section:
            continue
        before = _section_text(source, key)
        after = _section_text(current, key)
        if before == after and not any(c.get("section") == key for c in changes):
            continue
        out.append({
            "section": key, "title": SECTION_TITLES[key],
            "before": before, "after": after,
            "changed": before != after,
            "changes": [c for c in changes if c.get("section") == key],
        })
    return {"sections": out}


def _section_text(c: ResumeContent, key: str) -> str:
    if key == "summary":
        return c.summary
    if key == "headline":
        return c.headline
    if key == "skills":
        return "\n".join(f"{g.group}: {', '.join(g.items)}" for g in c.skills)
    if key == "experience":
        return "\n\n".join(
            f"{e.role} — {e.company} ({e.start}–{e.end})\n" + "\n".join(f"• {b}" for b in e.bullets)
            for e in c.experience)
    if key == "projects":
        return "\n\n".join(
            f"{p.name}\n" + "\n".join(f"• {b}" for b in p.bullets) for p in c.projects)
    if key == "education":
        return "\n".join(f"{e.institution} — {e.degree} {e.field} ({e.start}–{e.end})" for e in c.education)
    if key == "certifications":
        return "\n".join(f"{x.name} — {x.issuer} {x.year}" for x in c.certifications)
    if key == "publications":
        return "\n".join(f"{x.title} — {x.venue} {x.year}" for x in c.publications)
    if key == "awards":
        return "\n".join(f"{x.title} — {x.issuer} {x.year}" for x in c.awards)
    return ""


# ---------------------------------------------------------------------------
# Accept / reject suggestions
# ---------------------------------------------------------------------------
@router.post("/versions/{version_id}/changes/{change_id}")
def change_action(version_id: str, change_id: str, payload: dict):
    action = (payload or {}).get("action")
    if action not in {"accept", "reject"}:
        raise HTTPException(422, "action must be 'accept' or 'reject'")
    v = _version_or_404(version_id)
    changes = v.get("changes") or []
    change = next((c for c in changes if c.get("id") == change_id), None)
    if not change:
        raise HTTPException(404, "Change not found.")
    content = v.get("content") or {}
    if action == "reject" and change.get("status") != "rejected":
        content, ok = revert_change(content, change)
        if not ok:
            logger.info("revert could not locate text for %s; marking rejected only", change_id)
    elif action == "accept" and change.get("status") == "rejected":
        content, ok = reapply_change(content, change)
        if not ok:
            raise HTTPException(409, "This change cannot be re-applied automatically; "
                                     "restore a history entry instead.")
    change["status"] = "accepted" if action == "accept" else "rejected"
    change["decided_at"] = time.time()
    hist = _snapshot(v, f"change-{action}", f"{change.get('field') or change_id}: {action}")
    updated = db.update_version(version_id, content=content, changes=changes, history_append=hist)
    rescored = _rescore(updated)  # type: ignore[arg-type]
    updated = db.update_version(version_id, scores=rescored["scores"],
                                jd={**(updated.get("jd") or {}), "ats": rescored["ats_report"]})  # type: ignore[arg-type]
    return updated


# ---------------------------------------------------------------------------
# Section regeneration
# ---------------------------------------------------------------------------
@router.post("/versions/{version_id}/regenerate")
async def regenerate_section(version_id: str, payload: dict):
    section = (payload or {}).get("section")
    instruction = (payload or {}).get("instruction") or ""
    if section not in SECTION_TITLES:
        raise HTTPException(422, f"section must be one of {', '.join(SECTION_TITLES)}")
    v = _version_or_404(version_id)
    content = ResumeContent.model_validate(v.get("content") or {})
    bundle = v.get("jd") or {}
    jd = bundle.get("jd") or {}

    current_piece = _section_payload(content, section)
    if current_piece in (None, "", [], {}):
        raise HTTPException(409, f"This resume has no {section} content to regenerate.")
    user = (
        f"Rewrite the '{section}' section of this resume for the target job.\n"
        f"Candidate instruction: {instruction or 'Strengthen it against the job description.'}\n"
        f"Return JSON {{\"{section}\": <new value with exactly the same structure as the current value>}}.\n"
        f"Preserve every fact; do not invent anything.\n\n"
        f"CURRENT {section.upper()}:\n{json.dumps(current_piece, ensure_ascii=False)}\n\n"
        f"JOB DESCRIPTION ANALYSIS:\n{json.dumps(jd, ensure_ascii=False)}\n\n"
        f"CANDIDATE PROFILE (source of truth):\n{json.dumps(v.get('source') or {}, ensure_ascii=False)}"
    )
    try:
        raw = await get_ai_client().complete_json(
            [{"role": "user", "content": user}], system=prompts.WRITER_SYSTEM,
            max_tokens=4000, temperature=0.3, purpose=f"regenerate-{section}")
    except AIError as exc:
        raise HTTPException(502, str(exc)) from exc

    new_value = raw.get(section)
    if new_value in (None, "", [], {}):
        raise HTTPException(502, "The model returned no usable content for this section.")
    updated_content = _apply_section(content, section, new_value)
    change = ResumeChange(
        id=f"chg_regen_{int(time.time() * 1000)}", section=section,
        field=f"Regenerated {SECTION_TITLES[section]}",
        before=_section_text(content, section), after=_section_text(updated_content, section),
        rationale=instruction or "Regenerated on request with the same verified facts.",
        kind="rewrite", severity="medium", status="accepted",
    )
    changes = list(v.get("changes") or []) + [change.model_dump()]
    hist = _snapshot(v, "regenerate", instruction[:120])
    updated = db.update_version(version_id, content=updated_content.model_dump(),
                                changes=changes, history_append=hist)
    rescored = _rescore(updated)  # type: ignore[arg-type]
    updated = db.update_version(version_id, scores=rescored["scores"],
                                jd={**(updated.get("jd") or {}), "ats": rescored["ats_report"]})  # type: ignore[arg-type]
    return updated


def _section_payload(c: ResumeContent, section: str):
    return getattr(c, section, None)


def _apply_section(c: ResumeContent, section: str, value) -> ResumeContent:
    data = c.model_dump()
    data[section] = value
    return normalise_content(data, fallback=c)


# ---------------------------------------------------------------------------
# Layout
# ---------------------------------------------------------------------------
@router.patch("/versions/{version_id}/layout")
def update_layout(version_id: str, payload: dict):
    v = _version_or_404(version_id)
    layout = {**(v.get("layout") or {}), **{k: val for k, val in (payload or {}).items()
                                             if k in {"template", "font_family", "font_size", "margin_mm",
                                                      "line_spacing", "accent", "page_size", "page_target",
                                                      "heading_style", "bullets_style", "show_photo"}}}
    hist = _snapshot(v, "layout", "Layout change")
    updated = db.update_version(version_id, layout=layout, history_append=hist)
    rescored = _rescore(updated)  # type: ignore[arg-type]
    return db.update_version(version_id, scores=rescored["scores"])  # type: ignore[arg-type]


# ---------------------------------------------------------------------------
# Export
# ---------------------------------------------------------------------------
@router.get("/versions/{version_id}/export")
def export_version(version_id: str, format: str = "pdf"):
    fmt = format.lower()
    if fmt not in {"pdf", "docx", "tex", "txt", "json"}:
        raise HTTPException(422, "format must be pdf, docx, tex, txt or json")
    v = _version_or_404(version_id)
    content = ResumeContent.model_validate(v.get("content") or {})
    layout = v.get("layout") or {}
    slug = _slug((content.personal.name or "resume") + "-" + (v.get("label") or "resume"))
    target_pages = max(1, min(int(layout.get("page_target", 1) or 1), 3))
    pdf_data, pages, used_layout, shrank = exporters.to_pdf_fitted(content, layout, target_pages)
    if fmt == "pdf":
        data, media, ext = pdf_data, "application/pdf", "pdf"
    elif fmt == "docx":
        data = exporters.to_docx(content, used_layout)
        media, ext = "application/vnd.openxmlformats-officedocument.wordprocessingml.document", "docx"
    elif fmt == "tex":
        data = (v.get("latex") or latex_service.render_latex(content, used_layout)).encode("utf-8")
        media, ext = "application/x-tex", "tex"
    elif fmt == "txt":
        data, media, ext = exporters.to_txt(content), "text/plain; charset=utf-8", "txt"
    elif fmt == "json":
        data = json.dumps({"content": v.get("content"), "layout": layout, "jd": v.get("jd"),
                           "changes": v.get("changes"), "scores": v.get("scores")},
                          indent=2, ensure_ascii=False).encode("utf-8")
        media, ext = "application/json", "json"
    else:
        raise HTTPException(422, "format must be pdf, docx, tex, txt or json")
    headers = {
        "Content-Disposition": f'attachment; filename="{slug}.{ext}"',
        "X-Page-Count": str(pages),
        "X-Page-Target": str(target_pages),
        "X-Fit": "shrunk" if shrank else "fits",
        "Access-Control-Expose-Headers": "Content-Disposition, X-Page-Count, X-Page-Target, X-Fit",
    }
    return Response(content=data, media_type=media, headers=headers)


@router.post("/versions/{version_id}/latex")
def build_latex(version_id: str, payload: dict | None = None):
    v = _version_or_404(version_id)
    content = ResumeContent.model_validate(v.get("content") or {})
    preserve = bool((payload or {}).get("preserve_source", True))
    original = None
    if preserve:
        src_doc = v.get("source_latex")
        if not src_doc:
            project = db.get_project(v["project_id"])
            resume_doc_id = (project or {}).get("resume_document_id")
            doc = db.get_document(resume_doc_id) if resume_doc_id else None
            source_latex = (doc.get("meta") or {}).get("latex_source") if doc else None
            if source_latex and latex_service.is_latex_source(source_latex):
                original = source_latex
    source = latex_service.render_latex(content, v.get("layout") or {}, original)
    return {"latex": source, "preserved_source": bool(original)}


@router.post("/latex/compile")
def compile_latex(payload: dict):
    source = (payload or {}).get("latex") or ""
    if not source.strip():
        raise HTTPException(422, "No LaTeX source supplied.")
    result = latex_service.compile_latex(source)
    if not result["ok"]:
        return {"ok": False, "compiler": result.get("compiler"),
                "available": result.get("available", False), "log": result.get("log", "")[-4000:]}
    headers = {"Content-Disposition": 'attachment; filename="resume.pdf"'}
    return Response(content=result["pdf_bytes"], media_type="application/pdf", headers=headers)


def _slug(text: str) -> str:
    s = re.sub(r"[^A-Za-z0-9._-]+", "-", text).strip("-").lower()
    return s[:80] or "resume"
