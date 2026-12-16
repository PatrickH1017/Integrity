"""Shared test helpers: build events by hand, or load a recorded session from tests/fixtures."""
from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import List, Optional, Tuple

from server import rules

FIXTURES = Path(__file__).parent / "fixtures"
T0 = datetime(2026, 11, 17, 14, 0, 0, tzinfo=timezone.utc)

ALLOWED = frozenset({
    "code.exe", "chrome.exe", "msedge.exe", "firefox.exe", "zoom.exe",
    "explorer.exe", "windowsterminal.exe", "powershell.exe",
})
ALLOWED_TO_HIDE = frozenset({"zoom.exe", "ms-teams.exe"})
CONFIG = rules.RuleConfig(allowed_apps=ALLOWED, allowed_to_hide=ALLOWED_TO_HIDE)
SIGNATURES = [
    rules.Signature("Cluely", "ai_overlay", frozenset({"cluely.exe"})),
    rules.Signature("Notepad (test)", "test", frozenset({"notepad.exe"})),
]


def at(seconds: float) -> datetime:
    return T0 + timedelta(seconds=seconds)


def make_events(*specs: Tuple[float, str, dict]) -> List[rules.Event]:
    """make_events((10, "paste", {"chars": 600}), ...) -> events with ids 1, 2, 3, ... in the order given."""
    return [rules.Event(i, at(seconds), event_type, data) for i, (seconds, event_type, data) in enumerate(specs, start=1)]


def parse_time(text: str) -> datetime:
    return datetime.fromisoformat(text.replace("Z", "+00:00"))


def load_fixture(name: str) -> Tuple[List[rules.Event], Optional[datetime], Optional[datetime]]:
    """Return (events, now, ended_at) from tests/fixtures/<name>.json or .jsonl."""
    json_path, jsonl_path = FIXTURES / f"{name}.json", FIXTURES / f"{name}.jsonl"
    if json_path.exists():
        document = json.loads(json_path.read_text(encoding="utf-8"))
        raw: List[dict] = document["events"]
        now = parse_time(document["now"]) if document.get("now") else None
        ended_at = parse_time(document["ended_at"]) if document.get("ended_at") else None
    else:  # a recording made with `agent --record`: one JSON event per line
        raw = [json.loads(line) for line in jsonl_path.read_text(encoding="utf-8").splitlines() if line.strip()]
        now = parse_time(raw[-1]["occurred_at"]) + timedelta(seconds=1)
        ended_at = None
    events = [rules.Event(i, parse_time(e["occurred_at"]), e["type"], e.get("data", {})) for i, e in enumerate(raw, start=1)]
    return events, now, ended_at


def evaluate_fixture(name: str):
    events, now, ended_at = load_fixture(name)
    return rules.evaluate(events, CONFIG, SIGNATURES, ended_at=ended_at, now=now)
