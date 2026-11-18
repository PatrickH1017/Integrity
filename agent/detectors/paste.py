"""Paste detector: notices Ctrl+V / Shift+Insert and records how long the pasted text is.

How it works
------------
1. A *low-level keyboard hook* (`WH_KEYBOARD_LL`) lets us see every key event
   system-wide. Our callback does exactly one thing: ask the pure function
   `PasteShortcutTracker` "was that a paste shortcut?". It never stores, logs or
   forwards which keys were pressed.
2. Windows silently removes a keyboard hook whose callback is slow, so the
   callback only drops a note in a queue. A worker thread does the slower part:
   ask Windows how many characters are on the clipboard (`winapi.clipboard_text_length`,
   which counts in place and never copies the text) and emit the event.

Known limits (also in the README): pastes through a right-click menu or an app's
own "Paste" button do not use the keyboard, so they are not seen. Some antivirus
products treat any keyboard hook as keylogger-like behaviour; the production
agent is code-signed and tested against common products for that reason.
"""
from __future__ import annotations

import ctypes
import queue
import threading
from typing import Callable, Set

from agent import winapi
from agent.events import PASTE, Detection

VK_V = 0x56
VK_INSERT = 0x2D


class PasteShortcutTracker:
    """Recognises a paste shortcut from a stream of key events (pure logic, easy to test)."""

    def __init__(self) -> None:
        self._held: Set[int] = set()

    def on_key(self, vk: int, is_down: bool, ctrl: bool, shift: bool, alt: bool) -> bool:
        """Return True exactly once per paste shortcut press."""
        if not is_down:
            self._held.discard(vk)
            return False
        auto_repeat = vk in self._held  # holding the keys down repeats the key-down event
        self._held.add(vk)
        if auto_repeat or alt:
            return False
        if vk == VK_V and ctrl:
            return True  # Ctrl+V and Ctrl+Shift+V
        return vk == VK_INSERT and shift and not ctrl  # Shift+Insert


class PasteDetector:
    def __init__(self, emit: Callable[[Detection], None]):
        self._emit = emit
        self._tracker = PasteShortcutTracker()
        self._pending: "queue.Queue[int]" = queue.Queue(maxsize=100)  # foreground pid at paste time
        self._hook = None
        self._callback = None  # keep referenced, see FocusDetector
        self._stop = threading.Event()
        self._loop = winapi.MessageLoopThread(self._install, self._uninstall, "paste-hook")
        self._worker = threading.Thread(target=self._work, name="paste-worker", daemon=True)

    def start(self) -> None:
        self._worker.start()
        self._loop.start()

    def stop(self) -> None:
        self._loop.stop()
        self._stop.set()

    # -- runs on the hook thread; must be fast and must never raise
    def _install(self) -> None:
        def on_key(n_code, w_param, l_param):
            try:
                if n_code == winapi.HC_ACTION:
                    key = ctypes.cast(l_param, ctypes.POINTER(winapi.KBDLLHOOKSTRUCT)).contents
                    is_down = w_param in (winapi.WM_KEYDOWN, winapi.WM_SYSKEYDOWN)
                    is_up = w_param in (winapi.WM_KEYUP, winapi.WM_SYSKEYUP)
                    if is_down or is_up:
                        ctrl, shift, alt = winapi.modifier_state() if is_down else (False, False, False)
                        if self._tracker.on_key(key.vkCode, is_down, ctrl, shift, alt):
                            self._pending.put_nowait(winapi.foreground_pid() or 0)
            except Exception:
                pass
            return winapi.user32.CallNextHookEx(self._hook, n_code, w_param, l_param)

        self._callback = winapi.HOOKPROC(on_key)
        self._hook = winapi.user32.SetWindowsHookExW(
            winapi.WH_KEYBOARD_LL, self._callback, winapi.kernel32.GetModuleHandleW(None), 0,
        )
        if not self._hook:
            raise OSError(f"SetWindowsHookEx failed (error {ctypes.get_last_error()})")

    def _uninstall(self) -> None:
        if self._hook:
            winapi.user32.UnhookWindowsHookEx(self._hook)
            self._hook = None

    # -- runs on the worker thread; free to be slow
    def _work(self) -> None:
        while not self._stop.is_set():
            try:
                pid = self._pending.get(timeout=0.25)
            except queue.Empty:
                continue
            try:
                chars = winapi.clipboard_text_length()
                if chars:  # None/0 means the clipboard holds no text (an image, say): nothing to report
                    self._emit(Detection(PASTE, {"process_name": winapi.process_name(pid), "chars": chars}, urgent=True))
            except Exception:
                pass
