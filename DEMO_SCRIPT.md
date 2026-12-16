# Demo script: 3 minutes for a professor

**The one sentence to land:** *"AI tools can sit invisibly on top of a remote exam or interview, where screen sharing can't see them. Integrity Agent shows a reviewer, in plain English, what happened during the session, without recording anything private. Hidden overlays like Cluely are the first thing it catches."*

**Be upfront about one thing:** the demo uses a *stand-in* window (`tools/test_overlay.py`), not the real Cluely. It hides itself from screen sharing with the same Windows feature the real tools use. That is why the dashboard says `python.exe`. Say this before the professor asks; it makes the rest more believable, not less.

## Before they arrive (10 minutes, do it every time)

- [ ] **Rehearse the screen share once, for real.** This is the one thing nobody has verified by hand yet. Share your screen in Zoom or Teams to a second device (phone or another laptop), open the overlay, and confirm it does **not** appear there. If it does, do not demo.
- [ ] **Clean slate.** Stop the server (Ctrl+C), delete `data\integrity.db*`, start it again with `python -m server`. The sessions list is then empty and the demo session is the only one.
- [ ] **Quiet desktop.** Close Discord, Slack, games and anything else noisy. Turn on Windows "Do not disturb" so no notification pops up on screen.
- [ ] **VS Code open and maximized** on an empty untitled file (this is where you paste).
- [ ] **Two terminals ready**, both in the project folder with `.venv` active: one for the server (already running), one for the agent. Plain `python` on this PC is now 3.15 without the packages, so the agent fails with "No module named psutil" unless `.venv` is active.
- [ ] **Dashboard open** at http://127.0.0.1:8000 in a browser.
- [ ] **Backup:** a screen recording of one successful run, in case the laptop misbehaves.

**Staging, in person (recommended):** the laptop faces the professor. A second device is in the Zoom/Teams call and shows what the *interviewer* sees. The professor watches the laptop (overlay and dashboard) and the second device (no overlay) side by side.
**Staging, remote:** the professor joins your call. Share your whole screen for the overlay part; when the flag appears, switch to sharing the browser window with the dashboard. (The dashboard only opens on this laptop, by design.)

## The run

| Time | You do | You say | They see |
|------|--------|---------|----------|
| 0:00 | Nothing yet. | "Remote interviews and exams have a new problem: overlay apps that read the screen, ask an AI for the answer and show it to the candidate. Screen sharing can't see them, so the interviewer can't either." | |
| 0:25 | Dashboard: click **New session**. Copy the agent command. Paste it into the agent terminal. | "The candidate starts our agent for the session. It prints exactly what it records before it starts monitoring. In the real product there is an explicit consent screen first; in this prototype that notice is the consent step." | The consent notice in the terminal. Dashboard goes **Waiting**, then **Live / All clear**. |
| 0:55 | Start the screen share (second device, or the call). Show VS Code. | "This is what the interviewer sees: a normal desktop, nothing suspicious." | Normal desktop on the share. |
| 1:20 | Run `python tools/test_overlay.py`. | "Now the candidate opens a hidden assistant. It's on my screen, but look at the interviewer's view." | Overlay visible on the laptop, **absent** on the shared view. |
| 1:40 | Dashboard (side screen or after switching the share). | "Within a couple of seconds the reviewer gets this." | A **High** flag: *A window hidden from screen sharing opened*. |
| 1:55 | In the overlay, copy the sample answer. Paste it into VS Code with Ctrl+V. | "Now the candidate pastes the AI's answer into the editor." | The flag updates: *followed by a large paste*, 1,294 characters, with the timing. |
| 2:15 | Click the session to open the review page. Read the explanation aloud. | "The reviewer gets a plain-English reason, not a score. It also says to check whether the app was expected, because a few legitimate apps hide windows. The decision stays with a person." | Timeline, flag, explanation, **All activity** list. |
| 2:40 | Point at **All activity**. | "Look at what we have: app names, times and the *length* of the paste. It does show which apps were in front, so it is metadata, but there is no content: no screenshots, no keystrokes, no clipboard text, no camera or microphone." | The raw events: app names and times, no content. |
| 2:55 | **Bonus, if there's time:** close the agent terminal. | "And if the candidate just turns the monitor off..." | About 15 seconds later: **High, Monitoring stopped**. |
| 3:00 | Click **End session**. | "Sessions only, consented, high-stakes moments only. That's the product." | |

## Questions they will ask (and honest answers)

- **"What if a student just doesn't run it?"** The session stays on **Waiting** and the reviewer sees that nothing connected. Killing the agent mid-session raises *Monitoring stopped*. Requiring it is a policy choice for the institution.
- **"What if they open the hidden tool *before* starting the agent?"** It's still caught. The agent looks at every window the moment it starts, and the flag then reads *"was already open when monitoring began"* instead of *"opened"*. Checked: flagged about half a second after the agent started. Good one to show live if they push.
- **"What if they run a doctored copy of the agent?"** The prototype trusts the agent: someone who wrote a fake one that sends heartbeats and reports nothing would not be caught. Making the agent signed and tamper-resistant is exactly what the production version is for. Don't claim it's tamper-proof.
- **"Will it raise false alarms?"** Some legitimate apps hide windows (password managers, for example). The flag says so and points the reviewer at the app name. It flags for human review; it never fails anyone by itself. Only Zoom and Teams are allowed to hide windows, and only the real ones. We have only tested on one machine (no false alarms at baseline there), so the real rate is something a pilot has to measure. Don't quote a number.
- **"Can't they just rename the program?"** No, and this is a good one to show live: run `python tools/test_overlay.py --as chrome.exe`. It's the same overlay calling itself Chrome, and the dashboard says *"An app calling itself chrome.exe opened a window hidden from screen sharing"*. The agent asks Windows who signed the program, and renaming a file doesn't change that. The check happens on their laptop; only the yes/no answer is sent.
- **"What does it record?"** App names, whether a window is hidden from capture (and whether the app hiding it is genuine), paste *lengths*, and timestamps. Never screenshots, keystroke content, clipboard text, camera or microphone. The server also drops any field it doesn't expect.
- **"Is it the real Cluely?"** No, a stand-in using the same Windows feature. The detection is by *behavior* (hiding from capture), not by name, so it doesn't depend on knowing every tool in advance. The name list for known apps (Cluely, Interview Coder) still needs checking against real installs.
- **"What about a second phone or laptop?"** Not covered by this prototype: it watches the machine it runs on.
- **"Mac? Students with screen readers?"** Windows first, Mac before pilots. Per-student allowlists for assistive tools are planned and not built yet.
- **"Can they paste with the mouse?"** The prototype only sees Ctrl+V and Shift+Insert. Better not to volunteer it, but don't deny it if asked.
- **"Who sees the data?"** Prototype: this laptop only. Production: the reviewer's organization, with retention limits. Don't promise details that aren't built.

## If something goes wrong

| Problem | Fix |
|---------|-----|
| Dashboard stays on **Waiting** | The agent command wasn't pasted whole, or the agent terminal closed. Click **New session** and paste the new command. |
| Agent exits with "No module named psutil" (or similar) | The virtual environment isn't active, so plain `python` (now 3.15, no packages) ran. Run `.\.venv\Scripts\Activate.ps1`, or start it as `.\.venv\Scripts\python.exe -m agent.main ...`. |
| `Activate.ps1` is blocked | `Set-ExecutionPolicy -Scope Process Bypass`, then activate again. |
| Old sessions with red flags in the list | Stop the server, delete `data\integrity.db*`, start it again (the clean-slate step). |
| Overlay doesn't flag | Check the agent terminal is still running. `python -m agent.main --dry-run` shows every event it sees without a server. |
| A stray flag from another app | Info notes are hidden by default; only High and Suspicious flags show. Close the noisy app and start a new session. |
| Everything breaks | Play the backup recording and walk through the dashboard on it. |

Between demos, click **New session**; no restart needed.

## Rehearsal checklist (the plan's success criteria, still to do by hand)

- [ ] Overlay confirmed invisible in a real Zoom/Teams share
- [ ] A live 15-minute honest session (VS Code and a browser) with no High flags
- [ ] Start from a fresh restart to a running demo in under 2 minutes, timed with a stopwatch
- [ ] Say the whole script out loud once, with a timer. Cut anything past 3 minutes.
