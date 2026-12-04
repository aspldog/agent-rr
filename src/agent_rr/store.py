"""SQLite persistence for normalized sessions.

Schema is intentionally flat: one row per event with a JSON payload
column. This keeps the door open for future OTLP-aligned columns
without breaking early users.
"""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path

from .models import Event, EventKind, EventStatus, Session

_SCHEMA = """
CREATE TABLE IF NOT EXISTS sessions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    source TEXT,
    created_at REAL DEFAULT (strftime('%s', 'now'))
);
CREATE TABLE IF NOT EXISTS events (
    session_id INTEGER REFERENCES sessions(id),
    seq INTEGER,
    kind TEXT,
    name TEXT,
    status TEXT,
    duration_ms REAL,
    model TEXT,
    input_tokens INTEGER,
    output_tokens INTEGER,
    payload TEXT
);
CREATE INDEX IF NOT EXISTS idx_events_session ON events(session_id, seq);
"""


class TraceStore:
    def __init__(self, path: str | Path):
        self.conn = sqlite3.connect(str(path))
        self.conn.executescript(_SCHEMA)

    def save_session(self, session: Session) -> int:
        cur = self.conn.execute("INSERT INTO sessions (source) VALUES (?)", (session.source,))
        sid = cur.lastrowid
        self.conn.executemany(
            "INSERT INTO events (session_id, seq, kind, name, status, duration_ms,"
            " model, input_tokens, output_tokens, payload) VALUES (?,?,?,?,?,?,?,?,?,?)",
            [
                (
                    sid, e.seq, e.kind.value, e.name, e.status.value,
                    e.duration_ms, e.model, e.input_tokens, e.output_tokens,
                    json.dumps(e.model_dump(), ensure_ascii=False),
                )
                for e in session.events
            ],
        )
        self.conn.commit()
        return sid

    def load_session(self, session_id: int) -> Session:
        rows = self.conn.execute(
            "SELECT source FROM sessions WHERE id = ?", (session_id,)
        ).fetchone()
        if not rows:
            raise KeyError(f"no session with id {session_id}")
        events = []
        for (payload,) in self.conn.execute(
            "SELECT payload FROM events WHERE session_id = ? ORDER BY seq", (session_id,)
        ):
            data = json.loads(payload)
            data["kind"] = EventKind(data["kind"])
            data["status"] = EventStatus(data["status"])
            events.append(Event(**data))
        return Session(source=rows[0], events=events)

    def list_sessions(self) -> list[tuple[int, str, float]]:
        return list(self.conn.execute("SELECT id, source, created_at FROM sessions ORDER BY id DESC"))

    def close(self) -> None:
        self.conn.close()
