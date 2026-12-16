"""End-to-end check of the demo prototype's success criteria, using the real server, agent and test overlay.

    python tools/e2e_check.py            # about 2 minutes
    python tools/e2e_check.py --runs 3   # quicker smoke test

It starts the backend on a private port with a throw-away database, then:
  1. hidden window flagged within 2 s, N out of N times
  2. a visible (not hidden) window is NOT flagged
  3. an overlay renamed to chrome.exe is still flagged, as an app that isn't what it says it is
  4. hidden window + paste arrive as ONE flag, with the paste timing in it
  5. force-killing the agent produces a "Monitoring stopped" flag
  6. the reviewer ending the session makes the agent shut itself down

Not covered here (do these by hand, see the README): the overlay really is absent from a Zoom/Teams screen
share, the dashboard visibly updates by itself, and a 15-minute honest session shows zero flags.
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any, Callable, List, Optional, Tuple

ROOT = Path(__file__).resolve().parent.parent
PORT = 8765
BASE = f"http://127.0.0.1:{PORT}"
AGENT_EXE: Optional[Path] = None  # set by --agent-exe
results: List[Tuple[str, bool, str]] = []


def http(method: str, path: str, body: Optional[dict] = None) -> Any:
    data = json.dumps(body).encode() if body is not None else None
    request = urllib.request.Request(BASE + path, data=data, method=method, headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(request, timeout=5) as response:
        return json.load(response)


def wait_until(check: Callable[[], Any], timeout: float, interval: float = 0.05) -> Any:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        value = check()
        if value:
            return value
        time.sleep(interval)
    return None


def record(name: str, ok: bool, detail: str) -> None:
    results.append((name, ok, detail))
    print(f"  [{'PASS' if ok else 'FAIL'}] {name}: {detail}", flush=True)


def flags_of(session_id: str) -> dict:
    return http("GET", f"/api/sessions/{session_id}/flags")


def start_agent(session: dict) -> subprocess.Popen:
    program = [str(AGENT_EXE)] if AGENT_EXE else [sys.executable, "-m", "agent.main"]
    return subprocess.Popen(
        [*program, "--server", BASE, "--session", session["id"], "--token", session["invite_token"]],
        cwd=ROOT, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        creationflags=subprocess.CREATE_NEW_PROCESS_GROUP,
    )


def kill_tree(process: subprocess.Popen) -> None:
    """Force-kill a process and its children. (A PyInstaller .exe is a launcher plus the real program.)"""
    if process.poll() is None:
        subprocess.run(["taskkill", "/F", "/T", "/PID", str(process.pid)], capture_output=True)


def start_overlay(*args: str) -> subprocess.Popen:
    return subprocess.Popen([sys.executable, str(ROOT / "tools" / "test_overlay.py"), *args], stdout=subprocess.PIPE, text=True)


def overlay_visible_time(overlay: subprocess.Popen) -> float:
    for line in overlay.stdout:  # the overlay prints OVERLAY_VISIBLE t=<epoch seconds> once it is on screen
        if line.startswith("OVERLAY_VISIBLE"):
            return float(line.split("t=")[1].split()[0])
    raise RuntimeError("overlay exited before showing its window")


def new_live_session(label: str) -> Tuple[dict, subprocess.Popen]:
    session = http("POST", "/api/sessions", {"label": label})
    agent = start_agent(session)
    if not wait_until(lambda: flags_of(session["id"])["session"]["status"] == "live", 15):
        raise RuntimeError("agent never connected")
    return session, agent


def stop(process: subprocess.Popen) -> None:
    kill_tree(process)
    process.wait(timeout=10)


def check_hidden_window_latency(runs: int) -> None:
    session, agent = new_live_session("e2e latency")
    latencies = []
    try:
        for i in range(1, runs + 1):
            overlay = start_overlay("--duration", "4")
            shown = overlay_visible_time(overlay)
            seen = wait_until(lambda: sum(f["type"] == "hidden_window" for f in flags_of(session["id"])["flags"]) >= i, 6)
            latencies.append(time.time() - shown if seen else None)
            overlay.wait(timeout=10)
            time.sleep(1.5)  # let the previous overlay's window disappear before the next run
    finally:
        stop(agent)
    ok = all(l is not None and l <= 2.0 for l in latencies)
    shown = ", ".join("missed" if l is None else f"{l:.2f}s" for l in latencies)
    record(f"hidden window flagged within 2 s, {runs}/{runs} times", ok, shown)


def check_visible_window_is_not_flagged() -> None:
    session, agent = new_live_session("e2e control")
    try:
        overlay = start_overlay("--visible", "--duration", "4")
        overlay_visible_time(overlay)
        overlay.wait(timeout=10)
        time.sleep(2)
        titles = [f["title"] for f in flags_of(session["id"])["flags"]]
        record("a normal (visible) window is not flagged", not any("hidden" in t for t in titles), f"flags: {titles or 'none'}")
    finally:
        stop(agent)


def check_renamed_overlay_is_flagged() -> None:
    session, agent = new_live_session("e2e renamed")
    try:
        time.sleep(2)  # past the agent's first look, so the window counts as newly opened
        overlay = start_overlay("--as", "chrome.exe", "--duration", "7")
        overlay_visible_time(overlay)
        flag = wait_until(lambda: next((f for f in flags_of(session["id"])["flags"]
                                        if "calling itself chrome.exe" in f["title"]), None), 10)
        overlay.wait(timeout=15)
        record("an overlay renamed to chrome.exe is still flagged", bool(flag),
               flag["title"] if flag else f"flags: {[f['title'] for f in flags_of(session['id'])['flags']] or 'none'}")
    finally:
        stop(agent)


def check_hidden_window_plus_paste() -> None:
    session, agent = new_live_session("e2e paste")
    try:
        overlay = start_overlay("--auto-paste", "2", "--duration", "7")
        overlay_visible_time(overlay)
        flag = wait_until(lambda: next((f for f in flags_of(session["id"])["flags"] if "paste" in f["title"]), None), 12)
        overlay.wait(timeout=10)
        flags = flags_of(session["id"])["flags"]
        one = len([f for f in flags if f["type"] in ("hidden_window", "large_paste")]) == 1
        record("hidden window + paste appear as ONE flag with the timing", bool(flag) and one,
               flag["explanation"].split("It was followed")[-1].strip() if flag else f"no combined flag; flags: {[f['title'] for f in flags]}")
    finally:
        stop(agent)


def check_killed_agent() -> None:
    session, agent = new_live_session("e2e killed")
    time.sleep(6)  # a few heartbeats first
    killed_at = time.time()
    kill_tree(agent)
    flag = wait_until(lambda: next((f for f in flags_of(session["id"])["flags"] if f["type"] == "monitoring_stopped"), None), 30)
    took = time.time() - killed_at
    stop(agent)
    risk = flags_of(session["id"])["session"]["risk_level"]
    record("killing the agent produces a 'Monitoring stopped' flag", bool(flag) and risk == "high",
           f"flag after {took:.1f} s (rule: 15 s of silence), risk {risk}")


def check_session_end_stops_agent() -> None:
    session, agent = new_live_session("e2e end")
    http("POST", f"/api/sessions/{session['id']}/end")
    exited = wait_until(lambda: agent.poll() is not None, 15)
    code = agent.poll()
    stop(agent)
    flags = flags_of(session["id"])["flags"]
    false_alarm = any(f["type"] == "monitoring_stopped" for f in flags)  # a clean end must not look like a stopped agent
    record("ending the session makes the agent stop itself, with no 'Monitoring stopped' false alarm",
           bool(exited) and code == 0 and not false_alarm, f"exit code {code}, flags: {[f['title'] for f in flags] or 'none'}")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--runs", type=int, default=10, help="hidden-window repetitions (default 10)")
    parser.add_argument("--agent-exe", type=Path, help="test the packaged agent (dist\\integrity-agent.exe) instead of the Python source")
    args = parser.parse_args()
    global AGENT_EXE
    AGENT_EXE = args.agent_exe.resolve() if args.agent_exe else None
    if AGENT_EXE and not AGENT_EXE.exists():
        print(f"{AGENT_EXE} does not exist; build it with tools\\build_agent.ps1")
        return 2
    print(f"Agent under test: {AGENT_EXE or 'python -m agent.main (source)'}")

    workdir = Path(tempfile.mkdtemp(prefix="integrity-e2e-"))
    log = open(workdir / "server.log", "w")
    server = subprocess.Popen(
        [sys.executable, "-m", "server", "--port", str(PORT)], cwd=ROOT, stdout=log, stderr=subprocess.STDOUT,
        env={**os.environ, "INTEGRITY_DB": str(workdir / "e2e.db")},
    )
    try:
        if not wait_until(lambda: _healthy(), 15):
            print("The server did not start; see", workdir / "server.log")
            return 2
        print(f"Server up on {BASE} (throw-away database in {workdir})\n", flush=True)
        check_hidden_window_latency(args.runs)
        check_visible_window_is_not_flagged()
        check_renamed_overlay_is_flagged()
        check_hidden_window_plus_paste()
        check_killed_agent()
        check_session_end_stops_agent()
    finally:
        stop(server)
        log.close()
        shutil.rmtree(workdir, ignore_errors=True)

    failed = [name for name, ok, _ in results if not ok]
    print(f"\n{len(results) - len(failed)}/{len(results)} checks passed" + (f"; FAILED: {failed}" if failed else ""))
    return 1 if failed else 0


def _healthy() -> bool:
    try:
        return http("GET", "/healthz").get("ok") is True
    except (urllib.error.URLError, OSError):
        return False


if __name__ == "__main__":
    sys.exit(main())
