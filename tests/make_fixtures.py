"""Generates the recorded event files in tests/fixtures/.

The fixtures are plain JSON in the same shape the agent sends to the server, so
they can be read, edited, and replayed by hand. They are checked in; re-run this
script (python tests/make_fixtures.py) only if you change a scenario. Real sessions
recorded with `agent --record file.jsonl` can be used as fixtures too (see
tests/helpers.py: load_fixture accepts .jsonl).

Scenarios:
  honest_session      15 minutes of ordinary work in VS Code and a browser (must produce NO flags)
  demo_session        the demo script: hidden overlay, then a 1,240-character paste 15 s later
  agent_killed        monitoring stops mid-session and never resumes
  known_app           a known cheating tool's process starts
"""
from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

HERE = Path(__file__).parent / "fixtures"
T0 = datetime(2026, 11, 17, 14, 0, 0, tzinfo=timezone.utc)


def iso(seconds: float) -> str:
    return (T0 + timedelta(seconds=seconds)).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def event(seconds: float, event_type: str, **data) -> dict:
    return {"occurred_at": iso(seconds), "type": event_type, "data": data}


def heartbeats(start: float, end: float) -> list:
    return [event(t, "heartbeat") for t in range(int(start), int(end) + 1, 5)]


def save(name: str, description: str, events: list, now: float, ended_at: float = None) -> None:
    events = sorted(events, key=lambda e: e["occurred_at"])
    document = {
        "description": description,
        "now": iso(now),
        "ended_at": iso(ended_at) if ended_at is not None else None,
        "events": events,
    }
    HERE.mkdir(parents=True, exist_ok=True)
    (HERE / f"{name}.json").write_text(json.dumps(document, indent=1) + "\n", encoding="utf-8")


def main() -> None:
    start = event(0, "session_started", os_version="Windows 10 (10.0.26200)", display_count=1)

    # --- an honest 15-minute session: coding in VS Code, looking things up in a browser
    honest = [start] + heartbeats(0, 900)
    switches = [(20, "Code.exe"), (95, "chrome.exe"), (160, "Code.exe"), (310, "chrome.exe"), (330, "Code.exe"),
                (480, "WindowsTerminal.exe"), (500, "Code.exe"), (640, "explorer.exe"), (650, "Code.exe"),
                (780, "chrome.exe"), (845, "Code.exe")]
    honest += [event(t, "foreground_changed", process_name=name) for t, name in switches]
    honest += [event(t, "paste", process_name="Code.exe", chars=n) for t, n in [(200, 38), (365, 120), (555, 480)]]
    honest.append(event(900, "agent_stopped", reason="user_closed"))
    save("honest_session", "15 minutes of normal work in VS Code and a browser. Must produce no flags.",
         honest, now=905, ended_at=902)

    # --- the demo script
    demo = [start] + heartbeats(0, 90) + [
        event(10, "foreground_changed", process_name="Code.exe"),
        event(41.12, "window_capture_excluded", process_name="overlay.exe", pid=4412, window_id=1312, mode="exclude_from_capture"),
        event(56.2, "paste", process_name="Code.exe", chars=1240),
    ]
    save("demo_session", "Hidden overlay opens, then a 1,240-character paste 15 seconds later.", demo, now=92, ended_at=91)

    # --- agent killed mid-session
    killed = [start] + heartbeats(0, 60) + [event(30, "foreground_changed", process_name="Code.exe")]
    save("agent_killed", "Heartbeats stop at 60 s and never resume; 25 s later it is still silent.", killed, now=85)

    # --- a known cheating tool
    known = [start] + heartbeats(0, 60) + [event(25, "process_seen", process_name="Cluely.exe", pid=9120)]
    save("known_app", "A known cheating tool's process starts 25 seconds in.", known, now=62)


if __name__ == "__main__":
    main()
