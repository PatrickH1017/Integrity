# Integrity Agent: demo prototype

A lightweight Windows agent that detects AI cheating tools (invisible overlays like Cluely and Interview Coder) during a
monitored session, plus a dashboard that shows a reviewer an explainable timeline of flags. Everything runs on one laptop.

**Guardrail:** sessions only, always consented, minimal data. The agent records app names, whether a window is hidden from
screen capture, paste *lengths*, and timestamps. Never screenshots, keystrokes, clipboard text, camera or microphone.
The full product plan is in [integrity-agent-plan.md](integrity-agent-plan.md); working agreements are in [CLAUDE.md](CLAUDE.md).

## Quick start (Windows, PowerShell)

```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1          # if blocked: Set-ExecutionPolicy -Scope Process Bypass
pip install -r requirements-dev.txt
```

**Run the demo** (three terminals, all with the venv active):

| # | Terminal | Command | What happens |
|---|----------|---------|--------------|
| 1 | Backend | `python -m server` | Dashboard at http://127.0.0.1:8000 (this laptop only) |
| 2 | Browser | open http://127.0.0.1:8000, click **New session** | Shows the exact agent command, with the session's secret token |
| 3 | Agent | paste that command (`python -m agent.main --session ... --token ...`) | Session turns **Live / All clear** on the dashboard |
| 4 | Overlay | `python tools/test_overlay.py` | A window that hides itself from screen capture |

Then copy the sample answer in the overlay, press **Ctrl+V** in VS Code (or anywhere), and watch the dashboard:
*"A window hidden from screen sharing opened, followed by a large paste"*. Click **End session** and the agent stops itself. Showing this to someone? Follow the timed script in [DEMO_SCRIPT.md](DEMO_SCRIPT.md).

Other things to try:

| Try | How | Expected |
|-----|-----|----------|
| See what the agent sees, no server | `python -m agent.main --dry-run` | Events printed as they happen |
| Known-app rule with a harmless app | `$env:INTEGRITY_SIGNATURES="tools/test_signatures.json"; python -m server`, then open Notepad | "Known cheating app running: Notepad (test)" |
| Tamper flag | Close the agent window mid-session (or kill it) | "Monitoring stopped" about 15 s later |
| Record a real session for a test | add `--record recordings/my-session.jsonl` to the agent command | Becomes a fixture (see `tests/helpers.py`) |

## Tests

```powershell
python -m pytest                                  # 84 tests, seconds; no Windows needed for the rules
python tools/e2e_check.py                         # real server + agent + overlay, about 2 minutes
python tools/e2e_check.py --agent-exe dist\integrity-agent.exe   # same, against the packaged agent
```

Package the agent as a single program: `powershell -File tools\build_agent.ps1` creates `dist\integrity-agent.exe` (about 7 MB).
Run it exactly like the Python version: `integrity-agent.exe --server http://127.0.0.1:8000 --session ... --token ...`.

### Success criteria before showing a professor

| Criterion | Status |
|-----------|--------|
| Hidden test window flagged within 2 s, 10 out of 10 | Measured by `e2e_check`: 0.08 to 1.2 s, 10/10 (source and .exe) |
| Hidden window plus paste appears as one flag with correct timing | Measured by `e2e_check` and by `tests/test_rules.py` |
| Closing the agent mid-session produces a monitoring-stopped flag | Measured: flag 9 to 14 s after the kill (rule: 15 s of silence) |
| Dashboard updates within 5 s without a manual refresh | Flag reaches the server in about 1 s, dashboard polls every 2 s; watched live in the browser. Not yet timed with a stopwatch |
| Zero flags in a 15-minute honest session (VS Code and a browser) | Rule is tested on a recorded honest session (`tests/fixtures/honest_session.json`). **Do a live run yourself.** Apps outside the allowed list only add grey *info notes*, which never change the risk level |
| Setup from a fresh restart under 2 minutes | **Not measured.** Needs a stopwatch run |
| Overlay really invisible in a Zoom/Teams screen share | **Check by hand.** The agent proves the Windows setting is on; only a real share proves the *effect* |

## How it works

```
Candidate laptop                                         Reviewer (same laptop for the demo)
 agent ── watches windows, apps, pastes, focus ──┐
   │  batches of events every 2 s (urgent ones    │     dashboard (browser)
   │  immediately), heartbeat every 5 s           ▼          ▲  polls every 2 s
   └────────────── POST /api/sessions/{id}/events ──► ingest API ──► rules ──► SQLite
                      (X-Invite-Token header)               stores events, re-evaluates, writes flags
```

Events are raw facts; flags are conclusions. After every batch (and every 2 s while a session is live) the server re-runs
the rules over *all* of a session's events and makes the stored flags match, so a rule change also fixes history.

| Endpoint | Purpose |
|----------|---------|
| `POST /api/sessions` | Create a session; returns `id` and the secret `invite_token` |
| `POST /api/sessions/{id}/events` | Agent sends events (needs `X-Invite-Token`); 409 once the session has ended |
| `POST /api/sessions/{id}/end` | Reviewer ends the session; the agent notices and stops |
| `GET /api/sessions/{id}/flags` | Dashboard polls this: session summary plus flags |
| `GET /api/sessions`, `GET /api/sessions/{id}/events` | Session list; raw activity (heartbeats hidden unless asked) |
| `GET /api/signatures` | Known-tool list; the agent downloads it at start-up |
| `GET /sessions`, `GET /sessions/{id}` | Dashboard pages. Interactive API docs at `/docs` |

Detection rules (thresholds are in `server/rules_config.json`, restart the server after editing):

| Flag | Trigger | Severity |
|------|---------|----------|
| A window hidden from screen sharing opened | Capture-excluded window from an app not on the allowed list | High |
| ...followed by a large paste | Paste of 300+ chars within 60 s after it (added to that same flag) | High |
| Known cheating app running | Process matches `server/signatures.json` | High |
| Large paste | 500+ chars, not already part of a hidden-window flag | Suspicious |
| Monitoring stopped | No signal from the agent for 15+ s while live (or until the session was ended) | High |
| Switched to an app not on the allowed list | Foreground app outside the allowed list | Info |

Risk: **High** if any High flag; **Medium** if 2+ Suspicious; **Low** if 1 Suspicious; otherwise **All clear**.

## Code tour: what each file does and why

**Agent** (`agent/`), runs on the candidate's laptop

| File | What it does | Why it exists |
|------|--------------|---------------|
| `winapi.py` | Every Windows call (window list, display affinity, hooks, clipboard length) with typed `ctypes` declarations | The one file a security reviewer needs to read. Detectors hold decisions; this holds the questions asked of Windows |
| `detectors/windows.py` | Once a second: lists visible windows, reports any whose display affinity is not normal, once per window | The core wedge: invisible overlays hide with `SetWindowDisplayAffinity`, and Windows lets anyone read it back |
| `detectors/processes.py` | Every 2 s: compares running processes to the signatures; reports only matches | Privacy: the full process list never leaves the laptop |
| `detectors/focus.py` | Windows event hook for "foreground window changed"; reports app changes | Context for the timeline; cheap and exact |
| `detectors/paste.py` | Keyboard hook recognises Ctrl+V / Shift+Insert; a worker asks Windows for the clipboard *length* | Paste size is the signal; the text is never copied into Python |
| `sender.py` | Buffers events, sends batches, heartbeat thread, retry with backoff, stop on "session ended" | Reliability: a network blip delays evidence but never loses or alters it |
| `events.py`, `config.py` | Event type names and the `Detection` record; settings and signature loading (server first, bundled copy as fallback) | Shared vocabulary; signatures can update without a new build |
| `main.py` | Starts everything, prints the consent notice, handles Ctrl+C / window close / shutdown, exits cleanly | Entry point (also what PyInstaller packages) |

**Backend** (`server/`)

| File | What it does | Why |
|------|--------------|-----|
| `rules.py` | Pure functions: events in, plain-English flags out. No database, clock or network | Testable without Windows; the product's judgment lives here |
| `schemas.py` | Request validation and the per-event-type field whitelist | Enforces "metadata only" on the server even if an agent misbehaves |
| `db.py` | SQLite tables `sessions`, `events`, `flags`; placeholders-only queries; flag sync | Same SQL ideas as the production Postgres schema |
| `service.py` | Ties DB and rules together: create, ingest, end, refresh flags, build views | Keeps `app.py` thin and the behaviour testable |
| `app.py`, `__main__.py` | FastAPI routes, security headers, background watcher, `python -m server` | Watcher notices a silent agent even if nobody has the dashboard open |
| `signatures.json`, `rules_config.json` | Known tools; thresholds and the allowed-apps list | Tunable without code changes |
| `templates/`, `static/` | Dashboard pages (Jinja2), stylesheet, ~190 lines of JavaScript that polls and redraws | No front-end framework. Agent-supplied text is only ever shown as plain text |

**Tools and tests**

| File | What it does |
|------|--------------|
| `tools/test_overlay.py` | The invisible test window with a copyable sample answer; `--visible` is the control case |
| `tools/e2e_check.py` | Automated check of the success criteria with the real server, agent and overlay |
| `tools/build_agent.ps1`, `tools/test_signatures.json` | Package the agent; signatures file that lets Notepad stand in for a cheating app |
| `tests/test_rules.py` | Rules against recorded sessions (including the honest one) and edge cases |
| `tests/test_api.py` | API, tokens, whitelist, time-based flags (with a fake clock), dashboard security |
| `tests/test_agent.py`, `tests/test_contract.py` | Detector logic with fake Windows data, sender retry/stop behaviour; agent and server agree on the event format |
| `tests/make_fixtures.py`, `tests/fixtures/` | Generates and holds the recorded event files |

## Decisions I made that you may want to change

1. **Built on Python 3.10, not 3.12.** Only 3.10.5 was installed when it was written, so the code avoids 3.11+ features. It has since also passed all 84 tests and the end-to-end check on Python 3.15.2 (source agent). The packaged `.exe` has only been built and tested on 3.10. Nothing in the code needs 3.12 specifically.
2. **The agent only reports processes that match the signatures** (`process_seen`), instead of every new process. The plan says the agent compares against the signatures; this also keeps the full process list off the wire. The server re-checks every event.
3. **Per-session invite token** (`X-Invite-Token`), as in the plan's schema, so an agent can only write to its own session. There is no reviewer login yet; the server binds to 127.0.0.1 only.
4. **One flag per hidden-window process**, not per window (an overlay that opens three windows is one flag). A big paste *long after* a hidden window opened is not folded in; it gets its own *Large paste* flag.
5. **One allowed-apps list** for both hidden windows and app switches, as in the plan. A video-call app hiding its share toolbar is therefore allowed to hide windows (Zoom and Teams are on the list). Splitting it into two lists is easy if you want that.
6. **Info notes are hidden by default** on the review page ("Show info notes" reveals them) so the flags that matter stay in view.
7. **Urgent events (hidden window, paste, known app) are sent immediately** instead of waiting for the 2-second batch. Otherwise the "within 2 seconds" criterion could not be met.
8. **Paste length counts Windows line breaks as two characters** (`\r\n`), so a pasted 1,265-character text reports 1,294.
9. **The Cluely and Interview Coder process names in `signatures.json` are best guesses** and marked `"verified": false`. Confirm them against real installs before pilots.

## Known limits

* Pastes through a right-click menu or a Paste button are not seen (only the keyboard shortcuts). Keyboard hooks can trip antivirus heuristics; the production agent needs code signing, and the packaged .exe has not been tested against Defender SmartScreen or third-party antivirus.
* Not in the prototype (not in the demo scope): self-deleting after the session, exam question tracking (`answer_focus`), AI-traffic detection, accommodations, PDF export, retention jobs, reviewer login, Mac agent.
* The agent is Windows-only; a Windows-less machine can still run the server and all rule tests.
