"""Every Windows system call the agent makes lives in this one file.

Why one file: this is the part of the agent that touches the operating system,
so it is the part a reviewer (or an antivirus vendor, or a security team) most
wants to read in one sitting. The detectors in `agent/detectors/` contain the
*decisions* ("is this a new hidden window?"); this file only contains the
*questions we ask Windows*.

How ctypes works, in 30 seconds
-------------------------------
`ctypes` lets Python call functions in Windows DLLs (user32.dll, kernel32.dll).
For each function we declare:
  * `argtypes`: the C types of the arguments
  * `restype`:  the C type of the return value
If you skip this, ctypes assumes every value is a 32-bit int, which silently
truncates 64-bit window handles and pointers. So: always declare both.

What the agent never does here: it never reads window contents, never records
which keys are pressed (the keyboard hook only checks "was that Ctrl+V?"), and
for the clipboard it only asks for the text's *length*.
"""
from __future__ import annotations

import ctypes
import sys
import threading
from ctypes import wintypes
from dataclasses import dataclass
from typing import Callable, List, Optional

IS_WINDOWS = sys.platform == "win32"

# --- Constants (values come from the Windows SDK headers) -------------------

# SetWindowDisplayAffinity / GetWindowDisplayAffinity values.
WDA_NONE = 0x00                # normal window, visible in screen capture
WDA_MONITOR = 0x01             # shows as a black box in captures
WDA_EXCLUDEFROMCAPTURE = 0x11  # completely absent from captures (what overlays use)

DWMWA_CLOAKED = 14             # DwmGetWindowAttribute: window is hidden by the shell
SM_CMONITORS = 80              # GetSystemMetrics: number of display monitors

WH_KEYBOARD_LL = 13            # low-level keyboard hook
HC_ACTION = 0
WM_KEYDOWN, WM_KEYUP, WM_SYSKEYDOWN, WM_SYSKEYUP = 0x0100, 0x0101, 0x0104, 0x0105
VK_SHIFT, VK_CONTROL, VK_MENU = 0x10, 0x11, 0x12   # MENU is the Alt key

EVENT_SYSTEM_FOREGROUND = 0x0003
WINEVENT_OUTOFCONTEXT = 0x0000

CF_UNICODETEXT = 13
WM_QUIT, WM_USER, PM_NOREMOVE = 0x0012, 0x0400, 0x0000

CTRL_C_EVENT, CTRL_BREAK_EVENT, CTRL_CLOSE_EVENT = 0, 1, 2
CTRL_LOGOFF_EVENT, CTRL_SHUTDOWN_EVENT = 5, 6

LRESULT = ctypes.c_ssize_t


@dataclass(frozen=True)
class WindowSnapshot:
    """One visible top-level window, reduced to the three facts we care about."""

    hwnd: int       # the window handle (its id for as long as it exists)
    pid: int        # id of the process that owns it
    affinity: int   # WDA_* value; anything other than WDA_NONE means "hidden from capture"


class KBDLLHOOKSTRUCT(ctypes.Structure):
    """What Windows hands our keyboard hook for every key event."""

    _fields_ = [
        ("vkCode", wintypes.DWORD),
        ("scanCode", wintypes.DWORD),
        ("flags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("dwExtraInfo", ctypes.c_size_t),
    ]


# Callback signatures (Windows calls *us* through these).
WNDENUMPROC = HOOKPROC = WINEVENTPROC = HANDLER_ROUTINE = None
user32 = kernel32 = dwmapi = None

if IS_WINDOWS:
    WNDENUMPROC = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    HOOKPROC = ctypes.WINFUNCTYPE(LRESULT, ctypes.c_int, wintypes.WPARAM, wintypes.LPARAM)
    WINEVENTPROC = ctypes.WINFUNCTYPE(
        None, wintypes.HANDLE, wintypes.DWORD, wintypes.HWND,
        wintypes.LONG, wintypes.LONG, wintypes.DWORD, wintypes.DWORD,
    )
    HANDLER_ROUTINE = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.DWORD)

    user32 = ctypes.WinDLL("user32", use_last_error=True)
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    dwmapi = ctypes.WinDLL("dwmapi", use_last_error=True)

    # -- window inspection
    user32.EnumWindows.argtypes = [WNDENUMPROC, wintypes.LPARAM]
    user32.EnumWindows.restype = wintypes.BOOL
    user32.IsWindowVisible.argtypes = [wintypes.HWND]
    user32.IsWindowVisible.restype = wintypes.BOOL
    user32.GetWindowDisplayAffinity.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
    user32.GetWindowDisplayAffinity.restype = wintypes.BOOL
    user32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
    user32.GetWindowThreadProcessId.restype = wintypes.DWORD
    user32.GetWindowRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
    user32.GetWindowRect.restype = wintypes.BOOL
    user32.GetForegroundWindow.argtypes = []
    user32.GetForegroundWindow.restype = wintypes.HWND
    user32.GetSystemMetrics.argtypes = [ctypes.c_int]
    user32.GetSystemMetrics.restype = ctypes.c_int
    dwmapi.DwmGetWindowAttribute.argtypes = [wintypes.HWND, wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD]
    dwmapi.DwmGetWindowAttribute.restype = ctypes.c_long

    # -- hooks and the message loop they need
    user32.SetWindowsHookExW.argtypes = [ctypes.c_int, HOOKPROC, wintypes.HANDLE, wintypes.DWORD]
    user32.SetWindowsHookExW.restype = wintypes.HANDLE
    user32.UnhookWindowsHookEx.argtypes = [wintypes.HANDLE]
    user32.UnhookWindowsHookEx.restype = wintypes.BOOL
    user32.CallNextHookEx.argtypes = [wintypes.HANDLE, ctypes.c_int, wintypes.WPARAM, wintypes.LPARAM]
    user32.CallNextHookEx.restype = LRESULT
    user32.SetWinEventHook.argtypes = [
        wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE, WINEVENTPROC,
        wintypes.DWORD, wintypes.DWORD, wintypes.DWORD,
    ]
    user32.SetWinEventHook.restype = wintypes.HANDLE
    user32.UnhookWinEvent.argtypes = [wintypes.HANDLE]
    user32.UnhookWinEvent.restype = wintypes.BOOL
    user32.GetMessageW.argtypes = [ctypes.POINTER(wintypes.MSG), wintypes.HWND, wintypes.UINT, wintypes.UINT]
    user32.GetMessageW.restype = ctypes.c_int
    user32.PeekMessageW.argtypes = [
        ctypes.POINTER(wintypes.MSG), wintypes.HWND, wintypes.UINT, wintypes.UINT, wintypes.UINT,
    ]
    user32.PeekMessageW.restype = wintypes.BOOL
    user32.TranslateMessage.argtypes = [ctypes.POINTER(wintypes.MSG)]
    user32.TranslateMessage.restype = wintypes.BOOL
    user32.DispatchMessageW.argtypes = [ctypes.POINTER(wintypes.MSG)]
    user32.DispatchMessageW.restype = LRESULT
    user32.PostThreadMessageW.argtypes = [wintypes.DWORD, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
    user32.PostThreadMessageW.restype = wintypes.BOOL
    user32.GetAsyncKeyState.argtypes = [ctypes.c_int]
    user32.GetAsyncKeyState.restype = ctypes.c_short

    # -- clipboard (length only)
    user32.OpenClipboard.argtypes = [wintypes.HWND]
    user32.OpenClipboard.restype = wintypes.BOOL
    user32.CloseClipboard.argtypes = []
    user32.CloseClipboard.restype = wintypes.BOOL
    user32.IsClipboardFormatAvailable.argtypes = [wintypes.UINT]
    user32.IsClipboardFormatAvailable.restype = wintypes.BOOL
    user32.GetClipboardData.argtypes = [wintypes.UINT]
    user32.GetClipboardData.restype = wintypes.HANDLE
    kernel32.GlobalLock.argtypes = [wintypes.HANDLE]
    kernel32.GlobalLock.restype = ctypes.c_void_p
    kernel32.GlobalUnlock.argtypes = [wintypes.HANDLE]
    kernel32.GlobalUnlock.restype = wintypes.BOOL
    kernel32.lstrlenW.argtypes = [ctypes.c_void_p]
    kernel32.lstrlenW.restype = ctypes.c_int

    # -- misc
    kernel32.GetCurrentThreadId.argtypes = []
    kernel32.GetCurrentThreadId.restype = wintypes.DWORD
    kernel32.GetModuleHandleW.argtypes = [wintypes.LPCWSTR]
    kernel32.GetModuleHandleW.restype = wintypes.HANDLE
    kernel32.SetConsoleCtrlHandler.argtypes = [HANDLER_ROUTINE, wintypes.BOOL]
    kernel32.SetConsoleCtrlHandler.restype = wintypes.BOOL


def _require_windows() -> None:
    if not IS_WINDOWS:
        raise RuntimeError("This agent only runs on Windows (the macOS agent comes later).")


# --- Questions we ask Windows ------------------------------------------------

def list_windows() -> List[WindowSnapshot]:
    """Return every visible, non-empty, non-cloaked top-level window with its capture setting.

    "Cloaked" windows are ones the shell has hidden (for example UWP apps on another
    virtual desktop); they are not on screen, so they are skipped to avoid false alarms.
    """
    _require_windows()
    found: List[WindowSnapshot] = []

    def visit(hwnd, _lparam):
        try:
            if not user32.IsWindowVisible(hwnd):
                return True
            cloaked = ctypes.c_int(0)
            if dwmapi.DwmGetWindowAttribute(hwnd, DWMWA_CLOAKED, ctypes.byref(cloaked), ctypes.sizeof(cloaked)) == 0 \
                    and cloaked.value:
                return True
            rect = wintypes.RECT()
            if not user32.GetWindowRect(hwnd, ctypes.byref(rect)) or rect.right <= rect.left or rect.bottom <= rect.top:
                return True
            affinity = wintypes.DWORD(0)
            if not user32.GetWindowDisplayAffinity(hwnd, ctypes.byref(affinity)):
                return True
            pid = wintypes.DWORD(0)
            user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
            found.append(WindowSnapshot(int(hwnd), int(pid.value), int(affinity.value)))
        except Exception:
            pass  # one odd window must never stop the scan
        return True  # keep enumerating

    callback = WNDENUMPROC(visit)  # keep a reference alive for the duration of the call
    user32.EnumWindows(callback, 0)
    return found


def foreground_pid() -> Optional[int]:
    """Process id that owns the window the user is currently working in."""
    _require_windows()
    hwnd = user32.GetForegroundWindow()
    return pid_of_window(hwnd) if hwnd else None


def pid_of_window(hwnd) -> Optional[int]:
    _require_windows()
    pid = wintypes.DWORD(0)
    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    return int(pid.value) or None


def process_name(pid: Optional[int]) -> str:
    """Executable name for a process id, e.g. 'Code.exe'. Uses psutil; never raises."""
    if not pid:
        return "unknown"
    try:
        import psutil

        return psutil.Process(pid).name() or "unknown"
    except Exception:
        return "unknown"


def display_count() -> int:
    _require_windows()
    return int(user32.GetSystemMetrics(SM_CMONITORS))


def modifier_state() -> tuple:
    """(ctrl, shift, alt) right now. Used by the keyboard hook to recognise a paste shortcut."""
    _require_windows()
    down = lambda vk: bool(user32.GetAsyncKeyState(vk) & 0x8000)
    return down(VK_CONTROL), down(VK_SHIFT), down(VK_MENU)


def clipboard_text_length() -> Optional[int]:
    """Number of characters of text on the clipboard, or None if there is no text.

    Privacy design: we lock the clipboard memory and ask `lstrlenW` to count the
    characters *in place*. The text is never copied into Python, so it cannot be
    logged, stored or sent by accident.
    """
    _require_windows()
    for _ in range(5):  # another app may hold the clipboard for a few milliseconds
        if user32.OpenClipboard(None):
            break
        threading.Event().wait(0.01)
    else:
        return None
    try:
        if not user32.IsClipboardFormatAvailable(CF_UNICODETEXT):
            return None
        handle = user32.GetClipboardData(CF_UNICODETEXT)
        if not handle:
            return None
        pointer = kernel32.GlobalLock(handle)
        if not pointer:
            return None
        try:
            return int(kernel32.lstrlenW(pointer))
        finally:
            kernel32.GlobalUnlock(handle)
    finally:
        user32.CloseClipboard()


# --- Message-loop thread (hooks need one) ------------------------------------

class MessageLoopThread:
    """Runs a Windows message loop on its own thread.

    Both of our hooks (keyboard, foreground-change) deliver their callbacks by
    sending messages to the thread that installed them, so that thread must keep
    pumping messages. `install()` runs on that thread and sets the hook;
    `uninstall()` removes it when the loop ends.
    """

    def __init__(self, install: Callable[[], None], uninstall: Callable[[], None], name: str):
        _require_windows()
        self._install = install
        self._uninstall = uninstall
        self._thread = threading.Thread(target=self._run, name=name, daemon=True)
        self._ready = threading.Event()
        self._thread_id: Optional[int] = None
        self._error: Optional[BaseException] = None

    def start(self, timeout: float = 3.0) -> None:
        self._thread.start()
        if not self._ready.wait(timeout):
            raise RuntimeError(f"{self._thread.name} did not start")
        if self._error is not None:
            raise RuntimeError(f"{self._thread.name} failed to install its hook: {self._error}") from self._error

    def stop(self) -> None:
        if self._thread_id is not None:
            user32.PostThreadMessageW(self._thread_id, WM_QUIT, 0, 0)  # makes GetMessageW return 0
        self._thread.join(timeout=2.0)

    def _run(self) -> None:
        self._thread_id = int(kernel32.GetCurrentThreadId())
        msg = wintypes.MSG()
        # Peeking once forces Windows to create this thread's message queue, so
        # stop() can post WM_QUIT to it even before the first real message.
        user32.PeekMessageW(ctypes.byref(msg), None, WM_USER, WM_USER, PM_NOREMOVE)
        try:
            self._install()
        except BaseException as exc:  # noqa: BLE001 - reported to start()
            self._error = exc
            self._ready.set()
            return
        self._ready.set()
        while True:
            result = user32.GetMessageW(ctypes.byref(msg), None, 0, 0)
            if result in (0, -1):  # 0 = WM_QUIT, -1 = error
                break
            user32.TranslateMessage(ctypes.byref(msg))
            user32.DispatchMessageW(ctypes.byref(msg))
        try:
            self._uninstall()
        except Exception:
            pass


def install_console_handler(on_signal: Callable[[int], None]):
    """Call `on_signal(ctrl_type)` when the console gets Ctrl+C, is closed, or Windows shuts down.

    Returns the handler object; the caller must keep it alive (or Python would
    garbage-collect it and Windows would call freed memory).
    """
    _require_windows()

    def handler(ctrl_type):
        on_signal(int(ctrl_type))
        return True  # "handled": we do the shutdown ourselves

    routine = HANDLER_ROUTINE(handler)
    kernel32.SetConsoleCtrlHandler(routine, True)
    return routine
