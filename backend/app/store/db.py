"""SQLite persistence layer (stdlib sqlite3, WAL, thread-safe helpers)."""
from __future__ import annotations

import json
import sqlite3
import threading
import time
import uuid
from contextlib import contextmanager
from typing import Any, Iterable

from app.config import get_settings

_lock = threading.RLock()

SCHEMA = """
CREATE TABLE IF NOT EXISTS documents (
    id TEXT PRIMARY KEY,
    kind TEXT NOT NULL,
    filename TEXT,
    text TEXT NOT NULL,
    meta TEXT NOT NULL DEFAULT '{}',
    created_at REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS projects (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    jd_document_id TEXT,
    resume_document_id TEXT,
    supporting_ids TEXT NOT NULL DEFAULT '[]',
    analysis TEXT NOT NULL DEFAULT '{}',
    created_at REAL NOT NULL,
    updated_at REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS versions (
    id TEXT PRIMARY KEY,
    project_id TEXT NOT NULL,
    label TEXT NOT NULL,
    role_family TEXT,
    template TEXT NOT NULL,
    layout TEXT NOT NULL DEFAULT '{}',
    content TEXT NOT NULL DEFAULT '{}',
    source TEXT NOT NULL DEFAULT '{}',
    jd TEXT NOT NULL DEFAULT '{}',
    scores TEXT NOT NULL DEFAULT '{}',
    changes TEXT NOT NULL DEFAULT '[]',
    history TEXT NOT NULL DEFAULT '[]',
    latex TEXT NOT NULL DEFAULT '',
    created_at REAL NOT NULL,
    updated_at REAL NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_versions_project ON versions(project_id);
CREATE TABLE IF NOT EXISTS jobs (
    id TEXT PRIMARY KEY,
    kind TEXT NOT NULL,
    status TEXT NOT NULL,
    stage TEXT NOT NULL DEFAULT '',
    progress REAL NOT NULL DEFAULT 0,
    stages TEXT NOT NULL DEFAULT '[]',
    result TEXT,
    error TEXT,
    created_at REAL NOT NULL,
    updated_at REAL NOT NULL
);
"""


def new_id(prefix: str) -> str:
    return f"{prefix}_{uuid.uuid4().hex[:16]}"


@contextmanager
def connect():
    settings = get_settings()
    settings.ensure_dirs()
    conn = sqlite3.connect(settings.db_path, timeout=30, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA foreign_keys=ON")
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db() -> None:
    with _lock, connect() as conn:
        conn.executescript(SCHEMA)
        cols = {r["name"] for r in conn.execute("PRAGMA table_info(projects)")}
        if "analysis" not in cols:  # additive migration for existing databases
            conn.execute("ALTER TABLE projects ADD COLUMN analysis TEXT NOT NULL DEFAULT '{}'")


def _row_to_dict(row: sqlite3.Row, json_fields: Iterable[str] = ()) -> dict[str, Any]:
    d = dict(row)
    for f in json_fields:
        if f in d and d[f] is not None:
            try:
                d[f] = json.loads(d[f])
            except json.JSONDecodeError:
                d[f] = {} if f in {"meta", "layout", "content", "jd", "scores"} else []
    return d


# --------------------------------------------------------------------------
# Documents
# --------------------------------------------------------------------------
def create_document(kind: str, text: str, filename: str | None = None,
                    meta: dict | None = None) -> dict:
    doc_id = new_id("doc")
    now = time.time()
    with _lock, connect() as conn:
        conn.execute(
            "INSERT INTO documents (id, kind, filename, text, meta, created_at) VALUES (?,?,?,?,?,?)",
            (doc_id, kind, filename, text, json.dumps(meta or {}), now),
        )
    return {"id": doc_id, "kind": kind, "filename": filename, "text": text,
            "chars": len(text), "meta": meta or {}, "created_at": now}


def get_document(doc_id: str) -> dict | None:
    with connect() as conn:
        row = conn.execute("SELECT * FROM documents WHERE id=?", (doc_id,)).fetchone()
    return _row_to_dict(row, ["meta"]) if row else None


def list_documents(kind: str | None = None, limit: int = 50) -> list[dict]:
    q = "SELECT id, kind, filename, chars_len, created_at, meta FROM (SELECT *, length(text) AS chars_len FROM documents)"
    params: list[Any] = []
    if kind:
        q += " WHERE kind=?"
        params.append(kind)
    q += " ORDER BY created_at DESC LIMIT ?"
    params.append(limit)
    with connect() as conn:
        rows = conn.execute(q, params).fetchall()
    return [_row_to_dict(r, ["meta"]) for r in rows]


def delete_document(doc_id: str) -> bool:
    with _lock, connect() as conn:
        cur = conn.execute("DELETE FROM documents WHERE id=?", (doc_id,))
    return cur.rowcount > 0


# --------------------------------------------------------------------------
# Projects
# --------------------------------------------------------------------------
def create_project(name: str, resume_document_id: str | None, jd_document_id: str | None,
                   supporting_ids: list[str] | None = None) -> dict:
    pid = new_id("prj")
    now = time.time()
    with _lock, connect() as conn:
        conn.execute(
            "INSERT INTO projects (id, name, jd_document_id, resume_document_id, supporting_ids, created_at, updated_at)"
            " VALUES (?,?,?,?,?,?,?)",
            (pid, name, jd_document_id, resume_document_id,
             json.dumps(supporting_ids or []), now, now),
        )
    return get_project(pid)  # type: ignore[return-value]


def get_project(pid: str) -> dict | None:
    with connect() as conn:
        row = conn.execute("SELECT * FROM projects WHERE id=?", (pid,)).fetchone()
    return _row_to_dict(row, ["supporting_ids", "analysis"]) if row else None


def list_projects(limit: int = 50) -> list[dict]:
    with connect() as conn:
        rows = conn.execute(
            "SELECT p.*, (SELECT COUNT(*) FROM versions v WHERE v.project_id=p.id) AS version_count"
            " FROM projects p ORDER BY p.updated_at DESC LIMIT ?", (limit,)).fetchall()
    return [_row_to_dict(r, ["supporting_ids", "analysis"]) for r in rows]


def touch_project(pid: str, **fields) -> None:
    sets, vals = ["updated_at=?"], [time.time()]
    for k, v in fields.items():
        sets.append(f"{k}=?")
        vals.append(json.dumps(v) if isinstance(v, (list, dict)) else v)
    vals.append(pid)
    with _lock, connect() as conn:
        conn.execute(f"UPDATE projects SET {', '.join(sets)} WHERE id=?", vals)


def document_referenced(doc_id: str, exclude_project: str | None = None) -> bool:
    """True if any project (other than the one being deleted) still uses this document."""
    with connect() as conn:
        rows = conn.execute(
            "SELECT id, resume_document_id, jd_document_id, supporting_ids FROM projects").fetchall()
    for r in rows:
        if exclude_project and r["id"] == exclude_project:
            continue
        ids = {r["resume_document_id"], r["jd_document_id"]}
        try:
            ids.update(json.loads(r["supporting_ids"] or "[]"))
        except json.JSONDecodeError:
            pass
        if doc_id in ids:
            return True
    return False


def delete_project(pid: str) -> bool:
    with _lock, connect() as conn:
        conn.execute("DELETE FROM versions WHERE project_id=?", (pid,))
        cur = conn.execute("DELETE FROM projects WHERE id=?", (pid,))
    return cur.rowcount > 0


# --------------------------------------------------------------------------
# Versions
# --------------------------------------------------------------------------
VERSION_JSON = ["layout", "content", "source", "jd", "scores", "changes", "history"]


def create_version(project_id: str, label: str, template: str, layout: dict,
                   content: dict, jd: dict, scores: dict, changes: list,
                   latex: str = "", role_family: str | None = None,
                   source: dict | None = None) -> dict:
    vid = new_id("ver")
    now = time.time()
    with _lock, connect() as conn:
        conn.execute(
            "INSERT INTO versions (id, project_id, label, role_family, template, layout, content, source,"
            " jd, scores, changes, history, latex, created_at, updated_at)"
            " VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (vid, project_id, label, role_family, template, json.dumps(layout),
             json.dumps(content), json.dumps(source or {}), json.dumps(jd), json.dumps(scores),
             json.dumps(changes), json.dumps([]), latex, now, now),
        )
    return get_version(vid)  # type: ignore[return-value]


def get_version(vid: str) -> dict | None:
    with connect() as conn:
        row = conn.execute("SELECT * FROM versions WHERE id=?", (vid,)).fetchone()
    return _row_to_dict(row, VERSION_JSON) if row else None


def list_versions(project_id: str) -> list[dict]:
    with connect() as conn:
        rows = conn.execute(
            "SELECT id, project_id, label, role_family, template, scores, created_at, updated_at"
            " FROM versions WHERE project_id=? ORDER BY created_at DESC", (project_id,)).fetchall()
    return [_row_to_dict(r, ["scores"]) for r in rows]


def update_version(vid: str, *, layout: dict | None = None, content: dict | None = None,
                   jd: dict | None = None, scores: dict | None = None,
                   source: dict | None = None,
                   changes: list | None = None, latex: str | None = None,
                   label: str | None = None, template: str | None = None,
                   history_append: dict | None = None) -> dict | None:
    sets, vals = ["updated_at=?"], [time.time()]
    for col, val in (("layout", layout), ("content", content), ("source", source),
                     ("jd", jd), ("scores", scores), ("changes", changes)):
        if val is not None:
            sets.append(f"{col}=?")
            vals.append(json.dumps(val))
    for col, val in (("latex", latex), ("label", label), ("template", template)):
        if val is not None:
            sets.append(f"{col}=?")
            vals.append(val)
    if history_append is not None:
        with connect() as conn:
            row = conn.execute("SELECT history FROM versions WHERE id=?", (vid,)).fetchone()
        hist = json.loads(row["history"]) if row else []
        hist.append(history_append)
        sets.append("history=?")
        vals.append(json.dumps(hist[-40:]))
    vals.append(vid)
    with _lock, connect() as conn:
        conn.execute(f"UPDATE versions SET {', '.join(sets)} WHERE id=?", vals)
    return get_version(vid)


def delete_version(vid: str) -> bool:
    with _lock, connect() as conn:
        cur = conn.execute("DELETE FROM versions WHERE id=?", (vid,))
    return cur.rowcount > 0


# --------------------------------------------------------------------------
# Jobs
# --------------------------------------------------------------------------
def fail_stale_jobs(reason: str = "Interrupted by server restart") -> int:
    """Background tasks do not survive a restart; mark them failed instead of
    leaving the UI polling a job that will never progress."""
    with _lock, connect() as conn:
        cur = conn.execute(
            "UPDATE jobs SET status='failed', stage='Failed', error=?, updated_at=?"
            " WHERE status IN ('queued','running')", (reason, time.time()))
    return cur.rowcount
def create_job(kind: str, stages: list[dict]) -> dict:
    jid = new_id("job")
    now = time.time()
    with _lock, connect() as conn:
        conn.execute(
            "INSERT INTO jobs (id, kind, status, stage, progress, stages, created_at, updated_at)"
            " VALUES (?,?,?,?,?,?,?,?)",
            (jid, kind, "queued", "queued", 0.0, json.dumps(stages), now, now),
        )
    return get_job(jid)  # type: ignore[return-value]


def update_job(jid: str, **fields) -> None:
    sets, vals = ["updated_at=?"], [time.time()]
    for k, v in fields.items():
        sets.append(f"{k}=?")
        vals.append(json.dumps(v) if isinstance(v, (list, dict)) else v)
    vals.append(jid)
    with _lock, connect() as conn:
        conn.execute(f"UPDATE jobs SET {', '.join(sets)} WHERE id=?", vals)


def get_job(jid: str) -> dict | None:
    with connect() as conn:
        row = conn.execute("SELECT * FROM jobs WHERE id=?", (jid,)).fetchone()
        if row:
            # prune jobs older than 24h opportunistically
            conn.execute("DELETE FROM jobs WHERE created_at < ?", (time.time() - 86400,))
    return _row_to_dict(row, ["stages", "result"]) if row else None
