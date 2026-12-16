"""Agent tests. Detector logic and the sender run here without touching Windows: real Windows calls are
replaced by small fakes, which is exactly why those calls are injected (see agent/detectors/*)."""
from __future__ import annotations

import json
import time
from pathlib import Path

import pytest

from agent import winapi
from agent.config import AgentConfig, load_signature_names, parse_signature_names
from agent.detectors.focus import ForegroundTracker
from agent.detectors.paste import VK_INSERT, VK_V, PasteShortcutTracker
from agent.detectors.processes import KnownProcessDetector
from agent.detectors.windows import HiddenWindowDetector
from agent.events import Detection
from agent.identity import AppVerifier
from agent.sender import EventSender, HttpTransport, RecordingTransport, SendResult

W = winapi.WindowSnapshot


# --- Hidden-window detector -----------------------------------------------------------

class FakeDesktop:
    def __init__(self, windows):
        self.windows = windows

    def __call__(self):
        return list(self.windows)


def make_detector(desktop, verify=lambda pid, name: None):
    return HiddenWindowDetector(list_windows=desktop, process_name=lambda pid: {10: "overlay.exe", 20: "Code.exe"}.get(pid, "unknown"), verify=verify)


def test_normal_windows_are_not_reported():
    detector = make_detector(FakeDesktop([W(1, 20, winapi.WDA_NONE), W(2, 10, winapi.WDA_NONE)]))
    assert detector.poll() == []


def test_hidden_window_is_reported_once_and_urgently():
    desktop = FakeDesktop([W(1, 20, winapi.WDA_NONE), W(2, 10, winapi.WDA_EXCLUDEFROMCAPTURE)])
    detector = make_detector(desktop)
    first = detector.poll()
    assert [d.type for d in first] == ["window_capture_excluded"]
    # Hidden at the very first look, so it was already open when monitoring began.
    assert first[0].data == {"process_name": "overlay.exe", "pid": 10, "window_id": 2, "mode": "exclude_from_capture", "already_open": 1}
    assert first[0].urgent
    assert detector.poll() == []  # same window, still hidden: not reported again


def test_black_in_capture_mode_is_reported_too():
    detector = make_detector(FakeDesktop([W(5, 10, winapi.WDA_MONITOR)]))
    assert detector.poll()[0].data["mode"] == "black_in_capture"


def test_window_that_goes_away_and_returns_is_reported_again():
    desktop = FakeDesktop([W(2, 10, winapi.WDA_EXCLUDEFROMCAPTURE)])
    detector = make_detector(desktop)
    assert len(detector.poll()) == 1
    desktop.windows = []
    assert detector.poll() == []
    desktop.windows = [W(2, 10, winapi.WDA_EXCLUDEFROMCAPTURE)]
    assert len(detector.poll()) == 1


def test_window_that_turns_hidden_later_is_caught():
    desktop = FakeDesktop([W(2, 10, winapi.WDA_NONE)])
    detector = make_detector(desktop)
    assert detector.poll() == []
    desktop.windows = [W(2, 10, winapi.WDA_EXCLUDEFROMCAPTURE)]
    later = detector.poll()
    assert len(later) == 1
    assert "already_open" not in later[0].data  # it appeared while we were watching, so it genuinely "opened"


def test_recycled_window_handle_owned_by_another_process_is_a_new_report():
    desktop = FakeDesktop([W(2, 10, winapi.WDA_EXCLUDEFROMCAPTURE)])
    detector = make_detector(desktop)
    detector.poll()
    desktop.windows = [W(2, 20, winapi.WDA_EXCLUDEFROMCAPTURE)]  # same handle number, different owner
    assert [d.data["process_name"] for d in detector.poll()] == ["Code.exe"]


@pytest.mark.parametrize("answer, sent", [(True, 1), (False, 0)])
def test_the_answer_to_is_this_app_genuine_is_sent_with_the_window(answer, sent):
    detector = make_detector(FakeDesktop([W(2, 20, winapi.WDA_EXCLUDEFROMCAPTURE)]), verify=lambda pid, name: answer)
    assert detector.poll()[0].data["verified"] == sent


def test_nothing_is_said_about_apps_we_have_no_way_to_check():
    detector = make_detector(FakeDesktop([W(2, 10, winapi.WDA_EXCLUDEFROMCAPTURE)]))
    assert "verified" not in detector.poll()[0].data


# --- Is the app genuine? --------------------------------------------------------------

def verifier(signer, path=r"C:\somewhere\app.exe"):
    return AppVerifier(exe_path=lambda pid: path, signer_of=lambda _path: signer)


@pytest.mark.parametrize("name, signer, expected", [
    ("chrome.exe", "Google LLC", True),
    ("Chrome.EXE", "Google LLC", True),
    ("chrome.exe", "Python Software Foundation", False),   # validly signed, but by the wrong company
    ("chrome.exe", "Microsoft Corporation", False),
    ("chrome.exe", None, False),                           # unsigned, tampered with, or the check failed
    ("powershell.exe", "Microsoft Windows", True),
    ("zoom.exe", "Zoom Communications, Inc.", True),
    ("overlay.exe", "Google LLC", None),                   # not a name we know
])
def test_an_app_is_genuine_only_if_the_right_company_signed_it(name, signer, expected):
    assert verifier(signer)(1234, name) is expected


def test_an_app_whose_file_cannot_be_found_is_not_genuine():
    assert verifier("Google LLC", path=None)(1234, "chrome.exe") is False


def test_no_lookups_happen_for_names_we_do_not_know():
    def fail(_):
        raise AssertionError("should not have looked")
    assert AppVerifier(exe_path=fail, signer_of=fail)(1234, "overlay.exe") is None


# --- Known-process detector -----------------------------------------------------------

def test_known_process_reported_once_per_process_and_case_insensitively():
    running = [(100, "Cluely.exe", 1.0), (101, "Code.exe", 2.0)]
    detector = KnownProcessDetector({"cluely.exe"}, lambda: list(running))
    found = detector.poll()
    assert [(d.type, d.data) for d in found] == [("process_seen", {"process_name": "Cluely.exe", "pid": 100})]
    assert detector.poll() == []
    running.append((102, "CLUELY.EXE", 3.0))  # a second instance
    assert len(detector.poll()) == 1


def test_known_process_that_exits_and_restarts_is_reported_again():
    running = [(100, "cluely.exe", 1.0)]
    detector = KnownProcessDetector({"cluely.exe"}, lambda: list(running))
    detector.poll()
    running.clear()
    detector.poll()
    running.append((100, "cluely.exe", 99.0))  # same pid reused, new creation time
    assert len(detector.poll()) == 1


def test_process_with_no_name_is_ignored():
    assert KnownProcessDetector({"cluely.exe"}, lambda: [(1, None, 0.0)]).poll() == []


# --- Foreground tracker ---------------------------------------------------------------

def test_foreground_tracker_reports_app_changes_only():
    tracker = ForegroundTracker()
    assert tracker.observe("Code.exe").data == {"process_name": "Code.exe"}
    assert tracker.observe("code.exe") is None       # same app
    assert tracker.observe("unknown") is None        # could not identify: say nothing
    assert tracker.observe(None) is None
    assert tracker.observe("chrome.exe") is not None
    assert tracker.observe("Code.exe") is not None   # back again is a change


# --- Paste shortcut recognition (the pure part of the keyboard hook) -------------------

def test_ctrl_v_is_a_paste_once_even_when_the_key_repeats():
    tracker = PasteShortcutTracker()
    assert tracker.on_key(VK_V, True, ctrl=True, shift=False, alt=False) is True
    assert tracker.on_key(VK_V, True, ctrl=True, shift=False, alt=False) is False   # auto-repeat while held
    assert tracker.on_key(VK_V, False, ctrl=False, shift=False, alt=False) is False  # key up
    assert tracker.on_key(VK_V, True, ctrl=True, shift=False, alt=False) is True    # a new press


@pytest.mark.parametrize("vk, ctrl, shift, alt, expected", [
    (VK_V, False, False, False, False),   # typing the letter v
    (VK_V, True, True, False, True),      # Ctrl+Shift+V (paste as plain text)
    (VK_V, True, False, True, False),     # Ctrl+Alt+V is something else
    (VK_INSERT, False, True, False, True),    # Shift+Insert
    (VK_INSERT, True, False, False, False),   # Ctrl+Insert is copy
    (0x43, True, False, False, False),    # Ctrl+C
])
def test_paste_shortcut_table(vk, ctrl, shift, alt, expected):
    assert PasteShortcutTracker().on_key(vk, True, ctrl, shift, alt) is expected


# --- Sender -----------------------------------------------------------------------------

class FakeTransport:
    """Records what would have been sent; `script` is a list of outcomes to return first."""

    def __init__(self, *script):
        self.script = list(script)
        self.batches = []
        self.lock_free = True

    def send(self, events):
        outcome = self.script.pop(0) if self.script else SendResult("sent")
        if outcome.outcome in ("sent", "drop"):
            self.batches.append(list(events))
        return outcome

    def delivered(self):
        return [e for batch in self.batches for e in batch]


def wait_for(condition, timeout=3.0):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if condition():
            return True
        time.sleep(0.01)
    return False


def make_sender(transport, **kwargs):
    kwargs.setdefault("batch_interval", 30)       # long, so only urgent events or stop() can trigger a send
    kwargs.setdefault("heartbeat_interval", 30)
    return EventSender(transport, **kwargs)


def test_urgent_events_are_sent_immediately_not_at_the_next_batch():
    transport = FakeTransport()
    sender = make_sender(transport)
    sender.start()
    try:
        sender.emit(Detection("foreground_changed", {"process_name": "Code.exe"}))            # not urgent: waits
        sender.emit(Detection("window_capture_excluded", {"process_name": "x.exe"}, urgent=True))
        assert wait_for(lambda: any(e["type"] == "window_capture_excluded" for e in transport.delivered()))
    finally:
        sender.stop()
    delivered = [e["type"] for e in transport.delivered()]
    assert delivered.index("foreground_changed") < delivered.index("window_capture_excluded")  # order preserved


def test_events_carry_a_timestamp_and_the_final_event_is_agent_stopped():
    transport = FakeTransport()
    sender = make_sender(transport)
    sender.start()
    sender.emit(Detection("paste", {"process_name": "Code.exe", "chars": 10}))
    sender.stop("user_closed")
    events = transport.delivered()
    assert events[-1] == {"occurred_at": events[-1]["occurred_at"], "type": "agent_stopped", "data": {"reason": "user_closed"}}
    assert all(e["occurred_at"].endswith("Z") for e in events)
    assert events[0]["type"] == "heartbeat"  # a heartbeat goes out right at start-up


def test_heartbeats_keep_flowing_on_their_own():
    transport = FakeTransport()
    sender = make_sender(transport, batch_interval=0.05, heartbeat_interval=0.1)
    sender.start()
    try:
        assert wait_for(lambda: sum(e["type"] == "heartbeat" for e in transport.delivered()) >= 4)
    finally:
        sender.stop()


def test_events_are_kept_and_retried_when_the_server_is_unreachable():
    transport = FakeTransport(SendResult("retry", "down"), SendResult("retry", "down"))
    sender = make_sender(transport)
    sender.start()
    try:
        sender.emit(Detection("paste", {"process_name": "Code.exe", "chars": 700}, urgent=True))
        assert wait_for(lambda: any(e["type"] == "paste" for e in transport.delivered()), timeout=6)
    finally:
        sender.stop()
    assert sender.pending() == 0


def test_server_saying_the_session_ended_stops_the_sender():
    stopped = []
    transport = FakeTransport(SendResult("ended", "over"))
    sender = make_sender(transport, on_stopped=stopped.append)
    sender.start()
    sender.emit(Detection("heartbeat", {}, urgent=True))
    assert wait_for(lambda: stopped == ["ended"])
    sender.stop()
    assert sender.stop_reason == "ended"
    assert not any(e["type"] == "agent_stopped" for e in transport.delivered())  # nobody left to tell


def test_rejected_batches_are_dropped_instead_of_blocking_forever():
    transport = FakeTransport(SendResult("drop", "malformed"))
    sender = make_sender(transport)
    sender.start()
    sender.emit(Detection("paste", {"chars": 1}, urgent=True))
    assert wait_for(lambda: sender.pending() == 0)
    sender.stop()


def test_buffer_is_bounded():
    sender = make_sender(FakeTransport(), max_buffer=5)
    for i in range(20):  # not started: nothing drains the buffer
        sender.emit(Detection("paste", {"chars": i}))
    assert sender.pending() == 5


# --- Transports and configuration ---------------------------------------------------------

def test_http_transport_only_talks_http():
    with pytest.raises(ValueError):
        HttpTransport("file:///etc/passwd", "s", "t", "0.1.0")
    HttpTransport("http://127.0.0.1:8000", "s", "t", "0.1.0")


def test_recording_transport_writes_only_delivered_events(tmp_path):
    path = tmp_path / "rec" / "events.jsonl"
    transport = RecordingTransport(FakeTransport(SendResult("retry", "x")), path)
    event = {"occurred_at": "2026-11-17T14:00:00.000Z", "type": "heartbeat", "data": {}}
    transport.send([event])           # fails: nothing recorded
    assert not path.exists()
    transport.send([event])           # succeeds
    assert [json.loads(line) for line in path.read_text().splitlines()] == [event]


def test_signature_names_are_lowercased_and_the_bundled_list_loads():
    assert parse_signature_names({"tools": [{"process_names": ["Cluely.EXE", " ", 5]}]}) == {"cluely.exe"}
    names, source = load_signature_names(AgentConfig(dry_run=True))
    assert "cluely.exe" in names and source == "bundled copy"


def test_signatures_file_override(tmp_path):
    path = tmp_path / "sigs.json"
    path.write_text(json.dumps({"tools": [{"tool_name": "T", "process_names": ["notepad.exe"]}]}))
    names, source = load_signature_names(AgentConfig(signatures_path=Path(path)))
    assert names == {"notepad.exe"} and str(path) in source
