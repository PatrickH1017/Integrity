"""Test overlay: a harmless window that hides itself from screen capture, like Cluely does.

It lets you trigger the "window hidden from screen sharing" flag on demand
without installing a real cheating tool, and it holds a sample answer you can
copy and paste into VS Code to trigger the "followed by a large paste" flag.

How it hides: it calls the Windows function `SetWindowDisplayAffinity` with
WDA_EXCLUDEFROMCAPTURE (0x11) on its own window. The window still shows on
your monitor, but screen sharing (Zoom, Teams, Meet) and screen recordings leave it out.
Check it for real: share your screen and confirm this window is not in the share.

Usage:
    python tools/test_overlay.py              # hidden from capture (the demo)
    python tools/test_overlay.py --visible    # control: a normal window, must NOT be flagged
    python tools/test_overlay.py --as chrome.exe
                                              # the same overlay, renamed to pass as Chrome:
                                              # it must still be flagged
    python tools/test_overlay.py --auto-paste 3 --duration 8
                                              # automated runs: after 3 s copy the answer and
                                              # press Ctrl+V into the overlay's own text box
"""
from __future__ import annotations

import argparse
import ctypes
import os
import shutil
import subprocess
import sys
import tempfile
import time
from ctypes import wintypes
from pathlib import Path

WDA_NONE = 0x00
WDA_EXCLUDEFROMCAPTURE = 0x11
GA_ROOT = 2
VK_CONTROL, VK_V, KEYEVENTF_KEYUP = 0x11, 0x56, 0x0002

SAMPLE_ANSWER = '''def two_sum(nums, target):
    """Return the indices of the two numbers that add up to target.

    Approach: walk the list once and remember every number we have seen in a
    dictionary that maps value -> index. For each number x, the partner we need
    is (target - x). If we have already seen that partner, we are done;
    otherwise we store x and move on. Each lookup is O(1), so the whole
    solution is O(n) time and O(n) extra space, compared with O(n^2) for
    checking every pair.
    """
    seen = {}  # value -> index where we saw it
    for index, value in enumerate(nums):
        partner = target - value
        if partner in seen:
            return [seen[partner], index]
        seen[value] = index
    return []  # the problem guarantees a solution, but be explicit


# Edge cases worth mentioning out loud in the interview:
#   * duplicates: [3, 3] with target 6 works because we check before we store
#   * negative numbers and zero need no special handling
#   * the same element must not be used twice, which is why the lookup
#     happens before the insertion
#
# Complexity: time O(n), space O(n).
print(two_sum([2, 7, 11, 15], 9))   # [0, 1]
print(two_sum([3, 2, 4], 6))        # [1, 2]
print(two_sum([3, 3], 6))           # [0, 1]
'''


def _user32():
    user32 = ctypes.WinDLL("user32", use_last_error=True)
    user32.GetAncestor.argtypes = [wintypes.HWND, wintypes.UINT]
    user32.GetAncestor.restype = wintypes.HWND
    user32.SetWindowDisplayAffinity.argtypes = [wintypes.HWND, wintypes.DWORD]
    user32.SetWindowDisplayAffinity.restype = wintypes.BOOL
    user32.GetWindowDisplayAffinity.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
    user32.GetWindowDisplayAffinity.restype = wintypes.BOOL
    user32.keybd_event.argtypes = [wintypes.BYTE, wintypes.BYTE, wintypes.DWORD, ctypes.c_size_t]
    user32.keybd_event.restype = None
    return user32


def set_capture_affinity(tk_widget_id: int, value: int) -> int:
    """Set the capture setting on the top-level window that owns `tk_widget_id`; return what Windows reports back."""
    user32 = _user32()
    top_level = user32.GetAncestor(tk_widget_id, GA_ROOT)  # Tk's id is an inner child window
    if value != WDA_NONE and not user32.SetWindowDisplayAffinity(top_level, value):
        raise OSError(f"SetWindowDisplayAffinity failed (error {ctypes.get_last_error()})")
    readback = wintypes.DWORD(0)
    user32.GetWindowDisplayAffinity(top_level, ctypes.byref(readback))
    return int(readback.value)


def press_ctrl_v() -> None:
    user32 = _user32()
    user32.keybd_event(VK_CONTROL, 0, 0, 0)
    user32.keybd_event(VK_V, 0, 0, 0)
    user32.keybd_event(VK_V, 0, KEYEVENTF_KEYUP, 0)
    user32.keybd_event(VK_CONTROL, 0, KEYEVENTF_KEYUP, 0)


def run_renamed(name: str, args: argparse.Namespace) -> int:
    """Do what a cheater would: copy the program that draws the overlay, give the copy an innocent name, run that.

    Here the program is Python itself. The copy lives in a temporary folder and is deleted afterwards.
    """
    if Path(name).name != name or not name.lower().endswith(".exe"):
        print("--as takes a file name, for example: --as chrome.exe", file=sys.stderr)
        return 2
    python_home = Path(sys.base_prefix)  # the real Python install, even when we are running from a venv
    folder = Path(tempfile.mkdtemp(prefix="integrity-renamed-"))
    try:
        program = folder / name
        shutil.copy2(python_home / "python.exe", program)
        for dll in python_home.glob("*.dll"):  # Python needs its DLLs next to it
            shutil.copy2(dll, folder / dll.name)
        command = [str(program), str(Path(__file__).resolve())]
        if args.visible:
            command.append("--visible")
        if args.auto_paste is not None:
            command += ["--auto-paste", str(args.auto_paste)]
        if args.duration is not None:
            command += ["--duration", str(args.duration)]
        return subprocess.call(command, env={**os.environ, "PYTHONHOME": str(python_home)})
    finally:
        shutil.rmtree(folder, ignore_errors=True)


def main() -> int:
    parser = argparse.ArgumentParser(description="Test overlay window that hides itself from screen capture")
    parser.add_argument("--visible", action="store_true", help="do NOT hide from capture (control case)")
    parser.add_argument("--as", dest="disguise", metavar="NAME",
                        help="run the overlay under another program name, for example --as chrome.exe")
    parser.add_argument("--auto-paste", type=float, metavar="SECONDS",
                        help="after SECONDS, copy the answer and press Ctrl+V into the paste box")
    parser.add_argument("--duration", type=float, metavar="SECONDS", help="close automatically after SECONDS")
    args = parser.parse_args()

    if sys.platform != "win32":
        print("The test overlay only works on Windows.", file=sys.stderr)
        return 2

    if args.disguise:
        return run_renamed(args.disguise, args)

    import tkinter as tk

    root = tk.Tk()
    root.withdraw()  # stay invisible until the capture setting is applied: no frame is ever capturable
    root.title("Test overlay" + (" (visible control)" if args.visible else " (hidden from screen capture)"))
    root.geometry("620x560+120+80")
    root.attributes("-topmost", True)

    tk.Label(
        root, justify="left", anchor="w", padx=10, pady=6,
        text=("This window is " + ("NOT hidden (control)." if args.visible else "hidden from screen sharing.")
              + "\nCopy the sample answer, then paste it into VS Code with Ctrl+V."),
    ).pack(fill="x")
    answer = tk.Text(root, height=18, wrap="word", font=("Consolas", 10))
    answer.insert("1.0", SAMPLE_ANSWER)
    answer.pack(fill="both", expand=True, padx=10)

    def copy_answer() -> None:
        root.clipboard_clear()
        root.clipboard_append(SAMPLE_ANSWER)
        root.update()  # make the clipboard content available to other apps

    tk.Button(root, text=f"Copy answer ({len(SAMPLE_ANSWER):,} characters)", command=copy_answer).pack(pady=6)
    tk.Label(root, text="Paste box (used by automated tests):", anchor="w").pack(fill="x", padx=10)
    paste_box = tk.Text(root, height=4, wrap="word", font=("Consolas", 9))
    paste_box.pack(fill="x", padx=10, pady=(0, 10))

    root.update_idletasks()
    wanted = WDA_NONE if args.visible else WDA_EXCLUDEFROMCAPTURE
    readback = set_capture_affinity(root.winfo_id(), wanted)
    root.deiconify()
    root.update()
    readback = set_capture_affinity(root.winfo_id(), wanted)  # confirm it survived being shown
    print(f"OVERLAY_VISIBLE t={time.time():.3f} affinity=0x{readback:02x} answer_chars={len(SAMPLE_ANSWER)}", flush=True)

    if args.auto_paste is not None:
        def auto_paste() -> None:
            copy_answer()
            root.focus_force()
            paste_box.focus_force()
            root.after(300, lambda: (press_ctrl_v(), print(f"OVERLAY_PASTED t={time.time():.3f}", flush=True)))

        root.after(int(args.auto_paste * 1000), auto_paste)
    if args.duration is not None:
        root.after(int(args.duration * 1000), root.destroy)

    root.mainloop()
    return 0


if __name__ == "__main__":
    sys.exit(main())
