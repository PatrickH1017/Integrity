"""API and dashboard tests: the real FastAPI app on a temporary SQLite file, with a controllable clock."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient

from server import db, rules
from server.app import SERVER_DIR, create_app
from server.service import Service

START = datetime(2026, 11, 17, 14, 0, 0, tzinfo=timezone.utc)


class FakeClock:
    """The server's idea of 'now', moved by hand so time-based rules can be tested instantly."""

    def __init__(self):
        self.now = START

    def __call__(self):
        return self.now

    def advance(self, seconds):
        self.now += timedelta(seconds=seconds)


@pytest.fixture
def clock():
    return FakeClock()


@pytest.fixture
def client(tmp_path, clock):
    document, _ = rules.load_signatures(SERVER_DIR / "signatures.json")
    service = Service(tmp_path / "test.db", rules.RuleConfig.load(SERVER_DIR / "rules_config.json"), document, clock=clock)
    with TestClient(create_app(service=service, run_watcher=False)) as test_client:
        yield test_client


def stamp(clock, offset=0.0):
    return db.to_iso(clock.now + timedelta(seconds=offset))


def new_session(client, label="Test candidate"):
    response = client.post("/api/sessions", json={"label": label})
    assert response.status_code == 201
    return response.json()


def send(client, session, events, token=None):
    headers = {"X-Invite-Token": token or session["invite_token"]}
    return client.post(f"/api/sessions/{session['id']}/events", headers=headers,
                       json={"agent_version": "0.1.0", "events": events})


def event(clock, kind, offset=0.0, **data):
    return {"occurred_at": stamp(clock, offset), "type": kind, "data": data}


def flags_of(client, session):
    return client.get(f"/api/sessions/{session['id']}/flags").json()


# --- Sessions and tokens --------------------------------------------------------

def test_create_session_returns_token_but_listing_never_does(client):
    session = new_session(client)
    assert session["status"] == "invited" and session["invite_token"]
    listing = client.get("/api/sessions").json()["sessions"]
    assert [s["id"] for s in listing] == [session["id"]]
    assert "invite_token" not in listing[0]


def test_ingest_requires_the_right_token(client, clock):
    session = new_session(client)
    body = [event(clock, "heartbeat")]
    assert send(client, session, body, token="wrong").status_code == 401
    assert client.post(f"/api/sessions/{session['id']}/events",
                       json={"events": body}).status_code == 401           # header missing
    assert send(client, {"id": "no-such-session", "invite_token": "x"}, body).status_code == 404
    assert send(client, session, body).status_code == 200


def test_token_of_one_session_does_not_work_for_another(client, clock):
    a, b = new_session(client, "a"), new_session(client, "b")
    assert send(client, a, [event(clock, "heartbeat")], token=b["invite_token"]).status_code == 401


def test_first_events_make_the_session_live(client, clock):
    session = new_session(client)
    response = send(client, session, [event(clock, "session_started", os_version="Windows 10", display_count=1)])
    assert response.json() == {"accepted": 1, "session_status": "live"}
    view = flags_of(client, session)["session"]
    assert view["status"] == "live" and view["os_version"] == "Windows 10" and view["agent_version"] == "0.1.0"


def test_ended_session_rejects_further_events_with_409(client, clock):
    session = new_session(client)
    send(client, session, [event(clock, "heartbeat")])
    assert client.post(f"/api/sessions/{session['id']}/end").json()["status"] == "ended"
    response = send(client, session, [event(clock, "heartbeat")])
    assert response.status_code == 409 and response.json()["session_status"] == "ended"


def test_end_is_idempotent_and_unknown_session_is_404(client):
    session = new_session(client)
    assert client.post(f"/api/sessions/{session['id']}/end").status_code == 200
    assert client.post(f"/api/sessions/{session['id']}/end").status_code == 200
    assert client.post("/api/sessions/nope/end").status_code == 404
    assert client.get("/api/sessions/nope/flags").status_code == 404


# --- Validation and the metadata-only guarantee -----------------------------------

def test_unknown_event_type_and_empty_batch_are_rejected(client, clock):
    session = new_session(client)
    assert send(client, session, [event(clock, "keystrokes", text="hunter2")]).status_code == 422
    assert send(client, session, []).status_code == 422


def test_only_whitelisted_fields_are_stored(client, clock):
    session = new_session(client)
    send(client, session, [event(clock, "paste", process_name="Code.exe", chars=1240,
                                 text="the pasted secret", clipboard="more secrets", nested={"a": 1})])
    stored = client.get(f"/api/sessions/{session['id']}/events").json()["events"]
    assert stored[0]["data"] == {"process_name": "Code.exe", "chars": 1240}


def test_wrongly_typed_and_oversized_fields_are_dropped_or_truncated(client, clock):
    session = new_session(client)
    send(client, session, [event(clock, "paste", process_name="x" * 5000, chars="1240")])
    data = client.get(f"/api/sessions/{session['id']}/events").json()["events"][0]["data"]
    assert data == {"process_name": "x" * 200}  # chars was a string, not an int: dropped


# --- Flags through the API --------------------------------------------------------

def test_hidden_window_then_paste_becomes_one_high_flag(client, clock):
    session = new_session(client)
    send(client, session, [
        event(clock, "session_started", 0, os_version="Windows 10", display_count=1),
        event(clock, "window_capture_excluded", 1, process_name="overlay.exe", pid=4412, window_id=1312),
        event(clock, "heartbeat", 5),
        event(clock, "heartbeat", 10),
        event(clock, "heartbeat", 15),
        event(clock, "paste", 16, process_name="Code.exe", chars=1240),
        event(clock, "heartbeat", 16),
    ])
    clock.advance(17)
    data = flags_of(client, session)
    assert data["session"]["risk_level"] == "high"
    assert data["session"]["flag_counts"] == {"high": 1, "suspicious": 0, "info": 0}
    assert len(data["flags"]) == 1
    assert "15 seconds later" in data["flags"][0]["explanation"]


def test_known_app_uses_the_servers_signatures(client, clock):
    session = new_session(client)
    send(client, session, [event(clock, "process_seen", 0, process_name="Cluely.exe", pid=7)])
    flags = flags_of(client, session)["flags"]
    assert [f["title"] for f in flags] == ["Known cheating app running: Cluely"]


def test_silent_agent_is_flagged_by_the_clock_alone(client, clock):
    session = new_session(client)
    send(client, session, [event(clock, "heartbeat", 0)])
    clock.advance(10)
    assert flags_of(client, session)["flags"] == []
    clock.advance(10)  # 20 s of silence, no new request needed to notice it
    data = flags_of(client, session)
    assert [f["title"] for f in data["flags"]] == ["Monitoring stopped"]
    assert data["session"]["risk_level"] == "high"


def test_late_delivery_of_buffered_events_clears_a_false_alarm(client, clock):
    """The agent keeps events in memory while offline and sends them later, with their original timestamps."""
    session = new_session(client)
    send(client, session, [event(clock, "heartbeat", 0)])
    clock.advance(20)
    assert len(flags_of(client, session)["flags"]) == 1          # looks like monitoring stopped...
    send(client, session, [event(clock, "heartbeat", t - 20) for t in (5, 10, 15, 20)])  # ...but it was only offline
    assert flags_of(client, session)["flags"] == []


def test_flags_survive_a_resume_and_a_session_end(client, clock):
    session = new_session(client)
    send(client, session, [event(clock, "heartbeat", 0)])
    clock.advance(40)
    send(client, session, [event(clock, "heartbeat", 0)])
    client.post(f"/api/sessions/{session['id']}/end")
    data = flags_of(client, session)
    assert [f["title"] for f in data["flags"]] == ["Monitoring stopped"]
    assert "then it resumed" in data["flags"][0]["explanation"]
    assert data["session"]["status"] == "ended"


def test_events_endpoint_hides_heartbeats_unless_asked(client, clock):
    session = new_session(client)
    send(client, session, [event(clock, "heartbeat", 0), event(clock, "foreground_changed", 1, process_name="Code.exe")])
    url = f"/api/sessions/{session['id']}/events"
    assert [e["type"] for e in client.get(url).json()["events"]] == ["foreground_changed"]
    assert len(client.get(url, params={"heartbeats": "true"}).json()["events"]) == 2
    assert client.get(url).json()["events"][0]["summary"] == "Switched to Code.exe"


def test_signatures_endpoint_serves_the_known_tools(client):
    document = client.get("/api/signatures").json()
    assert any("cluely.exe" in tool["process_names"] for tool in document["tools"])


# --- Dashboard pages ----------------------------------------------------------------

def test_dashboard_pages_render_with_security_headers(client):
    session = new_session(client)
    for path in ("/sessions", f"/sessions/{session['id']}"):
        response = client.get(path)
        assert response.status_code == 200
        assert "default-src 'self'" in response.headers["content-security-policy"]
        assert response.headers["x-content-type-options"] == "nosniff"
    assert client.get("/sessions/does-not-exist").status_code == 404
    assert client.get("/", follow_redirects=False).headers["location"] == "/sessions"
    assert client.get("/static/app.js").status_code == 200


def test_setup_command_with_token_is_shown_only_until_the_agent_connects(client, clock):
    session = new_session(client)
    page = client.get(f"/sessions/{session['id']}").text
    assert f"--session {session['id']} --token {session['invite_token']}" in page
    send(client, session, [event(clock, "heartbeat")])
    assert session["invite_token"] not in client.get(f"/sessions/{session['id']}").text
    assert session["invite_token"] not in client.get("/sessions").text


def test_agent_supplied_text_cannot_inject_html(client, clock):
    session = new_session(client, label="<img src=x onerror=alert(1)>")
    send(client, session, [event(clock, "window_capture_excluded", 0,
                                 process_name="<script>alert(1)</script>", pid=1, window_id=2)])
    for path in ("/sessions", f"/sessions/{session['id']}"):
        html = client.get(path).text
        assert "<script>alert(1)" not in html
        assert "<img src=x" not in html
    assert "\\u003cscript\\u003e" in client.get(f"/sessions/{session['id']}").text  # present, but only as escaped data
