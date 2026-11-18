"""The glue between the database and the rules: everything the API does, minus the HTTP.

`app.py` stays thin (parse the request, call a method here, shape the response),
so the behaviour worth testing lives in one place that tests can call directly.
"""
from __future__ import annotations

import json
import secrets
import sqlite3
import uuid
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path
from typing import Any, Callable, Dict, Iterator, List, Optional

from server import db, rules
from server.schemas import EventIn, sanitize_data

STATUS_TEXT = {"invited": "Waiting for agent", "live": "Live", "ended": "Ended"}


class ServiceError(Exception):
    pass


class NotFound(ServiceError):
    pass


class Unauthorized(ServiceError):
    pass


class SessionEnded(ServiceError):
    pass


class Service:
    def __init__(
        self,
        db_path: Path,
        config: rules.RuleConfig,
        signatures_document: Dict[str, Any],
        clock: Callable[[], datetime] = db.utc_now,
    ):
        self.db_path = Path(db_path)
        self.config = config
        self.signatures_document = signatures_document
        self.signatures = rules.parse_signatures(signatures_document)
        self.clock = clock
        db.init_db(self.db_path)

    @contextmanager
    def _conn(self) -> Iterator[sqlite3.Connection]:
        conn = db.connect(self.db_path)
        try:
            yield conn
        finally:
            conn.close()

    # --- Creating, ingesting, ending ----------------------------------------

    def create_session(self, label: Optional[str]) -> Dict[str, Any]:
        session_id, token = str(uuid.uuid4()), secrets.token_urlsafe(24)
        with self._conn() as conn:
            db.create_session(conn, session_id, label, token, db.to_iso(self.clock()))
            row = db.get_session(conn, session_id)
            view = self._view(row, {}, self.clock())
        view["invite_token"] = token  # shown once, to whoever created the session
        return view

    def ingest(self, session_id: str, token: Optional[str], agent_version: str, events: List[EventIn]) -> Dict[str, Any]:
        now = self.clock()
        with self._conn() as conn:
            row = db.get_session(conn, session_id)
            if row is None:
                raise NotFound(session_id)
            if not secrets.compare_digest((token or "").encode("utf-8"), row["invite_token"].encode("utf-8")):
                raise Unauthorized("invalid invite token")
            if row["status"] == "ended":
                raise SessionEnded(session_id)

            prepared = [(db.to_iso(e.occurred_at), e.type, json.dumps(sanitize_data(e.type, e.data))) for e in events]
            os_version = next(
                (sanitize_data(e.type, e.data).get("os_version") for e in events if e.type == "session_started"), None)
            with db.transaction(conn):
                db.insert_events(conn, session_id, prepared, db.to_iso(now))
                db.mark_started(conn, session_id, db.to_iso(now))
                db.update_agent_info(conn, session_id, agent_version, os_version, max(p[0] for p in prepared))
                self._refresh_locked(conn, session_id, now)
            status = db.get_session(conn, session_id)["status"]
        return {"accepted": len(events), "session_status": status}

    def end_session(self, session_id: str) -> Dict[str, Any]:
        now = self.clock()
        with self._conn() as conn:
            if db.get_session(conn, session_id) is None:
                raise NotFound(session_id)
            with db.transaction(conn):
                db.mark_ended(conn, session_id, db.to_iso(now))
                self._refresh_locked(conn, session_id, now)
            return self._view(db.get_session(conn, session_id), db.flag_counts(conn).get(session_id, {}), now)

    # --- Reading ------------------------------------------------------------

    def invite_token_if_waiting(self, session_id: str) -> Optional[str]:
        """The token, but only while the session is still waiting for its agent."""
        with self._conn() as conn:
            row = db.get_session(conn, session_id)
            return row["invite_token"] if row is not None and row["status"] == "invited" else None

    def list_session_views(self) -> List[Dict[str, Any]]:
        now = self.clock()
        with self._conn() as conn:
            self._refresh_live(conn, now)
            counts = db.flag_counts(conn)
            return [self._view(row, counts.get(row["id"], {}), now) for row in db.list_sessions(conn)]

    def flags_view(self, session_id: str) -> Dict[str, Any]:
        now = self.clock()
        with self._conn() as conn:
            row = db.get_session(conn, session_id)
            if row is None:
                raise NotFound(session_id)
            if row["status"] == "live":  # only a live session can change with the passage of time
                with db.transaction(conn):
                    self._refresh_locked(conn, session_id, now)
            flags = db.fetch_flags(conn, session_id)
            session = self._view(db.get_session(conn, session_id), db.flag_counts(conn).get(session_id, {}), now)
        return {
            "session": session,
            "flags": [
                {
                    "id": f["id"], "occurred_at": f["occurred_at"], "type": f["flag_type"], "severity": f["severity"],
                    "title": f["title"], "explanation": f["explanation"], "event_ids": json.loads(f["event_ids"]),
                }
                for f in flags
            ],
        }

    def events_view(self, session_id: str, include_heartbeats: bool = False, limit: int = 500) -> Dict[str, Any]:
        with self._conn() as conn:
            if db.get_session(conn, session_id) is None:
                raise NotFound(session_id)
            rows = db.fetch_recent_events(conn, session_id, include_heartbeats, limit)
        events = []
        for row in rows:
            data = json.loads(row["data"])
            events.append({
                "id": row["id"], "occurred_at": row["occurred_at"], "type": row["type"],
                "summary": rules.describe_event(row["type"], data), "data": data,
            })
        return {"events": events}

    def refresh_live_sessions(self) -> None:
        """Called by the background watcher so a silent agent is noticed even if nobody is looking."""
        with self._conn() as conn:
            self._refresh_live(conn, self.clock())

    # --- Internals ----------------------------------------------------------

    def _refresh_live(self, conn: sqlite3.Connection, now: datetime) -> None:
        for session_id in db.live_session_ids(conn):
            with db.transaction(conn):
                self._refresh_locked(conn, session_id, now)

    def _refresh_locked(self, conn: sqlite3.Connection, session_id: str, now: datetime) -> None:
        """Re-run the rules over the session's events and make the stored flags match. Call inside a transaction."""
        row = db.get_session(conn, session_id)
        if row is None or row["status"] == "invited":
            return
        events = [
            rules.Event(r["id"], db.parse_iso(r["occurred_at"]), r["type"], json.loads(r["data"]))
            for r in db.fetch_events(conn, session_id)
        ]
        ended_at = db.parse_iso(row["ended_at"]) if row["ended_at"] else None
        flags = rules.evaluate(events, self.config, self.signatures, ended_at=ended_at, now=now)
        db.sync_flags(conn, session_id, [
            {
                "flag_key": f.key, "occurred_at": db.to_iso(f.occurred_at), "flag_type": f.flag_type,
                "severity": f.severity, "title": f.title, "explanation": f.explanation,
                "event_ids": list(f.event_ids),
            }
            for f in flags
        ])
        db.set_risk(conn, session_id, rules.risk_level(flags))

    def _view(self, row: sqlite3.Row, counts: Dict[str, int], now: datetime) -> Dict[str, Any]:
        """A session as the dashboard sees it. Never includes the invite token."""
        high, suspicious, info = counts.get("high", 0), counts.get("suspicious", 0), counts.get("info", 0)
        return {
            "id": row["id"],
            "label": row["label"],
            "status": row["status"],
            "status_text": STATUS_TEXT[row["status"]],
            "risk_level": row["risk_level"],
            "risk_text": rules.RISK_TEXT[row["risk_level"]],
            "created_at": row["created_at"],
            "started_at": row["started_at"],
            "ended_at": row["ended_at"],
            "last_event_at": row["last_event_at"],
            "agent_version": row["agent_version"],
            "os_version": row["os_version"],
            "flag_counts": {"high": high, "suspicious": suspicious, "info": info},
            "server_time": db.to_iso(now),
        }
