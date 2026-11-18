"""Foreground-app detector: reports when the app the candidate is working in changes.

Windows tells us through an event: `SetWinEventHook(EVENT_SYSTEM_FOREGROUND)`
calls our function every time a different window comes to the front. Hooks like
this only work on a thread that pumps Windows messages, so the hook lives on its
own small thread (`winapi.MessageLoopThread`).

We report the *app* (process name), not the window, and only when the app
changes: moving between two Chrome windows is not a change.
"""
from __future__ import annotations

from typing import Callable, Optional

from agent import winapi
from agent.events import FOREGROUND_CHANGED, Detection


class ForegroundTracker:
    """Decides whether an observed foreground app is a change worth reporting (pure logic)."""

    def __init__(self) -> None:
        self._last: Optional[str] = None

    def observe(self, process_name: Optional[str]) -> Optional[Detection]:
        if not process_name or process_name == "unknown":
            return None
        if self._last is not None and process_name.lower() == self._last.lower():
            return None
        self._last = process_name
        return Detection(FOREGROUND_CHANGED, {"process_name": process_name})


class FocusDetector:
    def __init__(self, emit: Callable[[Detection], None]):
        self._emit = emit
        self._tracker = ForegroundTracker()
        self._hook = None
        self._callback = None  # must stay referenced or Python frees it while Windows still calls it
        self._loop = winapi.MessageLoopThread(self._install, self._uninstall, "focus-hook")

    def start(self) -> None:
        self._loop.start()
        self._observe_foreground()  # report the app that is already in front at start-up

    def stop(self) -> None:
        self._loop.stop()

    def _observe_foreground(self) -> None:
        detection = self._tracker.observe(winapi.process_name(winapi.foreground_pid()))
        if detection:
            self._emit(detection)

    def _install(self) -> None:
        def on_event(_hook, _event, _hwnd, _id_object, _id_child, _thread, _time):
            try:
                self._observe_foreground()
            except Exception:
                pass  # a hook callback must never raise

        self._callback = winapi.WINEVENTPROC(on_event)
        self._hook = winapi.user32.SetWinEventHook(
            winapi.EVENT_SYSTEM_FOREGROUND, winapi.EVENT_SYSTEM_FOREGROUND,
            None, self._callback, 0, 0, winapi.WINEVENT_OUTOFCONTEXT,
        )
        if not self._hook:
            raise OSError("SetWinEventHook failed")

    def _uninstall(self) -> None:
        if self._hook:
            winapi.user32.UnhookWinEvent(self._hook)
            self._hook = None
