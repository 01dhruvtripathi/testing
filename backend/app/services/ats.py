"""Deterministic ATS scoring and keyword matching.

The score is fully explainable: every point maps to a rule below. It is an
estimate of parsing/keyword alignment, not a prediction of selection.
"""
from __future__ import annotations

import re
from collections import Counter
from typing import Iterable

from app.models.schemas import (
    ATSBreakdown, ATSReport, JDAnalysis, MatchReport, ResumeContent,
)

STOPWORDS = {
    "and", "or", "the", "a", "an", "to", "of", "in", "for", "with", "on", "at", "by",
    "as", "is", "are", "be", "will", "you", "we", "our", "your", "their", "this",
    "that", "from", "have", "has", "can", "able", "ability", "work", "working",
    "including", "etc", "plus", "strong", "good", "excellent", "experience",
}

SYNONYMS = {
    "javascript": ["js", "ecmascript"],
    "typescript": ["ts"],
    "python": ["py"],
    "kubernetes": ["k8s"],
    "postgresql": ["postgres", "psql"],
    "machine learning": ["ml"],
    "artificial intelligence": ["ai"],
    "natural language processing": ["nlp"],
    "continuous integration": ["ci", "ci/cd", "cicd"],
    "continuous deployment": ["cd"],
    "amazon web services": ["aws"],
    "google cloud platform": ["gcp"],
    "representational state transfer": ["rest", "restful"],
    "structured query language": ["sql"],
    "user interface": ["ui"],
    "user experience": ["ux"],
    "information technology": ["it"],
    "object oriented programming": ["oop"],
    "version control": ["git"],
    "containerisation": ["docker", "containers"],
    "containerization": ["docker", "containers"],
}

STRONG_VERBS = {
    "built", "designed", "developed", "engineered", "implemented", "architected", "led",
    "launched", "shipped", "optimised", "optimized", "reduced", "increased", "improved",
    "automated", "migrated", "refactored", "scaled", "delivered", "created", "integrated",
    "deployed", "established", "streamlined", "accelerated", "cut", "grew", "drove",
    "owned", "mentored", "analysed", "analyzed", "researched", "published", "diagnosed",
    "resolved", "trained", "fine-tuned", "benchmarked", "validated", "prototyped",
}

WEAK_OPENERS = {"responsible", "worked", "helped", "assisted", "involved", "participated",
                "was", "were", "did", "handled", "used", "tasked"}

STANDARD_SECTIONS = {
    "summary": {"summary", "profile", "objective", "about"},
    "experience": {"experience", "work experience", "employment", "professional experience"},
    "education": {"education", "academics", "academic background"},
    "skills": {"skills", "technical skills", "core competencies", "technologies"},
    "projects": {"projects", "selected projects", "personal projects"},
    "certifications": {"certifications", "certificates", "licenses"},
}


def normalise(text: str) -> str:
    text = (text or "").lower()
    text = re.sub(r"[\u2010-\u2015]", "-", text)
    text = re.sub(r"[^a-z0-9+#./\- ]", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def _variants(keyword: str) -> list[str]:
    k = normalise(keyword)
    out = {k}
    for canon, alts in SYNONYMS.items():
        if k == canon or k in alts:
            out.add(canon)
            out.update(alts)
    # naive plural handling
    if k.endswith("s") and len(k) > 4:
        out.add(k[:-1])
    else:
        out.add(k + "s")
    return [v for v in out if v]


def keyword_present(keyword: str, haystack_norm: str) -> bool:
    for v in _variants(keyword):
        if re.search(rf"(?<![a-z0-9]){re.escape(v)}(?![a-z0-9])", haystack_norm):
            return True
    return False


def flatten_content(content: ResumeContent | dict) -> str:
    c = content if isinstance(content, ResumeContent) else ResumeContent.model_validate(content or {})
    parts: list[str] = [c.headline, c.summary]
    for g in c.skills:
        parts.append(g.group + ": " + ", ".join(g.items))
    for e in c.experience:
        parts.append(f"{e.role} {e.company} {e.location} {e.start} {e.end}")
        parts.extend(e.bullets)
        parts.extend(e.technologies)
    for p in c.projects:
        parts.append(f"{p.name} {p.subtitle}")
        parts.extend(p.bullets)
        parts.extend(p.technologies)
    for ed in c.education:
        parts.append(f"{ed.degree} {ed.field} {ed.institution}")
        parts.extend(ed.details)
    for sec in c.certifications:
        parts.append(f"{sec.name} {sec.issuer} {sec.year} {sec.details}")
    for p in c.publications:
        parts.append(f"{p.title} {p.venue} {p.year}")
    for a in c.awards:
        parts.append(f"{a.title} {a.issuer} {a.year}")
    for a in c.activities:
        parts.append(f"{a.title} {a.details}")
    for cs in c.custom_sections:
        parts.append(cs.heading)
        parts.extend(cs.items)
    if c.personal.name:
        parts.append(c.personal.name)
    return "\n".join(p for p in parts if p)


def keyword_report(content: ResumeContent | dict, keywords: Iterable[str]) -> dict:
    haystack = normalise(flatten_content(content))
    kws = [k for k in dict.fromkeys(keywords) if k and k.strip()]
    matched = [k for k in kws if keyword_present(k, haystack)]
    missing = [k for k in kws if k not in matched]
    return {
        "matched": matched,
        "missing": missing,
        "coverage": round(len(matched) / len(kws), 3) if kws else 0.0,
        "density": _density(haystack, matched),
    }


def _density(haystack: str, matched: list[str]) -> dict:
    words = haystack.split()
    if not words:
        return {"per_100_words": 0.0, "stuffing_risk": "none"}
    hits = sum(len(re.findall(rf"(?<![a-z0-9]){re.escape(normalise(k))}(?![a-z0-9])", haystack)) for k in matched)
    per100 = round(hits / len(words) * 100, 2)
    risk = "high" if per100 > 12 else "medium" if per100 > 8 else "none"
    return {"per_100_words": per100, "stuffing_risk": risk}


# ---------------------------------------------------------------------------
# Score
# ---------------------------------------------------------------------------
def score_resume(content: ResumeContent | dict, jd: JDAnalysis | dict,
                 match: MatchReport | dict | None = None,
                 layout: dict | None = None) -> ATSReport:
    c = content if isinstance(content, ResumeContent) else ResumeContent.model_validate(content or {})
    j = jd if isinstance(jd, JDAnalysis) else JDAnalysis.model_validate(jd or {})
    m = (match if isinstance(match, MatchReport) else MatchReport.model_validate(match or {})) if match else None
    layout = layout or {}

    keywords = _dedupe(j.ats_keywords + j.technical_skills + j.tools + j.frameworks + j.languages)
    kw = keyword_report(c, keywords)
    breakdown: list[ATSBreakdown] = []

    # 1. Keyword coverage — 40 pts
    kw_score = round(kw["coverage"] * 40, 1)
    breakdown.append(ATSBreakdown(
        dimension="Keyword coverage", score=kw_score, max_score=40,
        detail=f"{len(kw['matched'])}/{len(keywords)} JD keywords present "
               f"({kw['coverage'] * 100:.0f}%). Exact-phrase matching with common synonyms.",
    ))

    # 2. Requirement alignment — 20 pts
    align = 0.0
    if m and m.requirement_matches:
        weights = {"strong": 1.0, "partial": 0.5, "missing": 0.0}
        align = sum(weights.get(r.status, 0) for r in m.requirement_matches) / len(m.requirement_matches) * 20
    else:
        align = kw["coverage"] * 20
    breakdown.append(ATSBreakdown(
        dimension="Requirement alignment", score=round(align, 1), max_score=20,
        detail="Weighted evidence per JD requirement (strong=1, partial=0.5).",
    ))

    # 3. Structure & parseability — 15 pts
    struct = _structure_score(c)
    breakdown.append(ATSBreakdown(
        dimension="Structure & parseability", score=struct["score"], max_score=15,
        detail=struct["detail"],
    ))

    # 4. Impact & writing quality — 15 pts
    impact = _impact_score(c)
    breakdown.append(ATSBreakdown(
        dimension="Impact & writing", score=impact["score"], max_score=15, detail=impact["detail"],
    ))

    # 5. Contact & format hygiene — 10 pts
    fmt = _format_score(c, layout)
    breakdown.append(ATSBreakdown(
        dimension="Contact & format hygiene", score=fmt["score"], max_score=10, detail=fmt["detail"],
    ))

    total = round(sum(b.score for b in breakdown))
    total = max(0, min(100, total))

    section_recs = []
    for sec, aliases in STANDARD_SECTIONS.items():
        present = _section_present(c, sec)
        if not present and sec in {"summary", "skills", "experience", "education"}:
            section_recs.append({"section": sec,
                                 "recommendation": f"Add a standard '{sec.title()}' heading — ATS parsers "
                                                   "look for conventional section names."})
    if kw["missing"]:
        section_recs.append({"section": "skills",
                             "recommendation": "Consider these JD keywords only if genuinely supported: "
                                               + ", ".join(kw["missing"][:12])})
    flags = []
    if kw["density"]["stuffing_risk"] != "none":
        flags.append(f"Keyword density {kw['density']['per_100_words']}/100 words — "
                     f"{kw['density']['stuffing_risk']} stuffing risk.")
    if layout.get("columns", 1) != 1:
        flags.append("Multi-column layouts parse unreliably in older ATS engines.")
    if not c.personal.email:
        flags.append("No email address detected.")
    if not _date_format_ok(c):
        flags.append("Inconsistent or missing dates reduce tenure parsing accuracy.")

    return ATSReport(
        score=total, grade=_grade(total), breakdown=breakdown,
        keyword_coverage=kw["coverage"], matched_keywords=kw["matched"],
        missing_keywords=kw["missing"], section_recommendations=section_recs,
        formatting_flags=flags,
        methodology=(
            "Estimated alignment score (0-100): keyword coverage 40, requirement alignment 20, "
            "structure & parseability 15, impact & writing 15, contact & format hygiene 10. "
            "Keywords are matched with word boundaries plus a synonym map. No score guarantees ATS "
            "selection or an interview — ATS platforms differ and recruiters read semantically."
        ),
    )


def _grade(score: int) -> str:
    if score >= 85:
        return "Excellent"
    if score >= 70:
        return "Strong"
    if score >= 55:
        return "Moderate"
    return "Needs work"


def _structure_score(c: ResumeContent) -> dict:
    pts = 0.0
    notes = []
    core = ["summary", "skills", "experience", "education"]
    present = [s for s in core if _section_present(c, s)]
    pts += len(present) / len(core) * 7
    notes.append(f"{len(present)}/4 core headings")
    if c.section_order:
        pts += 2
        notes.append("explicit section order")
    if c.personal.email or c.personal.phone:
        pts += 2
    if _date_format_ok(c):
        pts += 2
    bullets = [b for e in c.experience for b in e.bullets] + [b for p in c.projects for b in p.bullets]
    if bullets and all(3 <= len(b.split()) <= 40 for b in bullets):
        pts += 2
    return {"score": round(min(15, pts), 1), "detail": "; ".join(notes)}


def _impact_score(c: ResumeContent) -> dict:
    bullets = [b.strip() for e in c.experience for b in e.bullets] + \
              [b.strip() for p in c.projects for b in p.bullets]
    if not bullets:
        return {"score": 0.0, "detail": "No experience or project bullets found."}
    strong = sum(1 for b in bullets if _first_word(b) in STRONG_VERBS)
    weak = sum(1 for b in bullets if _first_word(b) in WEAK_OPENERS)
    quantified = sum(1 for b in bullets if re.search(r"\d", b))
    too_long = sum(1 for b in bullets if len(b.split()) > 34)
    score = 0.0
    score += strong / len(bullets) * 8
    score += min(quantified / len(bullets), 0.35) / 0.35 * 4
    score += (1 - min(1.0, (weak + too_long) / max(1, len(bullets)))) * 3
    return {"score": round(min(15, score), 1),
            "detail": f"{strong}/{len(bullets)} bullets start with a strong verb, "
                      f"{quantified} contain evidence-based numbers, {weak} weak openers, "
                      f"{too_long} over 34 words."}


def _format_score(c: ResumeContent, layout: dict) -> dict:
    pts = 0.0
    notes = []
    if c.personal.name:
        pts += 2
    if c.personal.email:
        pts += 2
        notes.append("email")
    if c.personal.phone or c.personal.location:
        pts += 1
    if c.personal.links:
        pts += 1
    if layout.get("font_size", 10) >= 9:
        pts += 1
    if layout.get("margin_mm", 16) >= 12:
        pts += 1
    if layout.get("page_size", "a4") in {"a4", "letter"}:
        pts += 1
    if not any(ch in (c.summary or "") for ch in "|▌"):
        pts += 1
    return {"score": round(min(10, pts), 1), "detail": "contact completeness, typography and layout hygiene"}


def _section_present(c: ResumeContent, section: str) -> bool:
    if section == "summary":
        return bool(c.summary.strip())
    if section == "skills":
        return any(g.items for g in c.skills)
    if section == "experience":
        return bool(c.experience)
    if section == "education":
        return bool(c.education)
    if section == "projects":
        return bool(c.projects)
    if section == "certifications":
        return bool(c.certifications)
    return False


def _date_format_ok(c: ResumeContent) -> bool:
    dates = [e.start for e in c.experience] + [e.end for e in c.experience] + \
            [e.start for e in c.education] + [e.end for e in c.education]
    dates = [d for d in dates if d and d.strip().lower() not in {"present", "current", "now"}]
    if not dates:
        return False
    good = sum(1 for d in dates if re.match(
        r"^(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\.?\s+\d{4}$|^\d{4}$", d.strip().lower()))
    return good / len(dates) >= 0.7


def _first_word(bullet: str) -> str:
    words = re.findall(r"[A-Za-z]+", bullet or "")
    return words[0].lower() if words else ""


def _dedupe(items: Iterable[str]) -> list[str]:
    seen, out = set(), []
    for i in items:
        if not i:
            continue
        k = normalise(i)
        if len(k) < 2 or k in STOPWORDS or k in seen:
            continue
        seen.add(k)
        out.append(i.strip())
    return out


def content_lint(c: ResumeContent) -> list[dict]:
    """Cheap deterministic checks surfaced alongside the AI quality report."""
    issues: list[dict] = []
    bullets = [b for e in c.experience for b in e.bullets]
    counts = Counter(normalise(b) for b in bullets)
    for text, n in counts.items():
        if n > 1 and text:
            issues.append({"severity": "warning", "location": "experience",
                           "issue": f"Duplicate bullet repeated {n} times: {text[:80]}",
                           "suggestion": "Merge or remove the duplicate."})
    for i, e in enumerate(c.experience):
        if not e.bullets:
            issues.append({"severity": "warning", "location": f"experience[{i}] {e.company}",
                           "issue": "Experience entry has no bullets.",
                           "suggestion": "Add 2-3 evidence-based bullets or remove the entry."})
    for b in bullets:
        n = len(b.split())
        if n > 34:
            issues.append({"severity": "info", "location": "experience",
                           "issue": f"Bullet is {n} words: {b[:70]}...",
                           "suggestion": "Split into two bullets or cut to one idea."})
    if not c.summary.strip():
        issues.append({"severity": "warning", "location": "summary", "issue": "Missing summary.",
                       "suggestion": "Add a 2-3 line targeted summary."})
    return issues
