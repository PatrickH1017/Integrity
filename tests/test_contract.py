"""The agent and the server are separate programs that must agree on the event format.
These tests fail if they drift apart."""
from __future__ import annotations

from agent import events as agent_events
from agent import winapi
from agent.detectors.focus import ForegroundTracker
from agent.detectors.processes import KnownProcessDetector
from agent.detectors.windows import HiddenWindowDetector
from agent.events import Detection
from server import schemas


def test_agent_and_server_agree_on_event_types():
    assert set(agent_events.EVENT_TYPES) == set(schemas.EVENT_TYPES)


def test_everything_the_agent_sends_survives_the_servers_whitelist():
    samples = [
        Detection(agent_events.SESSION_STARTED, {"os_version": "Windows 10 (10.0.26200)", "display_count": 2}),
        Detection(agent_events.HEARTBEAT, {}),
        Detection(agent_events.PASTE, {"process_name": "Code.exe", "chars": 1240}),
        Detection(agent_events.AGENT_STOPPED, {"reason": "user_closed"}),
        ForegroundTracker().observe("Code.exe"),
        *HiddenWindowDetector(lambda: [winapi.WindowSnapshot(1, 2, winapi.WDA_EXCLUDEFROMCAPTURE)], lambda pid: "x.exe",
                              lambda pid, name: None).poll(),
        *HiddenWindowDetector(lambda: [winapi.WindowSnapshot(1, 2, winapi.WDA_EXCLUDEFROMCAPTURE)], lambda pid: "chrome.exe",
                              lambda pid, name: False).poll(),
        *KnownProcessDetector({"cluely.exe"}, lambda: [(5, "Cluely.exe", 0.0)]).poll(),
    ]
    assert len(samples) == 8
    for detection in samples:
        assert detection.type in schemas.EVENT_TYPES
        kept = schemas.sanitize_data(detection.type, detection.data)
        assert kept == detection.data, f"{detection.type}: the server would drop {set(detection.data) - set(kept)}"


def test_sanitizer_drops_everything_not_on_the_list():
    assert schemas.sanitize_data("heartbeat", {"anything": "at all"}) == {}
    assert schemas.sanitize_data("paste", {"chars": 5, "text": "secret"}) == {"chars": 5}
    assert schemas.sanitize_data("not_a_type", {"chars": 5}) == {}
    assert schemas.sanitize_data("paste", {"chars": True}) == {}  # a bool is not a count
