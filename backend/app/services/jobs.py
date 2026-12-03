"""Background job runner for analysis and optimisation pipelines."""
from __future__ import annotations

import asyncio
import logging
import time
from typing import Any, Coroutine

from app.ai.client import AIClient, AIError, get_ai_client
from app.ai.pipeline import STAGES, Pipeline, PipelineError
from app.services import ats as ats_service
from app.services import latex as latex_service
from app.store import db

logger = logging.getLogger("app.jobs")

_tasks: set[asyncio.Task] = set()
STAGE_INDEX = {s["key"]: i for i, s in enumerate(STAGES)}


def _blank_stages() -> list[dict]:
    return [{"key": s["key"], "label": s["label"], "status": "pending", "detail": "",
             "started_at": None, "finished_at": None} for s in STAGES]


def create_job(kind: str) -> dict:
    return db.create_job(kind, _blank_stages())


def _progress_update(job_id: str, key: str, status: str, detail: str | None) -> None:
    job = db.get_job(job_id)
    if not job:
        return
    stages = job.get("stages") or _blank_stages()
    for st in stages:
        if st["key"] == key:
            st["status"] = status
            if detail:
                st["detail"] = detail
            if status == "running" and not st.get("started_at"):
                st["started_at"] = time.time()
            if status in {"done", "failed", "skipped"}:
                st["finished_at"] = time.time()
    progress = _weighted_progress(stages)
    stage_label = next((s["label"] for s in stages if s["key"] == key), key)
    db.update_job(job_id, stages=stages, progress=progress, stage=stage_label,
                  status="running" if status != "done" or progress < 100 else "done")


def _weighted_progress(stages: list[dict]) -> float:
    total = sum(s.get("weight", 0.11) for s in STAGES)
    done = 0.0
    for st, meta in zip(stages, STAGES):
        if st["status"] in {"done", "skipped"}:
            done += meta["weight"]
        elif st["status"] == "running":
            done += meta["weight"] * 0.35
    return round(min(99.0, done / total * 100), 1)


def start_analysis_job(payload: dict) -> dict:
    job = create_job("analysis")
    task = asyncio.create_task(_run(job["id"], "analysis", payload))
    _tasks.add(task)
    task.add_done_callback(_tasks.discard)
    return job


def start_optimize_job(payload: dict) -> dict:
    job = create_job("optimize")
    task = asyncio.create_task(_run(job["id"], "optimize", payload))
    _tasks.add(task)
    task.add_done_callback(_tasks.discard)
    return job


async def _run(job_id: str, kind: str, payload: dict) -> None:
    # Each job owns its HTTP client: a shared singleton must not be closed by a
    # finishing job while another job is still streaming from it.
    client = AIClient()
    pipeline = Pipeline(client)
    started = time.time()
    db.update_job(job_id, status="running", stage="Starting", progress=1.0)

    async def progress(key: str, status: str, detail: str | None = None) -> None:
        _progress_update(job_id, key, status, detail)

    try:
        resume_text = payload["resume_text"]
        jd_text = payload["jd_text"]
        supporting = payload.get("supporting_text", "")
        if kind == "analysis":
            bundle, content = await pipeline.analyse(resume_text, jd_text, supporting, progress)
            ats_report = ats_service.score_resume(content, bundle.jd, bundle.match, payload.get("layout"))
            bundle.ats = ats_report
            result = {"content": content.model_dump(), "bundle": bundle.model_dump(),
                      "ats": ats_report.model_dump()}
            if payload.get("project_id"):
                db.touch_project(payload["project_id"], analysis={**bundle.model_dump(),
                                                                   "source": content.model_dump()})
            db.update_job(job_id, status="done", stage="Analysis complete", progress=100.0,
                          result=result)
        else:
            layout = payload.get("layout") or {}
            out = await pipeline.optimize(resume_text, jd_text, supporting, layout, progress,
                                          analysis=payload.get("analysis"),
                                          source_content=payload.get("source"))
            latex_source = latex_service.render_latex(out["content"], layout)
            version = db.create_version(
                project_id=payload["project_id"],
                label=payload.get("label") or _default_label(out["jd"]),
                template=layout.get("template", "modern"),
                layout=layout,
                content=out["content"],
                source=out["source"],
                jd=out["jd"],
                scores=out["scores"],
                changes=out["changes"],
                latex=latex_source,
                role_family=payload.get("role_family"),
            )
            db.touch_project(payload["project_id"])
            db.update_job(job_id, status="done", stage="Resume ready", progress=100.0,
                          result={"version_id": version["id"] if version else None,
                                  "scores": out["scores"],
                                  "change_count": len(out["changes"])})
        logger.info("job %s (%s) completed in %.1fs", job_id, kind, time.time() - started)
    except PipelineError as exc:
        logger.error("job %s failed at stage %s: %s", job_id, exc.stage, exc)
        _mark_stage_failed(job_id, exc.stage, str(exc))
        db.update_job(job_id, status="failed", error=str(exc), stage=f"Failed: {exc.stage}")
    except AIError as exc:
        logger.error("job %s AI error: %s", job_id, exc)
        db.update_job(job_id, status="failed", error=str(exc), stage="AI provider error")
    except Exception as exc:  # noqa: BLE001
        logger.exception("job %s crashed", job_id)
        db.update_job(job_id, status="failed", error=f"{exc.__class__.__name__}: {exc}",
                      stage="Failed")
    finally:
        try:
            await client.aclose()
        except Exception:  # noqa: BLE001
            pass


def _mark_stage_failed(job_id: str, key: str, message: str) -> None:
    job = db.get_job(job_id)
    if not job:
        return
    stages = job.get("stages") or []
    for st in stages:
        if st["key"] == key:
            st["status"] = "failed"
            st["detail"] = message[:400]
            st["finished_at"] = time.time()
    db.update_job(job_id, stages=stages)


def _default_label(bundle: dict) -> str:
    title = (bundle.get("jd") or {}).get("title") or "Optimised Resume"
    return f"{title} — tailored"
