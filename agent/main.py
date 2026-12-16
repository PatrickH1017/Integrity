"""Agent entry point: starts the detectors, wires them to the sender, and shuts down cleanly.

Run it (see README):
    python -m agent.main --session <id> --token <token>         # real session
    python -m agent.main --dry-run                              # just print what it sees

Threads, so you know where code runs:
  * main thread       - polls for hidden windows (every 1 s) and known processes (every 2 s)
  * focus-hook thread - Windows calls us when the foreground app changes
  * paste-hook thread - Windows calls us for key presses; paste-worker measures the clipboard
  * sender thread     - sends batches to the server; heartbeat thread adds a pulse every 5 s
"""
from __future__ import annotations

import argparse
import logging
import os
import platform
import sys
import threading
import time
from pathlib import Path
from typing import List, Optional

from agent import winapi
from agent.config import AGENT_VERSION, DEFAULT_SERVER, AgentConfig, load_signature_names
from agent.detectors.focus import FocusDetector
from agent.detectors.paste import PasteDetector
from agent.detectors.processes import KnownProcessDetector
from agent.detectors.windows import HiddenWindowDetector
from agent.events import SESSION_STARTED, Detection
from agent.sender import ConsoleTransport, EventSender, HttpTransport, RecordingTransport

log = logging.getLogger("agent")


def parse_args(argv: Optional[List[str]] = None) -> AgentConfig:
    parser = argparse.ArgumentParser(prog="integrity-agent", description="Integrity Agent (demo prototype)")
    parser.add_argument("--server", default=DEFAULT_SERVER, help=f"backend URL (default {DEFAULT_SERVER})")
    parser.add_argument("--session", help="session id from the dashboard")
    parser.add_argument("--token", default=os.environ.get("INTEGRITY_TOKEN"),
                        help="invite token from the dashboard (or set INTEGRITY_TOKEN)")
    parser.add_argument("--signatures", type=Path, help="use this signatures file instead of the server's list")
    parser.add_argument("--dry-run", action="store_true", help="print detected events instead of sending them")
    parser.add_argument("--record", type=Path, metavar="FILE", help="also append every sent event to FILE (.jsonl)")
    parser.add_argument("--show-heartbeats", action="store_true", help="with --dry-run, print heartbeats too")
    args = parser.parse_args(argv)

    if not args.dry_run and not (args.session and args.token):
        parser.error("--session and --token are required (or use --dry-run)")
    return AgentConfig(
        server_url=args.server, session_id=args.session, token=args.token,
        signatures_path=args.signatures, dry_run=args.dry_run,
        record_path=args.record, show_heartbeats=args.show_heartbeats,
    )


def _build_transport(config: AgentConfig):
    if config.dry_run:
        transport = ConsoleTransport(show_heartbeats=config.show_heartbeats)
    else:
        transport = HttpTransport(config.server_url, config.session_id, config.token, AGENT_VERSION)
    if config.record_path:
        transport = RecordingTransport(transport, config.record_path)
    return transport


def main(argv: Optional[List[str]] = None) -> int:
    config = parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s  %(message)s", datefmt="%H:%M:%S")

    if not winapi.IS_WINDOWS:
        print("The prototype agent runs on Windows only.", file=sys.stderr)
        return 2

    names, source = load_signature_names(config)
    log.info("Watching for %d known tool process names (signatures from %s).", len(names), source)

    stop_requested = threading.Event()
    shutdown_done = threading.Event()
    stop_reason = ["user_closed"]

    def on_console_signal(ctrl_type: int) -> None:
        if ctrl_type == winapi.CTRL_CLOSE_EVENT:
            stop_reason[0] = "console_closed"
        elif ctrl_type in (winapi.CTRL_LOGOFF_EVENT, winapi.CTRL_SHUTDOWN_EVENT):
            stop_reason[0] = "system_shutdown"
        stop_requested.set()
        if ctrl_type in (winapi.CTRL_CLOSE_EVENT, winapi.CTRL_LOGOFF_EVENT, winapi.CTRL_SHUTDOWN_EVENT):
            shutdown_done.wait(5)  # Windows ends the process as soon as we return, so finish first

    console_handler = winapi.install_console_handler(on_console_signal)  # keep referenced

    sender = EventSender(
        _build_transport(config),
        batch_interval=config.batch_interval,
        heartbeat_interval=config.heartbeat_interval,
        on_stopped=lambda _outcome: stop_requested.set(),
    )
    window_detector = HiddenWindowDetector()
    process_detector = KnownProcessDetector(names)
    focus = FocusDetector(sender.emit)
    paste = PasteDetector(sender.emit)

    started = []
    try:
        for hook in (paste, focus):  # fail loudly: a half-working agent would silently miss signals
            hook.start()
            started.append(hook)
    except Exception as error:
        log.error("Could not start monitoring: %s", error)
        for hook in started:
            hook.stop()
        return 2

    print(f"Integrity Agent {AGENT_VERSION}")
    print("Monitoring is ON. It records app names, whether windows are hidden from screen capture")
    print("(and whether the app hiding them is genuine), paste sizes (character counts only) and")
    print("timestamps. It never records keystrokes, clipboard text, screen contents, camera or")
    print("microphone. Press Ctrl+C to stop.\n", flush=True)

    sender.start()
    sender.emit(Detection(SESSION_STARTED, {
        "os_version": f"{platform.system()} {platform.release()} ({platform.version()})",
        "display_count": winapi.display_count(),
    }, urgent=True))

    schedule = [
        (config.window_poll_interval, window_detector.poll, "window scan"),
        (config.process_poll_interval, process_detector.poll, "process scan"),
    ]
    next_due = [0.0] * len(schedule)
    last_error_log = 0.0
    try:
        while not stop_requested.is_set():
            now = time.monotonic()
            for i, (interval, poll, label) in enumerate(schedule):
                if now < next_due[i]:
                    continue
                next_due[i] = now + interval
                try:
                    for detection in poll():
                        sender.emit(detection)
                except Exception as error:  # noqa: BLE001 - keep monitoring; but say so (rate limited)
                    if now - last_error_log > 30:
                        log.error("The %s failed: %s", label, error)
                        last_error_log = now
            stop_requested.wait(0.1)
    except KeyboardInterrupt:
        pass
    finally:
        log.info("Stopping...")
        paste.stop()
        focus.stop()
        sender.stop(stop_reason[0])
        shutdown_done.set()
        del console_handler

    if sender.stop_reason == "ended":
        log.info("The session was ended by the reviewer. Agent finished.")
        return 0
    if sender.stop_reason == "fatal":
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
