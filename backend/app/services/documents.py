"""Document ingestion: PDF, DOCX, legacy DOC, LaTeX, TXT/MD + validation."""
from __future__ import annotations

import logging
import re
import shutil
import subprocess
import tempfile
import uuid
from pathlib import Path

from app.config import get_settings

logger = logging.getLogger("app.documents")

ALLOWED = {
    ".pdf": "pdf", ".docx": "docx", ".doc": "doc", ".tex": "latex",
    ".txt": "text", ".md": "text", ".latex": "latex",
}

MAGIC = {
    b"%PDF": "pdf",
    b"PK\x03\x04": "zip",  # docx
    b"\xd0\xcf\x11\xe0": "ole",  # legacy doc
}


class DocumentError(ValueError):
    pass


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------
def extract(filename: str | None, data: bytes | None = None, text: str | None = None) -> dict:
    """Return {text, kind, filename, warnings, latex_source?} for any supported input."""
    settings = get_settings()
    warnings: list[str] = []

    if text is not None:
        cleaned = _clean_text(text)
        if len(cleaned) < 20:
            raise DocumentError("The provided text is too short to analyse (minimum 20 characters).")
        if len(cleaned) > settings.max_text_chars:
            raise DocumentError(f"Text exceeds the {settings.max_text_chars:,} character limit.")
        return {"text": cleaned, "kind": "text", "filename": None, "warnings": warnings}

    if not filename or data is None:
        raise DocumentError("No file or text supplied.")
    if len(data) == 0:
        raise DocumentError("The uploaded file is empty.")
    if len(data) > settings.max_upload_bytes:
        raise DocumentError(f"File exceeds the {settings.upload_max_mb} MB limit.")

    suffix = Path(filename).suffix.lower()
    if suffix not in ALLOWED:
        raise DocumentError(f"Unsupported file type '{suffix or 'unknown'}'. "
                            "Allowed: .pdf, .docx, .doc, .tex, .txt, .md")
    kind = ALLOWED[suffix]

    # Magic-byte sanity check (blocks renamed executables)
    detected = next((kind_name for magic, kind_name in MAGIC.items() if data.startswith(magic)), None)
    if kind == "pdf" and detected != "pdf":
        raise DocumentError("This PDF appears to be corrupted or is not a PDF file.")
    if kind == "docx" and detected != "zip":
        raise DocumentError("This DOCX file is corrupted (not a valid Office archive).")

    if kind == "pdf":
        text_out = _pdf_text(data)
    elif kind == "docx":
        text_out = _docx_text(data)
    elif kind == "doc":
        text_out = _doc_text(data, filename, warnings)
    elif kind == "latex":
        text_out, warnings = _latex_text(data.decode("utf-8", "replace"))
    else:
        text_out = data.decode("utf-8", "replace")

    cleaned = _clean_text(text_out)
    if len(cleaned) < 40:
        raise DocumentError(
            "No usable text could be extracted. If this is a scanned PDF, export it with "
            "an OCR layer or paste the text directly.")
    if len(cleaned) > get_settings().max_text_chars:
        cleaned = cleaned[: settings.max_text_chars] + "\n...[truncated]"
        warnings.append("Document was truncated to the text limit.")

    result = {"text": cleaned, "kind": kind, "filename": _safe_name(filename),
              "warnings": warnings}
    if kind == "latex":
        result["latex_source"] = data.decode("utf-8", "replace")
    return result


def latex_to_text(source: str) -> tuple[str, list[str]]:
    """Public wrapper used when LaTeX is pasted directly (no file upload)."""
    text, warnings = _latex_text(source)
    return _clean_text(text), warnings


def store_upload(filename: str, data: bytes) -> str:
    """Persist the raw upload in the private storage dir; returns absolute path."""
    settings = get_settings()
    settings.ensure_dirs()
    safe = _safe_name(filename)
    target = settings.uploads_dir / f"{uuid.uuid4().hex[:10]}_{safe}"
    target.write_bytes(data)
    return str(target)


def delete_stored(path: str) -> None:
    try:
        p = Path(path)
        if p.is_file() and get_settings().storage_dir in p.resolve().parents:
            p.unlink()
    except OSError as exc:  # pragma: no cover
        logger.warning("could not delete %s: %s", path, exc)


def purge_old_uploads(hours: int | None = None) -> int:
    """Delete uploads older than the retention window (privacy control)."""
    import time
    settings = get_settings()
    limit = (hours if hours is not None else settings.retention_hours) * 3600
    cutoff = time.time() - limit
    removed = 0
    for f in settings.uploads_dir.glob("*"):
        try:
            if f.is_file() and f.stat().st_mtime < cutoff:
                f.unlink()
                removed += 1
        except OSError:
            continue
    return removed


# ---------------------------------------------------------------------------
# Extractors
# ---------------------------------------------------------------------------
def _pdf_text(data: bytes) -> str:
    try:
        import pymupdf  # type: ignore

        doc = pymupdf.open(stream=data, filetype="pdf")
        pages = [page.get_text("text") for page in doc]
        doc.close()
        text = "\n".join(pages)
        if text.strip():
            return text
    except Exception as exc:  # noqa: BLE001
        logger.info("PyMuPDF failed, falling back to pypdf: %s", exc)
    try:
        from pypdf import PdfReader
        import io

        reader = PdfReader(io.BytesIO(data))
        return "\n".join((p.extract_text() or "") for p in reader.pages)
    except Exception as exc:  # noqa: BLE001
        raise DocumentError(f"Could not read the PDF: {exc}") from exc


def _docx_text(data: bytes) -> str:
    try:
        import docx
        import io

        document = docx.Document(io.BytesIO(data))
    except Exception as exc:  # noqa: BLE001
        raise DocumentError(f"Could not read the DOCX file: {exc}") from exc

    parts: list[str] = []
    for para in document.paragraphs:
        if para.text.strip():
            style = (para.style.name or "").lower()
            prefix = ""
            if "heading 1" in style:
                prefix = "# "
            elif "heading 2" in style:
                prefix = "## "
            parts.append(prefix + para.text.strip())
    for table in document.tables:
        for row in table.rows:
            cells = [c.text.strip().replace("\n", " ") for c in row.cells]
            if any(cells):
                parts.append(" | ".join(cells))
    return "\n".join(parts)


def _doc_text(data: bytes, filename: str, warnings: list[str]) -> str:
    """Legacy .doc: convert with LibreOffice when available, else best-effort."""
    soffice = shutil.which("soffice") or shutil.which("libreoffice")
    if soffice:
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp) / _safe_name(filename)
            src.write_bytes(data)
            try:
                subprocess.run(
                    [soffice, "--headless", "--convert-to", "docx", "--outdir", tmp, str(src)],
                    check=True, capture_output=True, timeout=90,
                )
                converted = next(Path(tmp).glob("*.docx"))
                return _docx_text(converted.read_bytes())
            except Exception as exc:  # noqa: BLE001
                warnings.append(f"LibreOffice conversion failed ({exc.__class__.__name__}).")
    # Best effort: pull readable runs out of the OLE stream.
    text = data.decode("latin-1", "ignore")
    chunks = re.findall(r"[\x20-\x7e\r\n\t]{25,}", text)
    joined = "\n".join(c.strip() for c in chunks if len(c.strip()) > 30)
    if len(joined) < 200:
        raise DocumentError(
            "Legacy .doc files need LibreOffice installed for reliable extraction. "
            "Please save the file as .docx or paste the text.")
    warnings.append("Legacy .doc extracted heuristically — verify the text before optimising.")
    return joined


def _latex_text(source: str) -> tuple[str, list[str]]:
    warnings: list[str] = []
    body = source
    # Strip preamble but keep user macros out of the plain-text view.
    if "\\begin{document}" in body:
        body = body.split("\\begin{document}", 1)[1]
    if "\\end{document}" in body:
        body = body.split("\\end{document}", 1)[0]
    body = re.sub(r"(?<!\\)%.*", "", body)

    text = ""
    try:
        from pylatexenc.latex2text import LatexNodes2Text

        text = LatexNodes2Text(math_mode="text").latex_to_text(body)
    except Exception as exc:  # noqa: BLE001
        warnings.append(f"LaTeX text conversion fell back to regex ({exc.__class__.__name__}).")
        text = re.sub(r"\\[a-zA-Z@]+\*?(\[[^\]]*\])?(\{[^{}]*\})?", " ", body)
        text = re.sub(r"[{}]", "", text)
    text = text.replace("\u00a0", " ")
    return text, warnings


def _clean_text(text: str) -> str:
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    text = re.sub(r"[ \t]+\n", "\n", text)
    text = re.sub(r"\n{4,}", "\n\n\n", text)
    text = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", "", text)
    return text.strip()


def _safe_name(filename: str) -> str:
    name = Path(filename).name
    return re.sub(r"[^A-Za-z0-9._-]", "_", name)[:120] or "upload"
