"""Batching, retries and the heartbeat: everything between "a detector saw something" and "the server has it".

Design
------
* Detectors call `emit()`. Events wait in a memory buffer.
* A background thread sends the buffer every `batch_interval` seconds (2 s), or
  immediately when an *urgent* event arrives, so the important signals do not wait for a batch.
* The same thread adds a heartbeat event every `heartbeat_interval` seconds (5 s).
  If heartbeats stop arriving the server raises a "monitoring stopped" flag.
* If the server cannot be reached, events stay in the buffer and are retried with
  a growing pause. Events keep their original timestamps, so a delayed delivery
  does not change the evidence.
* The server can answer "this session has ended" or "this token is wrong"; both
  mean "stop for good", and are reported through `stop_reason`.

The actual network call is hidden behind a `Transport` so that tests (and
`--dry-run`) can use a fake one.
"""
from __future__ import annotations

import json
import logging
import threading
import time
import urllib.error
import urllib.request
from collections import deque
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Callable, Deque, Dict, List, Optional, Tuple

from agent.events import AGENT_STOPPED, HEARTBEAT, Detection, utc_now_iso

log = logging.getLogger("agent")

MAX_BATCH = 100  # the server accepts at most 200 events per request


@dataclass(frozen=True)
class SendResult:
    # "sent"  - the server stored the events
    # "retry" - temporary problem (network down, server error): keep the events, try again
    # "drop"  - the server rejected these events as malformed: retrying would never help
    # "ended" - the session is over: stop the agent
    # "fatal" - bad session id or token: stop the agent
    outcome: str
    detail: str = ""


class HttpTransport:
    def __init__(self, server_url: str, session_id: str, token: str, agent_version: str, timeout: float = 5.0):
        if not server_url.lower().startswith(("http://", "https://")):
            raise ValueError("server URL must start with http:// or https://")
        self._url = f"{server_url.rstrip('/')}/api/sessions/{session_id}/events"
        self._token = token
        self._agent_version = agent_version
        self._timeout = timeout

    def send(self, events: List[Dict]) -> SendResult:
        body = json.dumps({"agent_version": self._agent_version, "events": events}).encode("utf-8")
        request = urllib.request.Request(
            self._url, data=body, method="POST",
            headers={"Content-Type": "application/json", "X-Invite-Token": self._token},
        )
        try:
            with urllib.request.urlopen(request, timeout=self._timeout) as response:
                response.read()
            return SendResult("sent")
        except urllib.error.HTTPError as error:
            if error.code == 409:
                return SendResult("ended", "the reviewer ended the session")
            if error.code in (401, 403, 404):
                return SendResult("fatal", f"server answered HTTP {error.code} (check --session and --token)")
            if 400 <= error.code < 500:
                return SendResult("drop", f"server rejected the events with HTTP {error.code}")
            return SendResult("retry", f"server error HTTP {error.code}")
        except (urllib.error.URLError, OSError, ValueError) as error:
            return SendResult("retry", str(getattr(error, "reason", error)))


class ConsoleTransport:
    """`--dry-run`: print events instead of sending them."""

    def __init__(self, show_heartbeats: bool = False):
        self._show_heartbeats = show_heartbeats

    def send(self, events: List[Dict]) -> SendResult:
        for event in events:
            if event["type"] == HEARTBEAT and not self._show_heartbeats:
                continue
            moment = datetime.fromisoformat(event["occurred_at"].replace("Z", "+00:00")).astimezone()  # local time
            print(f"{moment:%H:%M:%S.%f}"[:12] + f"  {event['type']:<24} {json.dumps(event['data'])}", flush=True)
        return SendResult("sent")


class RecordingTransport:
    """Wraps another transport and also appends every delivered event to a .jsonl file.

    The recorded file can be turned into a test fixture (see tests/fixtures).
    """

    def __init__(self, inner, path: Path):
        self._inner = inner
        self._path = Path(path)
        self._path.parent.mkdir(parents=True, exist_ok=True)

    def send(self, events: List[Dict]) -> SendResult:
        result = self._inner.send(events)
        if result.outcome == "sent":
            with self._path.open("a", encoding="utf-8") as handle:
                for event in events:
                    handle.write(json.dumps(event) + "\n")
        return result


class EventSender:
    def __init__(
        self,
        transport,
        batch_interval: float = 2.0,
        heartbeat_interval: float = 5.0,
        max_buffer: int = 5000,
        clock: Callable[[], str] = utc_now_iso,
        on_stopped: Optional[Callable[[str], None]] = None,
    ):
        self._transport = transport
        self._batch_interval = batch_interval
        self._heartbeat_interval = heartbeat_interval
        self._max_buffer = max_buffer
        self._clock = clock
        self._on_stopped = on_stopped

        self._lock = threading.Lock()
        self._buffer: Deque[Tuple[int, Dict]] = deque()  # (sequence number, event)
        self._seq = 0
        self._dropped = 0
        self._wake = threading.Event()   # set to flush right now
        self._stop = threading.Event()   # set to end the loop
        self._thread = threading.Thread(target=self._run, name="sender", daemon=True)
        # Heartbeats get their own thread so they keep their rhythm even while the
        # sender is blocked on a slow network call or waiting to retry.
        self._heartbeat_thread = threading.Thread(target=self._heartbeat_loop, name="heartbeat", daemon=True)
        self._flush_deadline = 0.0
        self._retry_delay = 0.0
        self._was_failing = False
        self.stop_reason: Optional[str] = None  # set when the server told us to stop

    # -- public API ---------------------------------------------------------

    def emit(self, detection: Detection) -> None:
        self._append(detection.type, detection.data)
        if detection.urgent:
            self._wake.set()

    def start(self) -> None:
        self._append(HEARTBEAT, {})
        self._thread.start()
        self._heartbeat_thread.start()

    def stop(self, reason: str = "user_closed", flush_timeout: float = 4.0) -> None:
        """Send a final `agent_stopped` event (unless the server already ended us) and flush."""
        if self.stop_reason is None:
            self._append(AGENT_STOPPED, {"reason": reason})
        self._flush_deadline = time.monotonic() + flush_timeout
        self._stop.set()
        self._wake.set()
        if self._thread.is_alive():
            self._thread.join(timeout=flush_timeout + 6)

    def pending(self) -> int:
        with self._lock:
            return len(self._buffer)

    # -- internals ----------------------------------------------------------

    def _append(self, event_type: str, data: Dict) -> None:
        event = {"occurred_at": self._clock(), "type": event_type, "data": dict(data)}
        with self._lock:
            self._seq += 1
            self._buffer.append((self._seq, event))
            if len(self._buffer) > self._max_buffer:  # server unreachable for a very long time
                self._buffer.popleft()
                self._dropped += 1
                if self._dropped in (1, 100, 1000):
                    log.warning("Event buffer full; dropped %d old events.", self._dropped)

    def _heartbeat_loop(self) -> None:
        while not self._stop.wait(self._heartbeat_interval):
            self._append(HEARTBEAT, {})

    def _run(self) -> None:
        while not self._stop.is_set():
            result = self._flush_once()
            if result is not None and result.outcome in ("ended", "fatal"):
                return
            if result is not None and result.outcome == "retry":
                self._retry_delay = min(max(self._retry_delay * 2, 1.0), 10.0)
                self._stop.wait(self._retry_delay)
                continue
            self._retry_delay = 0.0
            self._wake.wait(self._batch_interval)  # an urgent event wakes us early
            self._wake.clear()
        # Asked to stop: make a last effort to deliver what is left (includes agent_stopped).
        deadline = self._flush_deadline or time.monotonic() + 4.0
        while self.pending() and time.monotonic() < deadline:
            result = self._flush_once()
            if result is None or result.outcome in ("ended", "fatal"):
                break
            if result.outcome == "retry":
                time.sleep(0.3)

    def _flush_once(self) -> Optional[SendResult]:
        """Send up to MAX_BATCH buffered events. Returns None if there was nothing to send."""
        with self._lock:
            batch = list(self._buffer)[:MAX_BATCH]
        if not batch:
            return None
        result = self._transport.send([event for _, event in batch])
        last_seq = batch[-1][0]

        if result.outcome in ("sent", "drop"):
            with self._lock:
                while self._buffer and self._buffer[0][0] <= last_seq:
                    self._buffer.popleft()
            if result.outcome == "drop":
                log.error("Dropped %d events: %s", len(batch), result.detail)
            if self._was_failing:
                log.info("Connection to the server restored.")
                self._was_failing = False
        elif result.outcome == "retry":
            if not self._was_failing:
                log.warning("Cannot reach the server (%s). Events are kept and will be retried.", result.detail)
                self._was_failing = True
        else:  # "ended" or "fatal"
            self.stop_reason = result.outcome
            log.warning("Stopping: %s", result.detail)
            if self._on_stopped:
                self._on_stopped(result.outcome)
        return result
