"""Shared API helpers."""
from __future__ import annotations

import logging

from fastapi import HTTPException

from app.store import db

logger = logging.getLogger("app.api")


def get_doc_text(document_id: str | None, inline_text: str | None, kind: str) -> tuple[str, list[str]]:
    """Resolve inline text or a stored document, returning (text, supporting_texts)."""
    if inline_text and inline_text.strip():
        return inline_text.strip(), []
    if not document_id:
        raise HTTPException(422, f"A {kind} is required (document_id or text).")
    doc = db.get_document(document_id)
    if not doc:
        raise HTTPException(404, f"{kind.capitalize()} document not found.")
    return doc["text"], []


def require(doc_id: str | None, label: str) -> dict:
    if not doc_id:
        raise HTTPException(422, f"{label} is required.")
    doc = db.get_document(doc_id)
    if not doc:
        raise HTTPException(404, f"{label} not found.")
    return doc


def require_version(version_id: str) -> dict:
    v = db.get_version(version_id)
    if not v:
        raise HTTPException(404, "Resume version not found.")
    return v


def require_project(project_id: str) -> dict:
    p = db.get_project(project_id)
    if not p:
        raise HTTPException(404, "Project not found.")
    return p


def supporting_text(ids: list[str] | None) -> str:
    parts: list[str] = []
    for i, doc_id in enumerate(ids or []):
        doc = db.get_document(doc_id)
        if not doc:
            continue
        label = doc.get("filename") or f"document {i + 1}"
        parts.append(f"--- {label} ---\n{doc['text']}")
    return "\n\n".join(parts)
