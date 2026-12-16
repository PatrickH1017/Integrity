"""Detection rules: turn raw events into plain-English flags a reviewer can read.

This file is deliberately *pure*: no database, no clock, no network. You give
`evaluate()` a list of events (and the current time) and get back the flags.
That is what lets `tests/test_rules.py` replay recorded sessions without Windows
or a running server.

Events vs flags (from the plan): events are raw facts ("window 4411 is hidden
from capture"); flags are conclusions a person reads ("A window hidden from
screen sharing opened"). The server stores both, and re-evaluates *all* events of
a session whenever new ones arrive, so improving a rule later also fixes history.

The rules (thresholds live in `rules_config.json`):
  * hidden window ......... High        any capture-excluded window, unless the app is on the `allowed_to_hide`
                                        list AND the agent verified the program is signed by that app's maker
      + large paste ....... High        a paste of 300+ chars within 60 s after it is added to that same flag
  * known cheating app .... High        process matches the signatures list
  * large paste ........... Suspicious  500+ chars, not already explained by a hidden-window flag
  * monitoring stopped .... High        no signal from the agent for 15+ s while the session is live
  * app switch ............ Info        foreground app is not on the allowed list

Risk level: High if any High flag; Medium if 2+ Suspicious; Low if 1 Suspicious; otherwise Clean.
No rule ever decides that someone cheated: flags are signals for a human reviewer.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Dict, FrozenSet, Iterable, List, Optional, Tuple

HIGH, SUSPICIOUS, INFO = "high", "suspicious", "info"

RISK_TEXT = {
    None: "No data yet",
    "clean": "All clear",
    "low": "Low risk",
    "medium": "Medium risk",
    "high": "High risk",
}

CATEGORY_TEXT = {
    "ai_overlay": "an AI assistant built to stay invisible during screen sharing",
    "ai_chat": "an AI chat assistant",
    "remote_access": "a remote-access tool that lets someone else see or control the computer",
    "test": "a test entry used to demonstrate this rule",
}

REASON_TEXT = {
    "user_closed": "the candidate closed it",
    "console_closed": "its window was closed",
    "system_shutdown": "the computer was shutting down or logging off",
    "session_ended": "the session ended",
}


# --- Data the rules work with ------------------------------------------------

@dataclass(frozen=True)
class Event:
    id: int
    occurred_at: datetime  # timezone-aware, UTC
    type: str
    data: Dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class Flag:
    key: str            # stable identity, e.g. "hidden_window:42": lets the server update a flag instead of duplicating it
    occurred_at: datetime
    flag_type: str
    severity: str
    title: str
    explanation: str
    event_ids: Tuple[int, ...]


@dataclass(frozen=True)
class Signature:
    tool_name: str
    category: str
    process_names: FrozenSet[str]  # lower-case executable names


@dataclass(frozen=True)
class RuleConfig:
    hidden_window_paste_chars: int = 300
    hidden_window_paste_window_seconds: int = 60
    large_paste_chars: int = 500
    heartbeat_gap_seconds: int = 15
    allowed_apps: FrozenSet[str] = frozenset()     # lower-case names: switching to these raises no note
    allowed_to_hide: FrozenSet[str] = frozenset()  # lower-case names: these may hide windows, if verified

    @classmethod
    def from_dict(cls, raw: Dict[str, Any]) -> "RuleConfig":
        defaults = cls()
        return cls(
            hidden_window_paste_chars=int(raw.get("hidden_window_paste_chars", defaults.hidden_window_paste_chars)),
            hidden_window_paste_window_seconds=int(
                raw.get("hidden_window_paste_window_seconds", defaults.hidden_window_paste_window_seconds)),
            large_paste_chars=int(raw.get("large_paste_chars", defaults.large_paste_chars)),
            heartbeat_gap_seconds=int(raw.get("heartbeat_gap_seconds", defaults.heartbeat_gap_seconds)),
            allowed_apps=frozenset(str(a).lower() for a in raw.get("allowed_apps", [])),
            allowed_to_hide=frozenset(str(a).lower() for a in raw.get("allowed_to_hide", [])),
        )

    @classmethod
    def load(cls, path: Path) -> "RuleConfig":
        return cls.from_dict(json.loads(Path(path).read_text(encoding="utf-8")))


def parse_signatures(document: Dict[str, Any]) -> List[Signature]:
    return [
        Signature(
            tool_name=str(tool["tool_name"]),
            category=str(tool.get("category", "other")),
            process_names=frozenset(str(n).strip().lower() for n in tool.get("process_names", []) if str(n).strip()),
        )
        for tool in document.get("tools", [])
    ]


def load_signatures(path: Path) -> Tuple[Dict[str, Any], List[Signature]]:
    """Return (the raw document, parsed signatures). The raw document is what the agent downloads."""
    document = json.loads(Path(path).read_text(encoding="utf-8"))
    return document, parse_signatures(document)


# --- Small helpers -----------------------------------------------------------

def _proc(event: Event) -> str:
    return str(event.data.get("process_name") or "unknown")


def _int(value: Any) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        return 0


def _allowed(process_name: str, config: RuleConfig) -> bool:
    return process_name.lower() in config.allowed_apps


def _may_hide(event: Event, config: RuleConfig) -> bool:
    """Both have to be true: the app is one that may hide windows, and it really is that app.

    A name alone proves nothing (anyone can rename a file to zoom.exe), so a missing `verified` means no.
    """
    return _proc(event).lower() in config.allowed_to_hide and event.data.get("verified") == 1


def _plural(count: int, word: str) -> str:
    return f"{count} {word}" if count == 1 else f"{count} {word}s"


def format_duration(seconds: float) -> str:
    """'42 seconds', '3 minutes 5 seconds', '1 hour 2 minutes'."""
    total = int(round(seconds))
    if total < 60:
        return _plural(total, "second")
    minutes, secs = divmod(total, 60)
    if minutes < 60:
        return _plural(minutes, "minute") + (f" {_plural(secs, 'second')}" if secs else "")
    hours, minutes = divmod(minutes, 60)
    return _plural(hours, "hour") + (f" {_plural(minutes, 'minute')}" if minutes else "")


def _after(seconds: float) -> str:
    return "less than a second later" if seconds < 1 else f"{format_duration(seconds)} later"


def _after_start(seconds: float) -> str:
    return ("less than a second after monitoring began" if seconds < 1
            else f"{format_duration(seconds)} after monitoring began")


# --- Rule 1: hidden windows (+ the paste that follows) ------------------------

@dataclass
class _HiddenGroup:
    process_name: str
    pid: Any
    windows: List[Event]
    pastes: List[Tuple[Event, float]] = field(default_factory=list)  # (paste, seconds after the window opened)


def _hidden_window_flags(events: List[Event], config: RuleConfig) -> Tuple[List[Flag], set]:
    # One group per running instance of an app, so an overlay that opens three windows is one flag.
    groups: Dict[Tuple[str, Any], _HiddenGroup] = {}
    for event in events:
        if event.type != "window_capture_excluded":
            continue
        if _may_hide(event, config):
            continue
        name = _proc(event)
        key = (name.lower(), event.data.get("pid"))
        group = groups.setdefault(key, _HiddenGroup(name, event.data.get("pid"), []))
        group.windows.append(event)

    # Attach each big-enough paste to the hidden window that opened most recently before it.
    claimed: set = set()
    window_span = timedelta(seconds=config.hidden_window_paste_window_seconds)
    for paste in events:
        if paste.type != "paste" or _int(paste.data.get("chars")) < config.hidden_window_paste_chars:
            continue
        best: Optional[Tuple[datetime, _HiddenGroup]] = None
        for group in groups.values():
            for window in group.windows:
                if window.occurred_at <= paste.occurred_at <= window.occurred_at + window_span:
                    if best is None or window.occurred_at > best[0]:
                        best = (window.occurred_at, group)
        if best is not None:
            opened_at, group = best
            group.pastes.append((paste, (paste.occurred_at - opened_at).total_seconds()))
            claimed.add(paste.id)

    flags = []
    for group in groups.values():
        first = group.windows[0]
        distinct_windows = len({w.data.get("window_id") for w in group.windows})
        # The agent marks windows it found hidden at its very first look: the tool was started before
        # monitoring, so saying "opened" would be wrong, and timings are measured from when monitoring began.
        already_open = _int(first.data.get("already_open")) == 1
        hidden_from = ("hidden from screen sharing and screen recording, so an interviewer or a recording "
                       "cannot see it.")
        # `verified` is 0 when the program has a well-known name but isn't signed by that app's maker.
        impostor = first.data.get("verified") == 0
        if impostor:
            advice = (f"The program is named {group.process_name}, but it could not be confirmed as signed by the "
                      "company that makes that app, so it may be a different program that was renamed.")
        else:
            advice = ("Invisible AI assistants such as Cluely and Interview Coder work this way. A few legitimate "
                      "apps (password managers, for example) do too, so check whether this app was expected.")
        if already_open:
            title = (f"An app calling itself {group.process_name} had a window hidden from screen sharing when "
                     "monitoring began" if impostor
                     else "A window hidden from screen sharing was already open when monitoring began")
            text = (f"{group.process_name} (process {group.pid}) already had a window open when monitoring "
                    f"began that is {hidden_from} {advice}")
            when = _after_start
        else:
            title = (f"An app calling itself {group.process_name} opened a window hidden from screen sharing" if impostor
                     else "A window hidden from screen sharing opened")
            text = f"{group.process_name} (process {group.pid}) opened a window that is {hidden_from} {advice}"
            when = _after
        if distinct_windows > 1:
            text += f" It {'had' if already_open else 'opened'} {distinct_windows} such windows."
        if len(group.pastes) == 1:
            paste, delay = group.pastes[0]
            chars = f"{_int(paste.data.get('chars')):,}"
            if already_open:
                text += f" {chars} characters were pasted into {_proc(paste)} {when(delay)}."
            else:
                text += f" It was followed {when(delay)} by a paste of {chars} characters into {_proc(paste)}."
            title += ", followed by a large paste"
        elif group.pastes:
            parts = "; ".join(
                f"{_int(p.data.get('chars')):,} characters into {_proc(p)} ({when(d)})" for p, d in group.pastes)
            lead = f" {len(group.pastes)} large pastes followed" if already_open else f" It was followed by {len(group.pastes)} large pastes"
            text += f"{lead}: {parts}."
            title += ", followed by large pastes"
        flags.append(Flag(
            key=f"hidden_window:{first.id}", occurred_at=first.occurred_at, flag_type="hidden_window",
            severity=HIGH, title=title, explanation=text,
            event_ids=tuple([w.id for w in group.windows] + [p.id for p, _ in group.pastes]),
        ))
    return flags, claimed


# --- Rule 2: known cheating apps ---------------------------------------------

def _known_app_flags(events: List[Event], signatures: Iterable[Signature]) -> List[Flag]:
    by_process = {name: sig for sig in signatures for name in sig.process_names}
    matches: Dict[str, List[Event]] = {}
    tools: Dict[str, Signature] = {}
    for event in events:
        if event.type != "process_seen":
            continue
        sig = by_process.get(_proc(event).lower())
        if sig is not None:
            matches.setdefault(sig.tool_name, []).append(event)
            tools[sig.tool_name] = sig
    flags = []
    for tool_name, hits in matches.items():
        sig, first = tools[tool_name], hits[0]
        what = CATEGORY_TEXT.get(sig.category, "a tool on the watch list")
        flags.append(Flag(
            key=f"known_app:{tool_name.lower()}", occurred_at=first.occurred_at, flag_type="known_app",
            severity=HIGH, title=f"Known cheating app running: {tool_name}",
            explanation=(f"{_proc(first)} was running. It matches {tool_name} on the list of known cheating tools, "
                         f"which is {what}."),
            event_ids=tuple(e.id for e in hits),
        ))
    return flags


# --- Rule 3: large pastes on their own ---------------------------------------

def _large_paste_flags(events: List[Event], config: RuleConfig, claimed: set) -> List[Flag]:
    flags = []
    for event in events:
        chars = _int(event.data.get("chars"))
        if event.type != "paste" or chars < config.large_paste_chars or event.id in claimed:
            continue
        flags.append(Flag(
            key=f"large_paste:{event.id}", occurred_at=event.occurred_at, flag_type="large_paste",
            severity=SUSPICIOUS, title="Large paste",
            explanation=(f"A paste of {chars:,} characters into {_proc(event)}. Large pastes can mean the text was "
                         "prepared elsewhere, for example written by an AI tool. Only the length of the paste is "
                         "recorded, never the text itself."),
            event_ids=(event.id,),
        ))
    return flags


# --- Rule 4: app switches (information only) ---------------------------------

def _foreground_flags(events: List[Event], config: RuleConfig) -> List[Flag]:
    flags = []
    for event in events:
        if event.type != "foreground_changed" or _allowed(_proc(event), config):
            continue
        flags.append(Flag(
            key=f"foreground:{event.id}", occurred_at=event.occurred_at, flag_type="foreground_change",
            severity=INFO, title="Switched to an app not on the allowed list",
            explanation=(f"Focus moved to {_proc(event)}, which is not on this session's allowed list. This is only "
                         "a note on the timeline: switching apps is normal and does not raise the risk level by itself."),
            event_ids=(event.id,),
        ))
    return flags


# --- Rule 5: monitoring stopped ----------------------------------------------

def _monitoring_flags(events: List[Event], config: RuleConfig, ended_at: Optional[datetime],
                      now: Optional[datetime]) -> List[Flag]:
    """A gap of `heartbeat_gap_seconds` or more with no signal from the agent.

    Any event proves the agent was alive, not just heartbeats. A gap in the middle
    of the session means monitoring was interrupted and resumed; a gap at the end
    (measured to the session's end, or to `now` while it is live) means it stopped.
    """
    if not events:
        return []
    threshold = timedelta(seconds=config.heartbeat_gap_seconds)
    flags = []

    def describe_cause(before: Event) -> str:
        if before.type == "agent_stopped":
            reason = REASON_TEXT.get(str(before.data.get("reason")), str(before.data.get("reason") or "unknown reason"))
            return f"The agent reported shutting down ({reason})."
        return ("The agent stopped sending signals without saying why: it may have been force-closed, or the computer "
                "may have slept or lost power.")

    for before, after in zip(events, events[1:]):
        gap = after.occurred_at - before.occurred_at
        if gap >= threshold:
            flags.append(Flag(
                key=f"monitoring_stopped:{before.id}", occurred_at=before.occurred_at,
                flag_type="monitoring_stopped", severity=HIGH, title="Monitoring stopped",
                explanation=(f"No signal from the agent for {format_duration(gap.total_seconds())}, then it resumed. "
                             f"Nothing was monitored in that period. {describe_cause(before)}"),
                event_ids=(before.id, after.id),
            ))

    last = events[-1]
    end = ended_at or now
    if end is not None and end - last.occurred_at >= threshold:
        gap = end - last.occurred_at
        outcome = "It had not resumed when the session ended." if ended_at else "It has not resumed yet."
        flags.append(Flag(
            key=f"monitoring_stopped:{last.id}", occurred_at=last.occurred_at,
            flag_type="monitoring_stopped", severity=HIGH, title="Monitoring stopped",
            explanation=(f"No signal from the agent for {format_duration(gap.total_seconds())}. {outcome} "
                         f"Nothing is being monitored. {describe_cause(last)}"),
            event_ids=(last.id,),
        ))
    return flags


# --- Public API --------------------------------------------------------------

def evaluate(
    events: Iterable[Event],
    config: RuleConfig,
    signatures: Iterable[Signature] = (),
    *,
    ended_at: Optional[datetime] = None,
    now: Optional[datetime] = None,
) -> List[Flag]:
    """All flags for one session, oldest first.

    `ended_at` is when the reviewer ended the session (None while it is live);
    `now` is the current time, used to notice an agent that went silent.
    """
    ordered = sorted(events, key=lambda e: (e.occurred_at, e.id))
    hidden_flags, claimed_pastes = _hidden_window_flags(ordered, config)
    flags = (
        hidden_flags
        + _known_app_flags(ordered, signatures)
        + _large_paste_flags(ordered, config, claimed_pastes)
        + _foreground_flags(ordered, config)
        + _monitoring_flags(ordered, config, ended_at, now)
    )
    flags.sort(key=lambda f: (f.occurred_at, f.key))
    return flags


def risk_level(flags: Iterable[Flag]) -> str:
    flags = list(flags)
    if any(f.severity == HIGH for f in flags):
        return "high"
    suspicious = sum(1 for f in flags if f.severity == SUSPICIOUS)
    if suspicious >= 2:
        return "medium"
    return "low" if suspicious == 1 else "clean"


def describe_event(event_type: str, data: Dict[str, Any]) -> str:
    """One plain-English line for the raw activity list on the review page."""
    proc = str(data.get("process_name") or "unknown")
    if event_type == "session_started":
        return f"Agent started ({data.get('os_version', 'unknown OS')}, {_plural(_int(data.get('display_count')), 'display')})"
    if event_type == "heartbeat":
        return "Agent heartbeat"
    if event_type == "process_seen":
        return f"Watch-list process running: {proc}"
    if event_type == "window_capture_excluded":
        note = ", app could not be verified" if data.get("verified") == 0 else ""
        return f"Window hidden from screen capture: {proc} (window {data.get('window_id')}{note})"
    if event_type == "foreground_changed":
        return f"Switched to {proc}"
    if event_type == "paste":
        return f"Pasted {_int(data.get('chars')):,} characters into {proc}"
    if event_type == "answer_focus":
        return f"Moved to {data.get('question', 'an answer box')}"
    if event_type == "agent_stopped":
        reason = str(data.get("reason") or "unknown")
        return f"Agent stopped ({REASON_TEXT.get(reason, reason)})"
    return event_type
