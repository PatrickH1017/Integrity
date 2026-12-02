# Integrity Agent — project context

Read this first. The full plan is in `integrity-agent-plan.md` (exported from the living plan doc).

## The founder
- Senior computer science student. Strong in Java, comfortable-ish in Python. Learning Rust for production.
- Develops on **Windows**. No Mac yet (Mac builds will use GitHub Actions macOS runners).
- Wants to know the codebase "like the back of my hand" but needs speed: **Claude writes the code, the founder reviews every piece, runs it on Windows, and owns all design decisions.** Explain each file: what it does and why. If the founder can't explain a piece back, slow down.
- Priorities, in order: security, reliability, usability, speed. No fixed deadlines; move as fast as possible.

## What we're building
- **Vision:** the trust layer for work and assessment in an AI world: proving what was done, by whom, and how.
- **Stage 1 (now):** a lightweight desktop agent that detects AI cheating tools (e.g. invisible overlays like Cluely and Interview Coder) during remote interviews and exams, plus a dashboard that shows reviewers an explainable timeline of flags.
- **Markets:** hiring first (remote engineering interviews), professional certification second, online university programs third. Campus professors are the first demo audience.
- **Guardrail:** sessions only, always consented, high-stakes moments only, minimal data. Never continuous workplace monitoring. Never screenshots, keystroke content, clipboard text, camera, or microphone.

## Current step: the demo prototype (everything on one Windows laptop)
- Agent: Python 3.12, `ctypes` for Windows system calls, `psutil` for processes.
- Backend: FastAPI + SQLite. Dashboard: server-rendered Jinja2 HTML + a little JS polling.
- Tests: `pytest` with recorded event files. Packaging: PyInstaller single .exe.
- Detections: windows excluded from screen capture (Windows display affinity), known cheating apps (signatures JSON), paste size (count only), foreground app changes, agent heartbeat gaps.
- Event format, endpoints, detection rules, thresholds, success criteria, demo script and folder structure: see "Demo prototype plan" in the plan.

### Build order
1. Project skeleton, README, `tools/test_overlay.py` (a window that hides itself from capture)
2. Hidden-window detector; prove it catches the test overlay
3. Process, paste and focus detectors
4. Backend: event intake, database, detection rules, with tests
5. Dashboard: sessions list and session review timeline
6. Package as .exe and run the full demo script

### Architecture (text version of the diagram)
Candidate laptop: desktop agent (watches windows, apps, network, paste, focus) → sends events to → Ingest API (checks invite token) → Flag engine (matches signatures and rules, writes plain-English flags) → Postgres/SQLite (sessions, events, flags) ← Dashboard (reviewer: invite, live view, timeline, PDF). Agent pulls signature updates from the API.

## Key decisions (see the decision log in the plan)
- Python prototype agent; Rust + Tauri for the production agent.
- Windows first, Mac before pilots.
- Monitor, never lock down; work alongside Respondus / Safe Exam Browser.
- Windows app runs without installing, deletes itself after the session.
- Question tracking for exams: the focused answer box (accessibility APIs), falling back to page, then time window.
- Rejected: in-app exam browser; screenshots at flag time.

## Prototype status (added 2026-11-18)
- All six build-order steps are implemented and tested; see `README.md` for how to run it, the file-by-file code tour, the success-criteria table, and "Decisions I made that you may want to change" (the founder has not reviewed those yet).
- Dev environment: Python 3.10.5 (what `.venv/` uses) and 3.15.2 (plain `python` on PATH) are installed; the plan says 3.12. Tests and e2e pass on both; the packaged exe was only built on 3.10. Use the venv for the project; `python -m pytest` (86 tests) and `python tools/e2e_check.py` (real server + agent + overlay) are the checks to run after any change. Server runs with `python -m server`, agent with `python -m agent.main`.
- Still to do by hand: Zoom/Teams share check, a live 15-minute honest session, the fresh-restart timing, and confirming the Cluely / Interview Coder process names in `server/signatures.json`.
- Git: `Integrity/` is its own repo (`git init` run by the founder on 2026-11-18), on branch `master`, with two commits (the prototype, then the already-open-hidden-window fix plus `DEMO_SCRIPT.md`). The Windows home folder is also a git repo that contains this folder; always run git from inside `Integrity/`. The founder makes the commits; commit only when asked.

## Living documents (owned by the founder on claude.ai)
- Plan doc: https://claude.ai/artifact/PdvZQgdkDLii5kbLqoSmEZ
- Clickable design mockups: https://claude.ai/artifact/9thtgDUYRhth6bWt1byuVN
These links open only for the founder's account; `integrity-agent-plan.md` is the copy to work from in code.
