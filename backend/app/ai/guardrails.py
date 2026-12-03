"""Deterministic guardrails applied after the AI rewrite.

The writer is instructed not to drop facts, but a model can still:
  * lose a skill that existed in the source,
  * drop a quantified achievement while "polishing" a bullet,
  * pull eligibility/marks language into education or the summary.
These checks run after generation and repair the output without inventing
anything — they only restore text that was already in the source.
"""
from __future__ import annotations

import re

from app.models.schemas import ResumeContent

_NUMBER = re.compile(r"\d[\d,]*(?:\.\d+)?%?")
_YEAR = re.compile(r"^(?:19|20)\d{2}$")
_SCHOOL_NOISE = re.compile(r"(class\s*(?:x|ix|xi{1,3}|\d{1,2})\b|backlog|eligib)", re.I)


def numbers_in(text: str) -> set[str]:
    out = set()
    for m in _NUMBER.finditer(text or ""):
        token = m.group(0).replace(",", "")
        if _YEAR.match(token):
            continue  # years are dates, not achievements
        if token in {"0", "1", "2", "3", "4", "5"}:
            continue  # too generic to prove a metric was lost
        out.add(token)
    return out


def _match_entry(source_items, target_items, key_a: str, key_b: str):
    """Pair source and rewritten entries by stable identity, falling back to index."""
    for i, src in enumerate(source_items):
        src_key = getattr(src, key_a) or ""
        found = next((t for t in target_items if src_key and src_key.lower() in f"{getattr(t, key_a)} {getattr(t, key_b)}".lower()), None)
        if found is None and i < len(target_items):
            found = target_items[i]
        if found is not None:
            yield src, found


def apply(content: ResumeContent, source: ResumeContent | None) -> tuple[ResumeContent, list[str]]:
    notes: list[str] = []
    if source is None:
        return content, notes

    # 1) Skills must never silently disappear.
    for group in source.skills:
        target = next((g for g in content.skills if g.group.strip().lower() == group.group.strip().lower()), None)
        if target is None:
            if group.items:
                content.skills.append(group.model_copy(deep=True))
                notes.append(f"restored skill group '{group.group}'")
            continue
        existing = {x.strip().lower() for x in target.items}
        for item in group.items:
            if item.strip().lower() not in existing:
                target.items.append(item)
                existing.add(item.strip().lower())
                notes.append(f"restored skill '{item}'")

    # 2) Quantified achievements must survive the rewrite.
    for src, tgt in _match_entry(source.experience, content.experience, "company", "role"):
        have = numbers_in(" ".join(tgt.bullets))
        for bullet in src.bullets:
            missing = numbers_in(bullet) - have
            if missing and bullet not in tgt.bullets:
                tgt.bullets.append(bullet)
                have |= missing
                notes.append(f"restored quantified bullet for {src.company or src.role} ({', '.join(sorted(missing))})")

    for src, tgt in _match_entry(source.projects, content.projects, "name", "subtitle"):
        have = numbers_in(" ".join(tgt.bullets))
        for bullet in src.bullets:
            missing = numbers_in(bullet) - have
            if missing and bullet not in tgt.bullets:
                tgt.bullets.append(bullet)
                have |= missing
                notes.append(f"restored quantified bullet for project {src.name} ({', '.join(sorted(missing))})")

    # 3) Education must stay compact and free of eligibility boilerplate.
    source_details = " ".join(d for e in source.education for d in e.details).lower()
    for ed in content.education:
        kept = [d for d in ed.details
                if not (_SCHOOL_NOISE.search(d) and d.lower() not in source_details)]
        if len(kept) != len(ed.details):
            notes.append(f"removed eligibility/backlog detail from {ed.institution}")
        ed.details = kept[:3]

    # 4) Summary must not read like a mark sheet.
    if content.summary:
        sentences = [s for s in re.split(r"(?<=[.!?])\s+", content.summary.strip()) if s]
        kept = [s for s in sentences if not _SCHOOL_NOISE.search(s)]
        if len(kept) != len(sentences):
            notes.append("trimmed school marks / eligibility from the summary")
        content.summary = " ".join(kept[:4]).strip()

    return content, notes
