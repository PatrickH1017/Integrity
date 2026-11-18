"""SQLite storage: three tables (sessions, events, flags), a subset of the full schema in the plan.

Notes for the reviewer:
  * One connection per operation (SQLite connections are cheap), in autocommit
    mode; `transaction()` wraps multi-step changes with BEGIN IMMEDIATE so two
    writers (an incoming request and the background watcher) never interleave.
  * WAL mode lets the dashboard read while the agent's events are being written.
  * Times are stored as ISO-8601 UTC text with milliseconds ("2026-11-17T14:26:41.120Z"),
    which sorts correctly as plain text.
  * Flags are keyed by (session_id, flag_key): the rule engine produces the
    complete, current set of flags for a session, and `sync_flags` makes the table
    match it (insert new, update changed, delete ones the rules no longer produce).
  * Every query uses `?` placeholders, never string formatting, so event data can
    never change the meaning of a query.
"""
from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Iterator, List, Optional, Sequence, Tuple

SCHEMA = """
CREATE TABLE IF NOT EXISTS sessions (
    id            TEXT PRIMARY KEY,
    label         TEXT,
    invite_token  TEXT NOT NULL,
    status        TEXT NOT NULL DEFAULT 'invited' CHECK (status IN ('invited', 'live', 'ended')),
    agent_version TEXT,
    os_version    TEXT,
    created_at    TEXT NOT NULL,
    started_at    TEXT,
    ended_at      TEXT,
    last_event_at TEXT,
    risk_level    TEXT CHECK (risk_level IN ('clean', 'low', 'medium', 'high'))
);

CREATE TABLE IF NOT EXISTS events (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id  TEXT NOT NULL REFERENCES sessions(id) ON DELETE CASCADE,
    occurred_at TEXT NOT NULL,
    type        TEXT NOT NULL,
    data        TEXT NOT NULL DEFAULT '{}',
    received_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_events_session_time ON events (session_id, occurred_at);

CREATE TABLE IF NOT EXISTS flags (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id  TEXT NOT NULL REFERENCES sessions(id) ON DELETE CASCADE,
    flag_key    TEXT NOT NULL,
    occurred_at TEXT NOT NULL,
    flag_type   TEXT NOT NULL,
    severity    TEXT NOT NULL CHECK (severity IN ('info', 'suspicious', 'high')),
    title       TEXT NOT NULL,
    explanation TEXT NOT NULL,
    event_ids   TEXT NOT NULL DEFAULT '[]',
    UNIQUE (session_id, flag_key)
);
"""


# --- Time helpers ------------------------------------------------------------

def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def to_iso(moment: datetime) -> str:
    return moment.astimezone(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def parse_iso(text: str) -> datetime:
    return datetime.fromisoformat(text.replace("Z", "+00:00"))


# --- Connections -------------------------------------------------------------

def connect(path: Path) -> sqlite3.Connection:
    conn = sqlite3.connect(str(path), timeout=10, isolation_level=None, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA journal_mode = WAL")
    return conn


def init_db(path: Path) -> None:
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    conn = connect(path)
    try:
        conn.executescript(SCHEMA)
    finally:
        conn.close()


@contextmanager
def transaction(conn: sqlite3.Connection) -> Iterator[None]:
    conn.execute("BEGIN IMMEDIATE")
    try:
        yield
    except BaseException:
        conn.execute("ROLLBACK")
        raise
    else:
        conn.execute("COMMIT")


# --- Sessions ----------------------------------------------------------------

def create_session(conn: sqlite3.Connection, session_id: str, label: Optional[str], token: str, created_at: str) -> None:
    conn.execute(
        "INSERT INTO sessions (id, label, invite_token, created_at) VALUES (?, ?, ?, ?)",
        (session_id, label, token, created_at),
    )


def get_session(conn: sqlite3.Connection, session_id: str) -> Optional[sqlite3.Row]:
    return conn.execute("SELECT * FROM sessions WHERE id = ?", (session_id,)).fetchone()


def list_sessions(conn: sqlite3.Connection) -> List[sqlite3.Row]:
    return conn.execute("SELECT * FROM sessions ORDER BY created_at DESC, rowid DESC").fetchall()


def live_session_ids(conn: sqlite3.Connection) -> List[str]:
    return [r["id"] for r in conn.execute("SELECT id FROM sessions WHERE status = 'live'")]


def mark_started(conn: sqlite3.Connection, session_id: str, started_at: str) -> None:
    conn.execute(
        "UPDATE sessions SET status = 'live', started_at = ? WHERE id = ? AND status = 'invited'",
        (started_at, session_id),
    )


def update_agent_info(conn: sqlite3.Connection, session_id: str, agent_version: str,
                      os_version: Optional[str], last_event_at: str) -> None:
    conn.execute(
        """UPDATE sessions SET agent_version = ?, os_version = COALESCE(?, os_version),
                               last_event_at = MAX(COALESCE(last_event_at, ''), ?)
           WHERE id = ?""",
        (agent_version, os_version, last_event_at, session_id),
    )


def mark_ended(conn: sqlite3.Connection, session_id: str, ended_at: str) -> None:
    conn.execute(
        "UPDATE sessions SET status = 'ended', ended_at = ? WHERE id = ? AND status != 'ended'",
        (ended_at, session_id),
    )


def set_risk(conn: sqlite3.Connection, session_id: str, level: Optional[str]) -> None:
    conn.execute("UPDATE sessions SET risk_level = ? WHERE id = ?", (level, session_id))


# --- Events ------------------------------------------------------------------

def insert_events(conn: sqlite3.Connection, session_id: str, rows: Sequence[Tuple[str, str, str]], received_at: str) -> None:
    """rows: (occurred_at ISO text, event type, data as JSON text)."""
    conn.executemany(
        "INSERT INTO events (session_id, occurred_at, type, data, received_at) VALUES (?, ?, ?, ?, ?)",
        [(session_id, occurred_at, event_type, data, received_at) for occurred_at, event_type, data in rows],
    )


def fetch_events(conn: sqlite3.Connection, session_id: str) -> List[sqlite3.Row]:
    return conn.execute(
        "SELECT id, occurred_at, type, data FROM events WHERE session_id = ? ORDER BY occurred_at, id",
        (session_id,),
    ).fetchall()


def fetch_recent_events(conn: sqlite3.Connection, session_id: str, include_heartbeats: bool, limit: int) -> List[sqlite3.Row]:
    rows = conn.execute(
        "SELECT id, occurred_at, type, data FROM events "
        "WHERE session_id = ? AND (? OR type != 'heartbeat') "
        "ORDER BY occurred_at DESC, id DESC LIMIT ?",
        (session_id, 1 if include_heartbeats else 0, limit),
    ).fetchall()
    return list(reversed(rows))


# --- Flags -------------------------------------------------------------------

def sync_flags(conn: sqlite3.Connection, session_id: str, flags: Sequence[Dict[str, Any]]) -> None:
    """Make the flags table match `flags` exactly (call inside a transaction)."""
    existing = {
        r["flag_key"]: r
        for r in conn.execute("SELECT * FROM flags WHERE session_id = ?", (session_id,))
    }
    wanted = set()
    for flag in flags:
        wanted.add(flag["flag_key"])
        event_ids = json.dumps(flag["event_ids"])
        row = existing.get(flag["flag_key"])
        if row is None:
            conn.execute(
                """INSERT INTO flags (session_id, flag_key, occurred_at, flag_type, severity, title, explanation, event_ids)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
                (session_id, flag["flag_key"], flag["occurred_at"], flag["flag_type"], flag["severity"],
                 flag["title"], flag["explanation"], event_ids),
            )
        elif (row["occurred_at"], row["severity"], row["title"], row["explanation"], row["event_ids"]) != (
                flag["occurred_at"], flag["severity"], flag["title"], flag["explanation"], event_ids):
            conn.execute(
                """UPDATE flags SET occurred_at = ?, severity = ?, title = ?, explanation = ?, event_ids = ?
                   WHERE id = ?""",
                (flag["occurred_at"], flag["severity"], flag["title"], flag["explanation"], event_ids, row["id"]),
            )
    for key, row in existing.items():
        if key not in wanted:
            conn.execute("DELETE FROM flags WHERE id = ?", (row["id"],))


def fetch_flags(conn: sqlite3.Connection, session_id: str) -> List[sqlite3.Row]:
    return conn.execute(
        "SELECT * FROM flags WHERE session_id = ? ORDER BY occurred_at, id", (session_id,)
    ).fetchall()


def flag_counts(conn: sqlite3.Connection) -> Dict[str, Dict[str, int]]:
    """{session_id: {'high': n, 'suspicious': n, 'info': n}} for every session that has flags."""
    counts: Dict[str, Dict[str, int]] = {}
    for row in conn.execute("SELECT session_id, severity, COUNT(*) AS n FROM flags GROUP BY session_id, severity"):
        counts.setdefault(row["session_id"], {})[row["severity"]] = row["n"]
    return counts
