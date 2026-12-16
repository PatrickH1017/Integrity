"""Is this program really the app its name says it is?

A file name proves nothing: anyone can rename their overlay to `chrome.exe`. A digital signature is
different. Software companies sign their programs, Windows can tell us who signed a file, and renaming
the file does not change the answer. So when an app with a well-known name hides a window, we ask
Windows who signed it and compare that to who should have:

    chrome.exe signed by "Google LLC"                  -> it really is Chrome
    chrome.exe signed by "Python Software Foundation"  -> it is something else, renamed
    chrome.exe not signed at all                       -> it is something else

Privacy: all of this happens on the candidate's computer. The only thing sent to the server is the
answer (`verified`: 1 or 0). The file's path, which usually contains the person's name, never leaves.
"""
from __future__ import annotations

import os
import subprocess
from typing import Callable, Dict, FrozenSet, Optional

# Lower-case program name -> the signer names we accept for it, exactly as Windows reports them.
EXPECTED_SIGNERS: Dict[str, FrozenSet[str]] = {
    "chrome.exe": frozenset({"Google LLC"}),
    "msedge.exe": frozenset({"Microsoft Corporation"}),
    "firefox.exe": frozenset({"Mozilla Corporation"}),
    "brave.exe": frozenset({"Brave Software, Inc."}),
    "code.exe": frozenset({"Microsoft Corporation"}),
    "code - insiders.exe": frozenset({"Microsoft Corporation"}),
    "zoom.exe": frozenset({"Zoom Video Communications, Inc.", "Zoom Communications, Inc."}),
    "teams.exe": frozenset({"Microsoft Corporation"}),
    "ms-teams.exe": frozenset({"Microsoft Corporation"}),
    "powershell.exe": frozenset({"Microsoft Windows"}),
    "pwsh.exe": frozenset({"Microsoft Corporation"}),
    "cmd.exe": frozenset({"Microsoft Windows"}),
    "explorer.exe": frozenset({"Microsoft Windows"}),
}

# Prints the signer's name, and only if Windows says the signature is valid.
_WHO_SIGNED_IT = (
    "$s = Get-AuthenticodeSignature -LiteralPath $env:INTEGRITY_CHECK_FILE; "
    "if ($s.Status -eq 'Valid') { $s.SignerCertificate.GetNameInfo('SimpleName', $false) }"
)


def exe_path(pid: int) -> Optional[str]:
    """Full path of the program a process is running, or None if Windows won't tell us."""
    try:
        import psutil

        return psutil.Process(pid).exe() or None
    except Exception:
        return None


def signer_of(path: str) -> Optional[str]:
    """Who validly signed this file, or None if it is unsigned, tampered with, or the check failed."""
    system_root = os.environ.get("SystemRoot", r"C:\Windows")
    powershell = os.path.join(system_root, "System32", "WindowsPowerShell", "v1.0", "powershell.exe")
    # PSModulePath is dropped because the value PowerShell 7 sets stops Windows PowerShell loading this command.
    env = {key: value for key, value in os.environ.items() if key.upper() != "PSMODULEPATH"}
    # The path goes in as an environment variable, never as part of the command, so a file with a
    # nasty name cannot inject commands of its own.
    env["INTEGRITY_CHECK_FILE"] = path
    try:
        result = subprocess.run(
            [powershell, "-NoProfile", "-NonInteractive", "-Command", _WHO_SIGNED_IT],
            env=env, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=8,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
    except (OSError, subprocess.SubprocessError):
        return None
    return result.stdout.strip() or None


class AppVerifier:
    """Call it with a process id and name. It answers:

    True   the program is signed by the company that makes this app
    False  it is not, or we could not confirm it (being unsure never counts as genuine)
    None   not a name we know, so there is nothing to check
    """

    def __init__(
        self,
        exe_path: Callable[[int], Optional[str]] = exe_path,
        signer_of: Callable[[str], Optional[str]] = signer_of,
    ):
        # Both lookups are parameters so tests can feed fake answers without Windows.
        self._exe_path = exe_path
        self._signer_of = signer_of

    def __call__(self, pid: int, process_name: str) -> Optional[bool]:
        expected = EXPECTED_SIGNERS.get(process_name.lower())
        if expected is None:
            return None
        path = self._exe_path(pid)
        if not path:
            return False
        return self._signer_of(path) in expected
