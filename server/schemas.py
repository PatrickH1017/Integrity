"""What the API accepts, and the "metadata only" guarantee.

Besides checking the shape of requests, this file enforces the product's privacy
promise on the server side: for every event type there is a short list of fields
we keep (app names, counts, ids). Anything else an agent sends, even by mistake
or because someone modified it, is dropped before it reaches the database.
"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field, field_validator

# Must match agent/events.py (tests/test_contract.py checks that they do).
EVENT_TYPES = (
    "session_started", "heartbeat", "process_seen", "window_capture_excluded",
    "foreground_changed", "paste", "answer_focus", "agent_stopped",
)

_STR, _INT = "str", "int"

# event type -> {field name: kind}. These are the ONLY fields that are ever stored.
ALLOWED_DATA: Dict[str, Dict[str, str]] = {
    "session_started": {"os_version": _STR, "display_count": _INT},
    "heartbeat": {},
    "process_seen": {"process_name": _STR, "pid": _INT},
    "window_capture_excluded": {"process_name": _STR, "pid": _INT, "window_id": _INT, "mode": _STR, "already_open": _INT, "verified": _INT},
    "foreground_changed": {"process_name": _STR},
    "paste": {"process_name": _STR, "chars": _INT, "question": _STR},
    "answer_focus": {"question": _STR, "page": _STR, "level": _STR},
    "agent_stopped": {"reason": _STR},
}

MAX_TEXT = 200
MAX_INT = 2 ** 63 - 1


def sanitize_data(event_type: str, data: Dict[str, Any]) -> Dict[str, Any]:
    """Keep only the whitelisted fields of the right type; truncate long text."""
    clean: Dict[str, Any] = {}
    for name, kind in ALLOWED_DATA.get(event_type, {}).items():
        value = data.get(name)
        if kind == _STR and isinstance(value, str):
            clean[name] = value[:MAX_TEXT]
        elif kind == _INT and isinstance(value, int) and not isinstance(value, bool) and abs(value) <= MAX_INT:
            clean[name] = value
    return clean


class EventIn(BaseModel):
    occurred_at: datetime
    type: str
    data: Dict[str, Any] = Field(default_factory=dict)

    @field_validator("type")
    @classmethod
    def _known_type(cls, value: str) -> str:
        if value not in EVENT_TYPES:
            raise ValueError(f"unknown event type {value!r}")
        return value

    @field_validator("occurred_at")
    @classmethod
    def _as_utc(cls, value: datetime) -> datetime:
        # A timestamp without a time zone is taken to be UTC.
        return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value.astimezone(timezone.utc)


class EventBatch(BaseModel):
    agent_version: str = Field(default="unknown", max_length=32)
    events: List[EventIn] = Field(min_length=1, max_length=200)


class SessionCreate(BaseModel):
    label: Optional[str] = Field(default=None, max_length=80)

    @field_validator("label")
    @classmethod
    def _tidy(cls, value: Optional[str]) -> Optional[str]:
        value = (value or "").strip()
        return value or None
