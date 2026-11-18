"""Known-app detector: compares running processes against the signatures list.

Privacy choice: the agent compares the process list *locally* and only reports
the processes that match a known cheating tool. It never uploads the full list
of what is running on the candidate's computer.

The server re-checks every `process_seen` event against its own signatures
(`server/rules.py`), so the server stays the source of truth for what counts as
a flag; this local filter just keeps unrelated data off the wire.
"""
from __future__ import annotations

from typing import Callable, Iterable, List, Optional, Set, Tuple

from agent.events import PROCESS_SEEN, Detection

# (pid, executable name, creation time) for one process.
ProcessInfo = Tuple[int, Optional[str], float]


def list_processes() -> Iterable[ProcessInfo]:
    import psutil

    for proc in psutil.process_iter(["pid", "name", "create_time"]):
        info = proc.info
        yield info["pid"], info.get("name"), info.get("create_time") or 0.0


class KnownProcessDetector:
    def __init__(self, names: Set[str], list_processes: Callable[[], Iterable[ProcessInfo]] = list_processes):
        self._names = {n.lower() for n in names}
        self._list_processes = list_processes
        # (pid, create_time) identifies one process even if Windows reuses the pid later.
        self._reported: Set[Tuple[int, float]] = set()

    def poll(self) -> List[Detection]:
        detections: List[Detection] = []
        running: Set[Tuple[int, float]] = set()
        for pid, name, created in self._list_processes():
            if not name or name.lower() not in self._names:
                continue
            key = (pid, created)
            running.add(key)
            if key in self._reported:
                continue
            self._reported.add(key)
            detections.append(Detection(PROCESS_SEEN, {"process_name": name, "pid": pid}, urgent=True))
        self._reported &= running  # forget processes that exited
        return detections
