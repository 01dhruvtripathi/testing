"""Nine-stage optimisation pipeline (DeepSeek reasoning at every step)."""
from __future__ import annotations

import asyncio
import logging
import re
import time
from typing import Any, Awaitable, Callable

from app.ai.client import AIClient, AIError, get_ai_client
from app.ai import guardrails, prompts
from app.models.schemas import (
    AnalysisBundle, ATSReport, EducationItem, ExperienceItem, GapReport, JDAnalysis,
    MatchReport, ProjectItem, QualityReport, RecruiterReview, ResumeChange, ResumeContent,
    SkillGroup, Strategy,
)
from app.services import ats as ats_service

logger = logging.getLogger("app.pipeline")

ProgressFn = Callable[[str, str, str | None], Awaitable[None]]

STAGES: list[dict] = [
    {"key": "parse_resume", "label": "Parsing resume", "weight": 0.12},
    {"key": "analyze_jd", "label": "Analysing job description", "weight": 0.12},
    {"key": "match", "label": "Matching profile to job", "weight": 0.14},
    {"key": "gaps", "label": "Finding gaps and weak spots", "weight": 0.12},
    {"key": "strategy", "label": "Planning resume strategy", "weight": 0.10},
    {"key": "write", "label": "Rewriting content", "weight": 0.22},
    {"key": "ats", "label": "Optimising for ATS", "weight": 0.06},
    {"key": "recruiter", "label": "Recruiter review", "weight": 0.06},
    {"key": "quality", "label": "Final quality check", "weight": 0.06},
]


class PipelineError(RuntimeError):
    def __init__(self, stage: str, message: str, detail: Any = None):
        super().__init__(f"{stage}: {message}")
        self.stage = stage
        self.detail = detail


# ---------------------------------------------------------------------------
# Normalisation helpers
# ---------------------------------------------------------------------------
def _str(v: Any) -> str:
    if v is None:
        return ""
    if isinstance(v, (list, tuple)):
        return ", ".join(_str(x) for x in v if x is not None)
    return str(v).strip()


def _list(v: Any) -> list:
    if v is None:
        return []
    if isinstance(v, list):
        return v
    if isinstance(v, dict):
        return list(v.values())
    if isinstance(v, str):
        return [s.strip(" -•\t") for s in re.split(r"[\n;]", v) if s.strip()]
    return [v]


def _strlist(v: Any) -> list[str]:
    return [s for s in (_str(x) for x in _list(v)) if s]


def _dict(v: Any) -> dict:
    return v if isinstance(v, dict) else {}


def normalise_content(raw: dict, fallback: ResumeContent | None = None) -> ResumeContent:
    raw = _dict(raw)
    fb = fallback or ResumeContent()
    p = _dict(raw.get("personal"))

    def link(x: Any) -> dict:
        if isinstance(x, str):
            return {"label": "link", "url": x}
        d = _dict(x)
        return {"label": _str(d.get("label") or d.get("name") or d.get("type")),
                "url": _str(d.get("url") or d.get("href") or d.get("link"))}

    personal = {
        "name": _str(p.get("name")) or fb.personal.name,
        "title": _str(p.get("title")) or fb.personal.title,
        "email": _str(p.get("email")) or fb.personal.email,
        "phone": _str(p.get("phone")) or fb.personal.phone,
        "location": _str(p.get("location")) or fb.personal.location,
        "links": [link(x) for x in _list(p.get("links")) if _str(link(x)["url"])] or
                 [l.model_dump() for l in fb.personal.links],
    }

    skills: list[dict] = []
    bare: list[str] = []
    for g in _list(raw.get("skills")):
        if isinstance(g, str):
            bare.append(g)
            continue
        d = _dict(g)
        items = _strlist(d.get("items") or d.get("skills") or d.get("values"))
        if items:
            name = _str(d.get("group") or d.get("category") or d.get("name")) or "Skills"
            existing = next((s for s in skills if s["group"].lower() == name.lower()), None)
            if existing:
                existing["items"].extend(x for x in items if x not in existing["items"])
            else:
                skills.append({"group": name, "items": items})
    if bare:
        existing = next((s for s in skills if s["group"].lower() == "skills"), None)
        if existing:
            existing["items"].extend(x for x in bare if x not in existing["items"])
        else:
            skills.append({"group": "Skills", "items": list(dict.fromkeys(bare))})

    exp = []
    for e in _list(raw.get("experience")):
        d = _dict(e)
        bullets = _strlist(d.get("bullets") or d.get("highlights") or d.get("achievements"))
        techs = _strlist(d.get("technologies") or d.get("tech") or d.get("tools"))
        exp.append({
            "company": _str(d.get("company") or d.get("organisation") or d.get("organization")),
            "role": _str(d.get("role") or d.get("title") or d.get("position")),
            "location": _str(d.get("location")),
            "start": _str(d.get("start") or d.get("start_date")),
            "end": _str(d.get("end") or d.get("end_date")),
            "bullets": bullets, "technologies": techs,
        })
    proj = []
    for e in _list(raw.get("projects")):
        d = _dict(e)
        proj.append({
            "name": _str(d.get("name") or d.get("title")),
            "subtitle": _str(d.get("subtitle") or d.get("role") or d.get("type")),
            "link": _str(d.get("link") or d.get("url")),
            "bullets": _strlist(d.get("bullets") or d.get("highlights") or d.get("description")),
            "technologies": _strlist(d.get("technologies") or d.get("tech") or d.get("stack")),
        })
    edu = []
    for e in _list(raw.get("education")):
        d = _dict(e)
        edu.append({
            "institution": _str(d.get("institution") or d.get("school") or d.get("university")),
            "degree": _str(d.get("degree")),
            "field": _str(d.get("field") or d.get("major")),
            "location": _str(d.get("location")),
            "start": _str(d.get("start") or d.get("start_date")),
            "end": _str(d.get("end") or d.get("end_date") or d.get("year")),
            "details": _strlist(d.get("details") or d.get("highlights")),
        })
    certs = []
    for e in _list(raw.get("certifications")):
        if isinstance(e, str):
            certs.append({"name": e, "issuer": "", "year": "", "details": ""})
        else:
            d = _dict(e)
            certs.append({"name": _str(d.get("name") or d.get("title")), "issuer": _str(d.get("issuer")),
                          "year": _str(d.get("year") or d.get("date")), "details": _str(d.get("details"))})
    pubs = []
    for e in _list(raw.get("publications")):
        d = _dict(e) if not isinstance(e, str) else {"title": e}
        pubs.append({"title": _str(d.get("title")), "venue": _str(d.get("venue") or d.get("journal")),
                     "year": _str(d.get("year")), "link": _str(d.get("link") or d.get("url"))})
    awards = []
    for e in _list(raw.get("awards")):
        d = _dict(e) if not isinstance(e, str) else {"title": e}
        awards.append({"title": _str(d.get("title") or d.get("name")), "issuer": _str(d.get("issuer")),
                       "year": _str(d.get("year"))})
    acts = []
    for e in _list(raw.get("activities")):
        d = _dict(e) if not isinstance(e, str) else {"title": e}
        acts.append({"title": _str(d.get("title")), "details": _str(d.get("details") or d.get("description"))})

    order = _strlist(raw.get("section_order")) or fb.section_order or \
        ["summary", "skills", "experience", "projects", "education", "certifications"]

    content = ResumeContent(
        personal=personal,  # type: ignore[arg-type]
        headline=_str(raw.get("headline")) or fb.headline,
        summary=_str(raw.get("summary")) or fb.summary,
        skills=[SkillGroup(**s) for s in skills],
        experience=[ExperienceItem(**e) for e in exp],
        projects=[ProjectItem(**p) for p in proj],
        education=[EducationItem(**e) for e in edu],
        certifications=certs,  # type: ignore[arg-type]
        publications=pubs,  # type: ignore[arg-type]
        awards=awards,  # type: ignore[arg-type]
        activities=acts,  # type: ignore[arg-type]
        section_order=[s for s in order if isinstance(s, str)],
    )
    # Never let the writer drop whole sections silently.
    if fb.experience and not content.experience:
        content.experience = fb.experience
    if fb.education and not content.education:
        content.education = fb.education
    if fb.personal.email and not content.personal.email:
        content.personal.email = fb.personal.email
    return content


def _safe_model(model_cls, data: dict, defaults: dict | None = None):
    merged = {**(defaults or {}), **_dict(data)}
    try:
        return model_cls.model_validate(merged)
    except Exception as exc:  # noqa: BLE001
        logger.warning("schema coercion failed for %s: %s", model_cls.__name__, exc)
        return model_cls(**{k: v for k, v in (defaults or {}).items()})


# ---------------------------------------------------------------------------
# Pipeline
# ---------------------------------------------------------------------------
class Pipeline:
    def __init__(self, client: AIClient | None = None):
        self.client = client or get_ai_client()

    async def _stage(self, progress: ProgressFn | None, key: str, status: str, detail: str | None = None):
        if progress:
            await progress(key, status, detail)

    async def parse_resume(self, resume_text: str, supporting_text: str = "",
                           progress: ProgressFn | None = None) -> ResumeContent:
        await self._stage(progress, "parse_resume", "running")
        t = time.perf_counter()
        try:
            data = await self.client.complete_json(
                prompts.resume_parse_messages(resume_text, supporting_text),
                system=prompts.RESUME_SYSTEM, max_tokens=8000, purpose="parse_resume",
            )
        except AIError as exc:
            raise PipelineError("parse_resume", str(exc), exc.to_dict()) from exc
        content = normalise_content(data)
        if not (content.experience or content.projects or content.education):
            # A truncated JSON object can still be "repaired" into a valid but
            # almost empty profile. Retry once with a bigger budget, then fail
            # loudly instead of producing a near-empty resume.
            logger.warning("resume parse returned no experience/projects/education — retrying")
            try:
                data = await self.client.complete_json(
                    prompts.resume_parse_messages(resume_text, supporting_text),
                    system=prompts.RESUME_SYSTEM, max_tokens=14000, purpose="parse_resume-retry",
                )
            except AIError as exc:
                raise PipelineError("parse_resume", str(exc), exc.to_dict()) from exc
            content = normalise_content(data)
            if not (content.experience or content.projects or content.education):
                raise PipelineError(
                    "parse_resume",
                    "The model returned an incomplete profile (no experience, projects or education). "
                    "Nothing was saved — please retry.")
        notes = _strlist(data.get("extraction_notes"))
        logger.info("resume parsed in %.1fs (%d experience, %d projects)",
                    time.perf_counter() - t, len(content.experience), len(content.projects))
        await self._stage(progress, "parse_resume", "done",
                          f"{len(content.experience)} roles, {len(content.projects)} projects extracted")
        if notes:
            logger.info("extraction notes: %s", "; ".join(notes[:5]))
        return content

    async def analyse_jd(self, jd_text: str, progress: ProgressFn | None = None) -> JDAnalysis:
        await self._stage(progress, "analyze_jd", "running")
        try:
            data = await self.client.complete_json(
                prompts.jd_analysis_messages(jd_text),
                system=prompts.JD_SYSTEM, max_tokens=8000, purpose="analyze_jd",
            )
        except AIError as exc:
            raise PipelineError("analyze_jd", str(exc), exc.to_dict()) from exc
        jd = _safe_model(JDAnalysis, data)
        if not jd.ats_keywords:
            jd.ats_keywords = list(dict.fromkeys(
                jd.technical_skills + jd.tools + jd.frameworks + jd.languages))[:30]
        await self._stage(progress, "analyze_jd", "done",
                          f"{jd.title or 'role'} · {len(jd.ats_keywords)} ATS keywords")
        return jd

    async def analyse(self, resume_text: str, jd_text: str, supporting_text: str = "",
                      progress: ProgressFn | None = None) -> tuple[AnalysisBundle, ResumeContent]:
        """Stages 1-5: parse, JD analysis, match, gaps, strategy."""
        profile_task = self.parse_resume(resume_text, supporting_text, progress)
        jd_task = self.analyse_jd(jd_text, progress)
        content, jd = await asyncio.gather(profile_task, jd_task)

        await self._stage(progress, "match", "running")
        try:
            match_raw = await self.client.complete_json(
                prompts.match_messages(content.model_dump(), jd.model_dump()),
                system=prompts.MATCH_SYSTEM, max_tokens=5000, purpose="match",
            )
        except AIError as exc:
            raise PipelineError("match", str(exc), exc.to_dict()) from exc
        match = _safe_model(MatchReport, match_raw)
        await self._stage(progress, "match", "done", f"Match score {match.overall_score}/100")

        await self._stage(progress, "gaps", "running")
        try:
            gaps_raw = await self.client.complete_json(
                prompts.gap_messages(content.model_dump(), jd.model_dump(), match.model_dump()),
                system=prompts.GAP_SYSTEM, max_tokens=6000, purpose="gaps",
            )
        except AIError as exc:
            raise PipelineError("gaps", str(exc), exc.to_dict()) from exc
        gaps = _safe_model(GapReport, gaps_raw)
        await self._stage(progress, "gaps", "done", f"{len(gaps.critical_gaps)} critical gaps")

        await self._stage(progress, "strategy", "running")
        try:
            strat_raw = await self.client.complete_json(
                prompts.strategy_messages(content.model_dump(), jd.model_dump(),
                                          match.model_dump(), gaps.model_dump()),
                system=prompts.STRATEGY_SYSTEM, max_tokens=4000, purpose="strategy",
            )
        except AIError as exc:
            raise PipelineError("strategy", str(exc), exc.to_dict()) from exc
        strategy = _safe_model(Strategy, strat_raw)
        if not strategy.section_order:
            strategy.section_order = content.section_order or [
                "summary", "skills", "experience", "projects", "education", "certifications"]
        await self._stage(progress, "strategy", "done", strategy.template)

        return AnalysisBundle(jd=jd, match=match, gaps=gaps, strategy=strategy), content

    async def optimize(self, resume_text: str, jd_text: str, supporting_text: str = "",
                       layout: dict | None = None, progress: ProgressFn | None = None,
                       analysis: dict | None = None, source_content: dict | None = None) -> dict:
        """Full pipeline: stages 1-9 plus deterministic scoring.

        When an analysis bundle is supplied (from an earlier run) stages 1-5 are
        reused instead of being paid for twice.
        """
        if analysis:
            bundle = AnalysisBundle.model_validate(analysis)
            source = (ResumeContent.model_validate(source_content) if source_content
                      else await self.parse_resume(resume_text, supporting_text))
            for key, label in (("parse_resume", "reused from analysis"),
                               ("analyze_jd", "reused from analysis"),
                               ("match", "reused from analysis"),
                               ("gaps", "reused from analysis"),
                               ("strategy", "reused from analysis")):
                await self._stage(progress, key, "done", label)
        else:
            bundle, source = await self.analyse(resume_text, jd_text, supporting_text, progress)

        await self._stage(progress, "write", "running")
        try:
            write_raw = await self.client.complete_json(
                prompts.writer_messages(source.model_dump(), bundle.jd.model_dump(),
                                        bundle.strategy.model_dump(), bundle.gaps.model_dump()),
                system=prompts.WRITER_SYSTEM, max_tokens=14000, temperature=0.25, purpose="write",
            )
        except AIError as exc:
            raise PipelineError("write", str(exc), exc.to_dict()) from exc
        content = normalise_content(_dict(write_raw.get("content")), fallback=source)
        if not content.summary and bundle.strategy.summary_direction:
            content.summary = source.summary
        content, guard_notes = guardrails.apply(content, source)
        if guard_notes:
            logger.info("guardrails repaired %d issue(s): %s", len(guard_notes), "; ".join(guard_notes[:6]))
        changes = self._build_changes(write_raw.get("changes"), source, content)
        await self._stage(progress, "write", "done", f"{len(changes)} changes proposed")

        keyword_sets = ats_service.keyword_report(content, bundle.jd.ats_keywords + bundle.jd.technical_skills)
        await self._stage(progress, "ats", "running")
        ats_report = ats_service.score_resume(content, bundle.jd, bundle.match, layout)
        try:
            ai_ats = await self.client.complete_json(
                prompts.ats_messages(content.model_dump(), bundle.jd.model_dump(),
                                     keyword_sets["matched"], keyword_sets["missing"]),
                system=prompts.ATS_SYSTEM, max_tokens=4000, purpose="ats",
            )
            for rec in _list(ai_ats.get("section_recommendations")):
                if isinstance(rec, dict) and rec.get("recommendation"):
                    ats_report.section_recommendations.append(rec)
            ats_report.formatting_flags.extend(_strlist(ai_ats.get("formatting_flags")))
            for kw in _strlist(ai_ats.get("missing_keywords")):
                if kw and kw not in ats_report.missing_keywords:
                    ats_report.missing_keywords.append(kw)
        except AIError as exc:
            logger.warning("AI ATS pass failed (deterministic score retained): %s", exc)
            ats_report.formatting_flags.append(f"AI ATS review unavailable: {exc}")
        await self._stage(progress, "ats", "done", f"ATS estimate {ats_report.score}/100")

        await self._stage(progress, "recruiter", "running")
        try:
            rec_raw = await self.client.complete_json(
                prompts.recruiter_messages(content.model_dump(), bundle.jd.model_dump()),
                system=prompts.RECRUITER_SYSTEM, max_tokens=4000, purpose="recruiter",
            )
            recruiter = _safe_model(RecruiterReview, rec_raw)
        except AIError as exc:
            raise PipelineError("recruiter", str(exc), exc.to_dict()) from exc
        await self._stage(progress, "recruiter", "done", f"Recruiter score {recruiter.overall}/100")

        await self._stage(progress, "quality", "running")
        try:
            qc_raw = await self.client.complete_json(
                prompts.qc_messages(source.model_dump(), content.model_dump(), bundle.jd.model_dump()),
                system=prompts.QC_SYSTEM, max_tokens=5000, purpose="quality",
            )
            quality = _safe_model(QualityReport, qc_raw, {"issues": [], "factuality_notes": [],
                                                         "consistency_notes": [], "passed": True})
        except AIError as exc:
            logger.warning("QC pass failed: %s", exc)
            quality = QualityReport(passed=False, issues=[], factuality_notes=[
                f"Quality check could not run: {exc}"])
        quality.consistency_notes.extend(guard_notes[:10])
        lint = ats_service.content_lint(content)
        for item in lint:
            quality.issues.append(item)  # type: ignore[arg-type]
        if any(i.severity == "error" for i in quality.issues):
            quality.passed = False
        await self._stage(progress, "quality", "done",
                          "passed" if quality.passed else f"{len(quality.issues)} issues")

        bundle.ats = ats_report
        bundle.recruiter = recruiter
        bundle.quality = quality

        return {
            "source": source.model_dump(),
            "content": content.model_dump(),
            "jd": bundle.model_dump(),
            "changes": [c.model_dump() for c in changes],
            "scores": {
                "ats": ats_report.score,
                "match": bundle.match.overall_score,
                "recruiter": recruiter.overall,
            },
        }

    # -- change log --------------------------------------------------------
    def _build_changes(self, raw: Any, source: ResumeContent, content: ResumeContent) -> list[ResumeChange]:
        out: list[ResumeChange] = []
        for i, item in enumerate(_list(raw)):
            d = _dict(item)
            if not d:
                continue
            change = ResumeChange(
                id=f"chg_{i+1:03d}",
                section=_str(d.get("section")),
                field=_str(d.get("field")),
                index=d.get("index") if isinstance(d.get("index"), int) else None,
                before=_str(d.get("before")),
                after=_str(d.get("after")),
                rationale=_str(d.get("rationale")),
                evidence=_str(d.get("evidence")),
                kind=d.get("kind") if d.get("kind") in {"rewrite", "add", "reorder", "remove", "keyword"} else "rewrite",
                severity=d.get("severity") if d.get("severity") in {"critical", "high", "medium", "low"} else "medium",
                status="pending",
            )
            if not (change.before or change.after):
                continue
            out.append(change)
        if not out:  # deterministic fallback so the UI still has a review surface
            if source.summary.strip() != content.summary.strip():
                out.append(ResumeChange(
                    id="chg_summary", section="summary", field="Professional summary",
                    before=source.summary, after=content.summary,
                    rationale="Repositioned the summary around the job's core requirements.",
                    kind="rewrite", severity="high"))
            for idx, (old, new) in enumerate(zip(source.experience, content.experience)):
                for j, (b_old, b_new) in enumerate(zip(old.bullets, new.bullets)):
                    if b_old.strip() != b_new.strip():
                        out.append(ResumeChange(
                            id=f"chg_exp_{idx}_{j}", section="experience",
                            field=f"{new.company} · {new.role}", index=idx,
                            before=b_old, after=b_new,
                            rationale="Strengthened the action and surfaced the technical method.",
                            kind="rewrite", severity="medium"))
        return out


# ---------------------------------------------------------------------------
# Change application (accept / reject)
# ---------------------------------------------------------------------------
def _deep_replace(node: Any, old: str, new: str) -> tuple[Any, bool]:
    if isinstance(node, str):
        if node.strip() == old.strip():
            return new, True
        return node, False
    if isinstance(node, list):
        changed = False
        out = []
        for item in node:
            v, c = _deep_replace(item, old, new)
            out.append(v)
            changed = changed or c
        return out, changed
    if isinstance(node, dict):
        changed = False
        out = {}
        for k, v in node.items():
            nv, c = _deep_replace(v, old, new)
            out[k] = nv
            changed = changed or c
        return out, changed
    return node, False


def revert_change(content: dict, change: dict) -> tuple[dict, bool]:
    """Undo one accepted change by restoring its 'before' text in the given section."""
    section = change.get("section") or ""
    before = change.get("before") or ""
    after = change.get("after") or ""
    if not after:
        return content, False
    if section in content:
        updated, ok = _deep_replace(content[section], after, before)
        content[section] = updated
        return content, ok
    updated, ok = _deep_replace(content, after, before)
    return updated, ok


def reapply_change(content: dict, change: dict) -> tuple[dict, bool]:
    section = change.get("section") or ""
    before = change.get("before") or ""
    after = change.get("after") or ""
    if not before:
        return content, False
    if section in content:
        updated, ok = _deep_replace(content[section], before, after)
        content[section] = updated
        return content, ok
    return content, False
