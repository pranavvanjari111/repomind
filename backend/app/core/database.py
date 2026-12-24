"""SQLite storage. One short-lived connection per operation, so it is safe to use from any thread."""
import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

from app.core.config import get_settings

SCHEMA = """
CREATE TABLE IF NOT EXISTS projects (
    id TEXT PRIMARY KEY, project_name TEXT NOT NULL, original_filename TEXT NOT NULL,
    uploaded_at TEXT NOT NULL, fingerprint TEXT NOT NULL,
    skipped TEXT NOT NULL              -- JSON: entries left out of the ZIP and why
);
CREATE TABLE IF NOT EXISTS analysis_runs (
    id TEXT PRIMARY KEY, project_id TEXT NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
    status TEXT NOT NULL, stages TEXT NOT NULL, error TEXT, model TEXT NOT NULL,
    started_at TEXT NOT NULL, completed_at TEXT,
    result TEXT                        -- JSON: scan, architecture and coverage
);
CREATE TABLE IF NOT EXISTS findings (
    id TEXT PRIMARY KEY, analysis_id TEXT NOT NULL REFERENCES analysis_runs(id) ON DELETE CASCADE,
    position INTEGER NOT NULL, data TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS recommendations (
    id TEXT PRIMARY KEY, analysis_id TEXT NOT NULL REFERENCES analysis_runs(id) ON DELETE CASCADE,
    position INTEGER NOT NULL, data TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS code_suggestions (
    finding_id TEXT PRIMARY KEY REFERENCES findings(id) ON DELETE CASCADE, data TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS chat_messages (
    id INTEGER PRIMARY KEY AUTOINCREMENT, project_id TEXT NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
    data TEXT NOT NULL                 -- JSON: one question or answer
);
CREATE INDEX IF NOT EXISTS chat_by_project ON chat_messages(project_id, id);
CREATE INDEX IF NOT EXISTS runs_by_project ON analysis_runs(project_id, started_at);
CREATE INDEX IF NOT EXISTS findings_by_run ON findings(analysis_id, position);
CREATE INDEX IF NOT EXISTS recommendations_by_run ON recommendations(analysis_id, position);
"""


def now() -> str:
    return datetime.now(timezone.utc).isoformat()


@contextmanager
def connect():
    root = Path(get_settings().data_dir)
    root.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(root / "repomind.db", timeout=15)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    try:
        with conn:                     # commits, or rolls back on an exception
            yield conn
    finally:
        conn.close()


def init_db() -> None:
    with connect() as c:
        c.execute("PRAGMA journal_mode = WAL")
        c.executescript(SCHEMA)


def dumps(value) -> str:
    return json.dumps(value, ensure_ascii=False)