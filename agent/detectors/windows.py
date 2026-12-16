"""Hidden-window detector: finds windows that are excluded from screen capture.

The wedge of the whole product. Invisible AI overlays (Cluely, Interview Coder)
call Windows' `SetWindowDisplayAffinity` with WDA_EXCLUDEFROMCAPTURE so the
window shows on the candidate's monitor but is absent from screen sharing and
recordings. Windows lets *any* process read that setting back with
`GetWindowDisplayAffinity`, so once a second we list the visible windows and
report each one whose setting is not "normal".

What we report: process name, process id, window handle, and for apps with a
well-known name whether the program is genuine (see `agent/identity.py`). Never
the window title or contents (titles can contain private document names).
"""
from __future__ import annotations

from typing import Callable, Dict, Iterable, List, Optional

from agent import winapi
from agent.events import WINDOW_CAPTURE_EXCLUDED, Detection
from agent.identity import AppVerifier

_MODES = {
    winapi.WDA_EXCLUDEFROMCAPTURE: "exclude_from_capture",  # invisible in captures
    winapi.WDA_MONITOR: "black_in_capture",                 # appears as a black box
}


class HiddenWindowDetector:
    def __init__(
        self,
        list_windows: Callable[[], Iterable[winapi.WindowSnapshot]] = winapi.list_windows,
        process_name: Callable[[int], str] = winapi.process_name,
        verify: Callable[[int, str], Optional[bool]] = AppVerifier(),
    ):
        # All three providers are parameters so tests can feed fake windows without Windows.
        self._list_windows = list_windows
        self._process_name = process_name
        self._verify = verify
        self._reported: Dict[int, int] = {}  # hwnd -> pid of windows already reported
        self._first_poll = True

    def poll(self) -> List[Detection]:
        hidden = {w.hwnd: w for w in self._list_windows() if w.affinity != winapi.WDA_NONE}

        # Forget windows that went away so a recycled window handle can be reported again.
        for hwnd in list(self._reported):
            if hwnd not in hidden:
                del self._reported[hwnd]

        detections: List[Detection] = []
        for hwnd, window in hidden.items():
            if self._reported.get(hwnd) == window.pid:
                continue  # already reported this exact window
            self._reported[hwnd] = window.pid
            name = self._process_name(window.pid)
            data = {
                "process_name": name,
                "pid": window.pid,
                "window_id": hwnd,
                "mode": _MODES.get(window.affinity, "unknown"),
            }
            verified = self._verify(window.pid, name)
            if verified is not None:
                data["verified"] = int(verified)
            if self._first_poll:
                # Hidden before monitoring began (the candidate started the tool first). Tell the server, so the
                # reviewer reads "was already open" instead of "opened".
                data["already_open"] = 1
            detections.append(Detection(WINDOW_CAPTURE_EXCLUDED, data, urgent=True))
        self._first_poll = False
        return detections
