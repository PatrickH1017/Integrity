"""The shapes the agent passes around: event type names and the `Detection` record.

The server keeps its own copy of the event-type list in `server/schemas.py`
(the agent .exe must not depend on server code). `tests/test_contract.py`
fails if the two lists ever drift apart.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Dict

# Event types the agent can send (see "Event format" in the plan).
SESSION_STARTED = "session_started"
HEARTBEAT = "heartbeat"
PROCESS_SEEN = "process_seen"
WINDOW_CAPTURE_EXCLUDED = "window_capture_excluded"
FOREGROUND_CHANGED = "foreground_changed"
PASTE = "paste"
ANSWER_FOCUS = "answer_focus"  # exams only; not produced by the prototype agent yet
AGENT_STOPPED = "agent_stopped"

EVENT_TYPES = (
    SESSION_STARTED, HEARTBEAT, PROCESS_SEEN, WINDOW_CAPTURE_EXCLUDED,
    FOREGROUND_CHANGED, PASTE, ANSWER_FOCUS, AGENT_STOPPED,
)


def utc_now_iso() -> str:
    """Current time as an ISO-8601 UTC string with milliseconds, e.g. 2026-11-17T14:26:41.120Z."""
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


@dataclass(frozen=True)
class Detection:
    """What a detector reports: an event type plus its metadata.

    `urgent=True` means "send this to the server right now instead of waiting for
    the next 2-second batch". Used for the signals a reviewer cares about most.
    """

    type: str
    data: Dict[str, Any] = field(default_factory=dict)
    urgent: bool = False
