"""Agent settings and the list of known cheating tools.

The signatures list is a JSON file (`server/signatures.json`). Where the agent
gets it, in order:
  1. `--signatures PATH` if given (used to test the known-app rule with Notepad),
  2. the server's `GET /api/signatures` (so the list can be updated without
     shipping a new agent build),
  3. the copy bundled inside the agent (always present as a fallback).
"""
from __future__ import annotations

import json
import logging
import sys
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Optional, Set, Tuple

AGENT_VERSION = "0.1.0"
DEFAULT_SERVER = "http://127.0.0.1:8000"

log = logging.getLogger("agent")


@dataclass
class AgentConfig:
    server_url: str = DEFAULT_SERVER
    session_id: Optional[str] = None
    token: Optional[str] = None
    signatures_path: Optional[Path] = None
    dry_run: bool = False            # print events instead of sending them
    record_path: Optional[Path] = None  # also append every sent event to this .jsonl file
    show_heartbeats: bool = False    # dry-run output only
    batch_interval: float = 2.0      # send queued events at least this often (seconds)
    heartbeat_interval: float = 5.0
    window_poll_interval: float = 1.0
    process_poll_interval: float = 2.0


def bundled_signatures_path() -> Path:
    """Where the fallback signatures file lives, both in the source tree and inside the .exe."""
    if getattr(sys, "frozen", False):  # running as a PyInstaller .exe
        return Path(getattr(sys, "_MEIPASS", ".")) / "server" / "signatures.json"
    return Path(__file__).resolve().parent.parent / "server" / "signatures.json"


def parse_signature_names(document: dict) -> Set[str]:
    """Lower-cased process names from a signatures document."""
    names: Set[str] = set()
    for tool in document.get("tools", []):
        for name in tool.get("process_names", []):
            if isinstance(name, str) and name.strip():
                names.add(name.strip().lower())
    return names


def fetch_signatures(server_url: str, timeout: float = 3.0) -> Optional[dict]:
    if not server_url.lower().startswith(("http://", "https://")):
        return None
    try:
        with urllib.request.urlopen(f"{server_url.rstrip('/')}/api/signatures", timeout=timeout) as response:
            return json.load(response)
    except Exception as exc:  # noqa: BLE001 - any failure just means "use the fallback"
        log.warning("Could not fetch signatures from the server (%s); using the bundled list.", exc)
        return None


def load_signature_names(config: AgentConfig) -> Tuple[Set[str], str]:
    """Return (process names to watch for, a human-readable note about where they came from)."""
    if config.signatures_path:
        document = json.loads(Path(config.signatures_path).read_text(encoding="utf-8"))
        return parse_signature_names(document), f"file {config.signatures_path}"
    if not config.dry_run:
        document = fetch_signatures(config.server_url)
        if document is not None:
            return parse_signature_names(document), f"server (version {document.get('version', '?')})"
    document = json.loads(bundled_signatures_path().read_text(encoding="utf-8"))
    return parse_signature_names(document), "bundled copy"
