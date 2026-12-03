"""Document upload / text ingestion endpoints."""
from __future__ import annotations

import logging

from fastapi import APIRouter, File, Form, HTTPException, UploadFile

from app.config import get_settings
from app.models.schemas import TextInput
from app.services import documents
from app.store import db

router = APIRouter(prefix="/documents", tags=["documents"])
logger = logging.getLogger("app.api.documents")


@router.post("/upload")
async def upload_document(file: UploadFile = File(...), kind: str = Form("resume")):
    if kind not in {"resume", "jd", "supporting"}:
        raise HTTPException(422, "kind must be resume, jd or supporting")
    settings = get_settings()
    data = await file.read()
    if len(data) > settings.max_upload_bytes:
        raise HTTPException(413, f"File exceeds the {settings.upload_max_mb} MB limit.")
    try:
        parsed = documents.extract(file.filename or "upload", data=data)
    except documents.DocumentError as exc:
        raise HTTPException(422, str(exc)) from exc
    stored_path = documents.store_upload(file.filename or "upload", data)
    doc = db.create_document(
        kind=kind, text=parsed["text"], filename=parsed["filename"],
        meta={"source": parsed["kind"], "stored_path": stored_path,
              "warnings": parsed["warnings"],
              "latex_source": parsed.get("latex_source")},
    )
    logger.info("stored %s document %s (%d chars)", kind, doc["id"], doc["chars"])
    return doc


@router.post("/text")
async def create_text_document(payload: TextInput):
    meta: dict = {"source": "text"}
    if payload.format == "latex":
        text, warnings = documents.latex_to_text(payload.text)
        if len(text) < 40:
            raise HTTPException(422, "No readable text found in the LaTeX source.")
        parsed = {"text": text, "warnings": warnings}
        meta = {"source": "latex", "warnings": warnings, "latex_source": payload.text}
    else:
        try:
            parsed = documents.extract(None, text=payload.text)
        except documents.DocumentError as exc:
            raise HTTPException(422, str(exc)) from exc
        meta["warnings"] = parsed["warnings"]
    doc = db.create_document(kind=payload.kind, text=parsed["text"],
                             filename=payload.filename, meta=meta)
    return doc


@router.get("")
def list_documents(kind: str | None = None, limit: int = 50):
    return {"items": db.list_documents(kind=kind, limit=min(limit, 200))}


@router.get("/{document_id}")
def get_document(document_id: str):
    doc = db.get_document(document_id)
    if not doc:
        raise HTTPException(404, "Document not found.")
    return doc


@router.delete("/{document_id}")
def delete_document(document_id: str):
    doc = db.get_document(document_id)
    if not doc:
        raise HTTPException(404, "Document not found.")
    stored = (doc.get("meta") or {}).get("stored_path")
    db.delete_document(document_id)
    if stored:
        documents.delete_stored(stored)
    return {"deleted": True, "id": document_id}
