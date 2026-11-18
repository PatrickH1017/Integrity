# Integrity Agent: Product & Build Plan

Nov 17, 2026 · @P

## Overview

Integrity Agent (working name) aims to be the trust layer for work and assessment in an AI world. It starts as a lightweight desktop app that detects AI cheating tools at the computer level during remote interviews and exams, then gives reviewers a clear, explainable timeline of what happened.

- **First customer:** companies hiring remote engineers (fastest buyers, highest cheating rates).
- **Second customer:** professional certification and licensing bodies, directly or by licensing our detection engine to proctoring vendors. Universities (especially online programs) are pilots and credibility, not core revenue; professors on our campus are the first demo audience.
- **Positioning:** detect the cheating tool, not the person, and work alongside whatever exam or interview setup the customer already uses (including Respondus or Safe Exam Browser). No webcam surveillance by default, minimal data, every flag explained in plain English.
- **Wedge:** detecting invisible overlay apps (Cluely, Interview Coder) that screen sharing and webcam proctoring cannot see.

## Vision

**We are the trust layer for work and assessment in an AI world: proving what was done, by whom, and how.**

The core assets are a trusted signal layer on the computer, explainable evidence, and verified sessions others can rely on. Each stage below builds on the one before; only Stage 1 is being built now.

1. **The wedge:** detect AI cheating tools in remote interviews and exams, a narrow, urgent problem nobody else sees well.
2. **The integrity layer:** the same agent for any high-stakes remote moment: certification and licensing exams, take-home and paid work trials, freelancer verification, online degrees, compliance training.
3. **The detection engine as a product:** license detection and a weekly-updated database of cheating tools to proctoring vendors, coding-interview platforms, video-call companies, and course systems. Every session improves the data, which is the moat.
4. **The verified-work credential:** candidates and students own a portable record of verified sessions; once enough people hold it, employers ask for it (a network effect).
5. **From catching AI to documenting it:** a receipt for any piece of work showing what was AI-assisted, what was human-written, and who reviewed it, for schools' AI-allowed lane and for regulated industries that must document AI oversight.

**Guardrail (public principle):** sessions only, always consented, high-stakes moments only, minimal data. We do not build continuous workplace monitoring; trust is the product.

**Focus rule:** the vision guides decisions, but Stage 1 must work first. When choosing between options, prefer the one that makes our evidence more trustworthy.

**Open item:** the name. "Integrity Agent" fits Stage 1; a name about trust, proof, or verification would grow with the vision.

## Problem and evidence

AI assistants that run invisibly during calls and exams have made remote interviews and online assessments unreliable, and current proctoring tools were not built to see them.

| Signal | Figure | Source |
| --- | --- | --- |
| Candidates flagged for AI help in live interviews | 38.5% of 19,368 interviews (Jul 2025 to Jan 2026) | [Fabric](https://fabrichq.ai/blogs/how-employers-are-trying-to-fight-cheating-during-interviews) (vendor data) |
| Cheating rate, technical vs sales roles | 48% vs 12% | [Fabric](https://fabrichq.ai/blogs/how-employers-are-trying-to-fight-cheating-during-interviews) |
| Hiring managers who suspected AI misrepresentation | 59% of 3,000 surveyed | Checkr, via [NRCA](https://nrca.net/RoofingNews/Some%20job%20candidates%20are%20using%20AI%20to%20cheat%20their%20way%20to%20a%20job%20offer.8-20-2026.13463/Details/Story) |
| Online proctoring market size | USD 1.36B (2025), about 10% yearly growth | [GII Research](https://www.giiresearch.com/report/ires1947149-online-proctoring-software-market-by-end-user.html) |

**Why existing tools fail**

- Invisible overlays exclude themselves from screen capture, so screen sharing and screen recording miss them.
- Lockdown browsers can be beaten by a second device; webcam eye-tracking can be fooled.
- Incumbents (Respondus, Honorlock, Proctorio) are patching older webcam-first products rather than rebuilding.
- Students and candidates dislike webcam surveillance, and the EU AI Act treats AI exam monitoring as high-risk.

**Our own evidence (to collect):** professors on campus report they cannot tell when students use AI. Capture quotes and counts in Customer discovery below.

## Product capabilities (full vision)

The full product has five layers; the MVP below covers only the starred items (\*).

| Layer | Capabilities |
| --- | --- |
| 1. Client agent | Windows\* / Mac\* / ChromeOS; per-session install and auto-removal\*; pre-session check (monitors, VM, blocked apps); optional lockdown mode; tamper detection\* |
| 2. Detection engine | Capture-excluded windows\*; known cheating processes\*; AI-service network traffic\*; paste, typing and focus signals\*; virtual audio devices; live signature updates; optional webcam ID, second-voice and phone detection |
| 3. Evidence and review | Session timeline with plain-English flags\*; severity levels with no auto-penalty\*; review queue with notes and outcomes; exportable PDF report\*; candidate appeal view |
| 4. Admin and integrations | Per-exam or per-role rules; analytics by course, role and question; LMS (Canvas, Blackboard, Moodle, D2L); ATS (Greenhouse, Lever, Workday); Zoom, Teams, CoderPad; SSO; public API |
| 5. Trust and compliance | Data minimization by default\*; short retention with auto-delete\*; FERPA, GDPR, EU AI Act, SOC 2, WCAG; accommodations so assistive tech is not flagged |

**Next-generation features**

- **AI follow-up questions:** when a flag fires, suggest questions that test whether the person understands their own answer.
- **Clean-session certificate:** a verifiable "this interview was clean" record that helps honest candidates.
- **Cross-customer learning:** anonymized flag patterns improve detection for everyone.

**Features for universities**

- **Accommodations:** per-student allowlists (screen reader, dictation, extra time, extra display) imported from disability services or entered by the professor, so approved assistive tools are never flagged.
- **Class-wide pattern detection:** compares behavior per question across every student on the same exam to spot leaked questions, e.g. 9 of 118 students pasting 400+ characters within 2 minutes of opening Question 4. The pattern is flagged on the exam, not on any one student.

**How question tracking works:** the agent sees which answer box has the cursor (through the same accessibility interfaces screen readers use) and links it to the question heading it sits under, in the student's normal browser. Pastes and time are recorded per question even when one page holds many questions. When page structure is not readable, tracking falls back to the page, then to time windows; every class-wide pattern states which level it is based on. Only the question label is kept, never answer text or images.

**Considered and rejected:** opening the exam inside our own app window. It is the most precise option, but it changes how students take exams, feels like a lockdown browser, and competes with Safe Exam Browser, which is free. Screenshots at flag time were also rejected: they break the never-records-your-screen promise and do not give the class baseline that pattern detection needs.

## MVP scope

The MVP proves one thing: a reviewer sends a link, the candidate installs a small Mac app, and afterward the reviewer sees an accurate timeline of cheating-tool activity.

**In scope**

- Windows and macOS agents from day one, installed per session, removed after
- Four detections: capture-excluded windows, known cheating processes, AI-service network calls, paste and focus events (metadata only)
- Tamper flag if the agent is closed or killed mid-session
- Web dashboard: create session, invite link, live status, timeline, PDF export
- One organization type (a hiring team or a professor), simple email login

**Also in scope (simple version):** a per-student accommodations allowlist. Without it, the first university pilot will flag students using screen readers or dictation, which breaks trust immediately.

**Out of scope for now**

- ChromeOS, lockdown mode, webcam or audio analysis
- LMS and ATS integrations, SSO, analytics, API
- Formal compliance certifications (design for them, certify later)

**First after the MVP:** class-wide pattern detection. It needs many sessions on the same exam, so it becomes useful once pilots run full classes.

**Success metrics before pitching**

| Metric | Target |
| --- | --- |
| Detection rate against top 5 cheating tools | 90% or higher |
| False-positive rate on honest sessions | Under 5% |
| Install completion: candidates who finish setup without help | 95% or higher, in under 2 minutes |
| Pilot users | 3 professors + 3 hiring teams |
| Pilots willing to pay | At least 2 with a stated price |

## System architecture

The MVP has three parts: a macOS agent on the candidate's laptop, a small backend that turns raw events into flags, and a web dashboard for reviewers.

&#91;embedded content: MVP architecture · agent, backend, dashboard\]

The agent sends only metadata and pulls signature updates; the flag engine writes readable findings to Postgres, which the dashboard reads and writes through the API.

**Stack**

See the Tech stack section below for every layer, the alternatives considered, and the decision log.

## Tech stack

The prototype uses tools the founder mostly knows, to move fast; production swaps in tools suited to real customers once professors and recruiters confirm the value.

**Phase 1: Demo prototype**

| Layer | Choice | Why |
| --- | --- | --- |
| Agent | Python 3.12, `ctypes` for Windows system functions, `psutil` for processes | Fast to write; every Windows call is visible and easy to learn |
| Backend | FastAPI | Simple, readable, auto-generated API docs |
| Database | SQLite | One file, no setup, same SQL as production |
| Dashboard | Server-rendered HTML (Jinja2) with a little JavaScript | No front-end framework yet |
| Tests | `pytest` with recorded event files | Detection rules testable without Windows running |
| Packaging | PyInstaller (single .exe) | Run the agent like a real app |

**Phase 2: Production**

| Layer | Choice | Why |
| --- | --- | --- |
| Agent | Rust core, Microsoft's official Windows bindings, Rust bindings to Apple frameworks, Tauri for the small window | Small download, no runtime to ship, fast, harder to tamper with, one codebase for both platforms |
| Backend | FastAPI (Python) | Continuity from the prototype; ample performance for this workload |
| Database | PostgreSQL, hosted (Supabase or Neon) | Matches the schema; row-level security isolates customers |
| Dashboard | Next.js (React, TypeScript) | Industry standard; easy to hire for |
| Auth | Supabase Auth or Clerk | Login and single sign-on without building them |
| Email | Postmark or Resend | Reliable invites and reminders |
| Hosting | Render, Fly.io, or Railway first | Simple deploys; move to AWS or GCP only when needed |
| Build and release | GitHub Actions with Windows and macOS build machines | Builds and signs both versions without owning a Mac |
| Signing | Windows code-signing certificate or Microsoft's cloud signing service; Apple Developer ID with notarization | Avoids security warnings, critical for install completion |
| Monitoring | Sentry | See crashes on candidates' machines and in the backend |

**Alternatives considered:** C# (.NET) for the agent feels close to Java and is excellent on Windows, but its low-level Mac support is weaker and the app would be larger. Java Spring Boot for the backend is the founder's strongest language but would mean rewriting the prototype backend; revisit only with a Java-heavy co-founder.

**Learning path:** build the prototype file by file; learn in the order data flows (Windows functions, agent events, API, database, detection rules, dashboard); start Rust early in small pieces, such as rewriting the hidden-window check in Rust as practice.

### Decision log

One row per major decision, newest first. Add a row whenever a choice is made or reversed.

| Date | Decision | Alternatives considered | Why |
| --- | --- | --- | --- |
| Nov 17, 2026 | Rust + Tauri for the production agent | C# (.NET); keep Python | Small, no runtime, cross-platform, tamper-resistant |
| Nov 17, 2026 | Question tracking from the focused answer box, with page and time-window fallbacks | In-app exam window; page labels; screenshots | Invisible to students, handles many questions per page, keeps the privacy promise |
| Nov 17, 2026 | Windows app that runs without installing | Traditional installer | Install friction is the top adoption risk |
| Nov 17, 2026 | Metadata only, no screenshots | Screenshots attached to flags | Trust is the product; avoids storing screen content |
| Nov 17, 2026 | Monitor, never lock down; work alongside existing setups | Lockdown browser | Less friction; complements Respondus and Safe Exam Browser instead of competing |
| Nov 17, 2026 | Windows first, Mac before pilots | Mac first | Founder's own machine; hidden-window flag is directly readable on Windows |
| Nov 17, 2026 | FastAPI + SQLite, everything on one laptop for the prototype | Spring Boot; hosted backend | One language, simplest possible demo |
| Nov 17, 2026 | Python for the prototype agent | Java with native bindings; Rust | Fastest to build; direct Windows calls in a few lines |

## Candidate experience

Install friction is the biggest adoption risk in this category, so the target is setup in about 1 minute on Windows and about 2 on Mac, with nothing left on the computer afterward.

**Adoption strategy**

- **Now (pilots):** a signed Windows app that runs straight from the download, with no installer, admin rights, or account; it monitors but never locks anything down, and deletes itself after the session.
- **Long-term edge:** a reusable verified-session credential, so honest candidates gain from installing once (fast-track rounds, a record they can show other employers).
- **Backup path:** license the detection engine to exam apps, coding-interview platforms, and proctoring vendors that already have software on the computer.
- **Light tier:** a browser-only version for low-stakes uses (weaker signals, no install).

**Walkthrough (Windows)**

1. **Days before:** the invite email links to a "check my setup" page that explains what is and is not recorded; the candidate gives consent and downloads a small signed file.
2. **First run:** double-click, no installer. The app is already tied to the session through the download link and runs the pre-check in seconds (one display, not a virtual machine, blocked apps closed). Result: "Setup check passed. See you Thursday."
3. **Interview day:** open the same file; it re-checks and shows Ready. The candidate joins the video call as usual.
4. **During:** a taskbar icon reads "Monitoring on"; nothing pops up. Quitting is allowed but shows the reviewer that monitoring stopped.
5. **After:** the interviewer ends the session; the app shows "Interview ended. Removing myself now" and deletes itself.
6. **Never shown to the candidate:** flags or results; those go only to the reviewer.

**Mac difference:** the first run adds two permission screens (Screen Recording, Accessibility) and one app restart, which is why the setup check days in advance matters most there.

**Candidates who decline** are routed to an alternative (for example an in-person round); the decline is recorded, not penalized.

## Agent permissions and data sources

On both Windows and macOS, the MVP agent runs as a normal app with the user's own permissions: no administrator rights and no kernel drivers or extensions. macOS asks the candidate to approve two permissions once; Windows shows no prompts for these signals but must be code-signed to avoid security warnings.

| Signal | Windows source | macOS source and permission |
| --- | --- | --- |
| Windows hidden from capture | Window list plus each window's display-affinity setting, the flag overlay tools use to hide from capture | Window list with each window's capture-sharing state · Screen Recording permission (no pixels captured) |
| Running apps | Process list | Running apps and process list |
| Focus switches | Foreground-window change events | Front-app change notifications |
| Paste events and size | Clipboard-change listener, paste-shortcut detection, and text-field change size via UI Automation | Paste shortcut plus text-field change size · Accessibility permission |
| Question in progress (exams only) | UI Automation: the focused answer box and the question heading it sits under | Accessibility interfaces: the focused answer box and its question heading · Accessibility permission (same grant) |
| Displays, virtual machine | Monitor list and hardware info | Display list and hardware info |
| Virtual audio devices | Audio device list (not the microphone) | Audio device list (not the microphone) |
| Traffic to AI services | MVP: per-process connection table matched to known AI-service addresses. Later: Windows Filtering Platform, admin install | MVP: open connections per app. Later: network extension, one-time admin approval |

**Data flow**

1. The agent reads signals locally and keeps only metadata: app names, flags, character counts, timestamps.
2. It sends them over an encrypted connection to the backend, tied to the session's invite token.
3. It downloads updates to the signatures list of known cheating tools.
4. When the session ends, it stops, sends a final heartbeat, and removes itself.

Rosters and candidate details never come from the device: they come from the reviewer, the course site, or the hiring system.

**Never collected:** screen pixels, keystroke content, clipboard text beyond its length, camera, microphone, files, or browsing history.

**Caveats to verify early**

- **Hidden-window detection depends on Apple.** Capture exclusion has changed between macOS versions; test it on the latest macOS first, since the core wedge rests on it.
- **Paste size is the most sensitive permission.** Explain it clearly in the pre-check, or drop it if pilots push back.
- **AI-traffic matching is approximate in the MVP.** AI services share cloud addresses; the later network filter is more accurate but harder for candidates to approve.
- **Windows has its own sensitivities.** Detecting the paste shortcut uses a keyboard hook, which some antivirus tools treat as keylogger behavior; code signing, a clear publisher name, and testing against common antivirus products are required. Chromebooks cannot run a native agent, only a weaker browser extension.

**One-line answer for IT and security reviewers:** a signed Windows or Mac app that runs only during the session, uses standard operating-system interfaces (plus two macOS permissions the user approves), needs no admin rights or kernel drivers, stores no content, and removes itself afterward.

## Data schema

The product needs fifteen tables in Postgres (twelve for the MVP, three added for universities), built around one idea: a **session** is one monitored interview or exam, and everything else (participants, devices, events, flags, reviews) hangs off it.

| Table | What it holds | Key relationships |
| --- | --- | --- |
| organizations | A company or school account | Has many users, assessments, rule sets |
| users | Reviewers and admins (not test-takers) | Belongs to an organization |
| rule\_sets | What is allowed per exam or role | Belongs to an organization |
| assessments | A reusable exam or interview template | Belongs to an organization, uses a rule set |
| sessions | One monitored sitting | Belongs to an assessment, has one participant |
| participants | The candidate or student being monitored | Has many sessions |
| agent\_devices | Machine and agent info per session | One per session |
| events | Raw signals from the agent, metadata only | Belongs to a session, optionally to an assessment item |
| flags | Interpreted, human-readable findings | Belongs to a session, links to its events |
| reviews | A reviewer's decision on a session | Belongs to a session and a user |
| signatures | Known cheating tools and AI domains | Global, versioned |
| audit\_log | Who viewed or changed what | Belongs to an organization |
| accommodations (universities) | Approved tools or extra time for one student | Belongs to a participant, optionally one assessment |
| assessment\_items (universities) | The questions or sections of an exam | Belongs to an assessment; events record which one was open |
| cohort\_patterns (universities) | Class-wide findings, such as a likely leaked question | Belongs to an assessment, optionally an item; lists affected sessions |

**Design rules**

- **Events vs flags:** events are raw facts ("window 4411 has sharing state none"); flags are conclusions a person reads ("A window hidden from screen sharing opened"). Keep both so detection logic can improve without losing history.
- **No content:** never store keystrokes, clipboard text or screenshots in the MVP; store counts, sizes and timestamps.
- **Retention:** every session has a `delete_after` date; a daily job purges events, then flags.
- **Multi-tenant:** every table carries `org_id` (directly or through its session) so row-level security can isolate customers.

**Session status lifecycle:** invited → consented → setup\_passed → ready → live → ended → reviewed; declined and expired end a session early. Each step is recorded from a request carrying the session's invite token, and the Sessions page shows the current status. The token only lets the candidate's page and app write to that one session; viewing a session requires a logged-in reviewer account.

```sql
create table organizations (
  id            uuid primary key default gen_random_uuid(),
  name          text not null,
  org_type      text not null check (org_type in ('company','school','testing_body')),
  retention_days int not null default 30,
  created_at    timestamptz not null default now()
);

create table users (
  id         uuid primary key default gen_random_uuid(),
  org_id     uuid not null references organizations(id),
  email      text not null unique,
  full_name  text,
  role       text not null check (role in ('owner','admin','reviewer')),
  created_at timestamptz not null default now()
);

create table rule_sets (
  id                 uuid primary key default gen_random_uuid(),
  org_id             uuid not null references organizations(id),
  name               text not null,
  allow_ai_tools     boolean not null default false,
  max_monitors       int not null default 1,
  allowed_apps       text[] not null default '{}',
  allowed_domains    text[] not null default '{}',
  created_at         timestamptz not null default now()
);

create table assessments (
  id           uuid primary key default gen_random_uuid(),
  org_id       uuid not null references organizations(id),
  rule_set_id  uuid references rule_sets(id),
  title        text not null,
  kind         text not null check (kind in ('interview','exam','take_home')),
  created_by   uuid references users(id),
  created_at   timestamptz not null default now()
);

create table participants (
  id          uuid primary key default gen_random_uuid(),
  org_id      uuid not null references organizations(id),
  email       text not null,
  full_name   text,
  external_id text,            -- ATS candidate id or student id
  created_at  timestamptz not null default now()
);

create table sessions (
  id              uuid primary key default gen_random_uuid(),
  org_id          uuid not null references organizations(id),
  assessment_id   uuid not null references assessments(id),
  participant_id  uuid not null references participants(id),
  invite_token    text not null unique,
  status          text not null default 'invited'
                  check (status in ('invited','consented','setup_passed','ready','live','ended','reviewed','declined','expired')),
  scheduled_at    timestamptz,
  consented_at    timestamptz,   -- candidate agreed on the setup page
  setup_passed_at timestamptz,   -- first-run setup check passed
  declined_at     timestamptz,   -- candidate asked for an alternative
  decline_reason  text,
  started_at      timestamptz,
  ended_at        timestamptz,
  risk_level      text check (risk_level in ('clean','low','medium','high')),
  delete_after    timestamptz not null,
  created_at      timestamptz not null default now()
);

create table agent_devices (
  id             uuid primary key default gen_random_uuid(),
  session_id     uuid not null unique references sessions(id) on delete cascade,
  os             text not null,          -- 'windows' or 'macos'
  os_version     text,
  agent_version  text not null,
  monitor_count  int,
  is_vm          boolean,
  last_heartbeat timestamptz
);

create table events (
  id          bigserial primary key,
  session_id  uuid not null references sessions(id) on delete cascade,
  occurred_at timestamptz not null,
  event_type  text not null,   -- e.g. 'window_capture_excluded','process_seen','net_ai_domain','paste','focus_change','agent_stopped'
  data        jsonb not null default '{}',  -- metadata only: app name, pid, char count, domain
  received_at timestamptz not null default now()
);
create index on events (session_id, occurred_at);

create table signatures (
  id          uuid primary key default gen_random_uuid(),
  sig_type    text not null check (sig_type in ('process','bundle_id','domain','window_title')),
  pattern     text not null,
  tool_name   text not null,   -- e.g. 'Cluely'
  category    text not null,   -- 'ai_overlay','ai_chat','remote_access','vm'
  version     int not null default 1,
  active      boolean not null default true
);

create table flags (
  id            uuid primary key default gen_random_uuid(),
  session_id    uuid not null references sessions(id) on delete cascade,
  occurred_at   timestamptz not null,
  flag_type     text not null,
  severity      text not null check (severity in ('info','suspicious','high')),
  title         text not null,   -- plain-English headline
  explanation   text not null,   -- why it matters
  event_ids     bigint[] not null default '{}',
  signature_id  uuid references signatures(id),
  dismissed     boolean not null default false
);

create table reviews (
  id          uuid primary key default gen_random_uuid(),
  session_id  uuid not null references sessions(id) on delete cascade,
  reviewer_id uuid not null references users(id),
  outcome     text not null check (outcome in ('clean','needs_followup','integrity_violation')),
  notes       text,
  created_at  timestamptz not null default now()
);

create table audit_log (
  id         bigserial primary key,
  org_id     uuid not null references organizations(id),
  user_id    uuid references users(id),
  action     text not null,   -- 'viewed_session','exported_report','deleted_session'
  target_id  uuid,
  created_at timestamptz not null default now()
);
```

**University additions**

Accommodations are checked by the flag engine before any flag is written: an event that matches a student's approved apps is stored but never becomes a flag. Cohort patterns run after an exam closes, comparing each question's paste, AI-traffic and timing signals against the class baseline.

```sql
alter table assessments add column course text;   -- e.g. 'CS 201'

create table accommodations (
  id               uuid primary key default gen_random_uuid(),
  org_id           uuid not null references organizations(id),
  participant_id   uuid not null references participants(id),
  assessment_id    uuid references assessments(id),   -- null = applies to every assessment
  kind             text not null check (kind in ('assistive_app','extra_time','extra_display','other')),
  allowed_apps     text[] not null default '{}',      -- e.g. screen reader or dictation bundle IDs
  time_multiplier  numeric(3,2),                      -- e.g. 1.50
  source           text not null default 'manual'
                   check (source in ('manual','disability_services','lms')),
  notes            text,
  created_by       uuid references users(id),
  created_at       timestamptz not null default now()
);

create table assessment_items (
  id             uuid primary key default gen_random_uuid(),
  assessment_id  uuid not null references assessments(id) on delete cascade,
  position       int not null,
  label          text not null,                       -- e.g. 'Question 4'
  unique (assessment_id, position)
);

alter table events add column item_id uuid references assessment_items(id);  -- question whose answer box had focus

create table cohort_patterns (
  id              uuid primary key default gen_random_uuid(),
  assessment_id   uuid not null references assessments(id) on delete cascade,
  item_id         uuid references assessment_items(id),
  pattern_type    text not null,
  precision       text not null check (precision in ('question','page','time_window')),                      -- 'paste_spike_on_item', 'ai_traffic_cluster'
  affected_count  int not null,
  cohort_size     int not null,
  title           text not null,                      -- plain-English headline
  explanation     text not null,
  session_ids     uuid[] not null default '{}',
  detected_at     timestamptz not null default now(),
  dismissed       boolean not null default false
);
```

**Open schema questions**

- Should participants be shared across organizations (one candidate, many employers) or kept per org? Per org is simpler and safer for privacy; start there.
- Do events need a separate time-series store later? Postgres is fine until roughly millions of events a day.

## Detection signal catalog

Each signal maps to an `event_type` in the schema; flags combine one or more events into a finding a reviewer can act on.

| Signal | How it is detected (Windows and macOS) | Default severity | MVP |
| --- | --- | --- | --- |
| Window hidden from screen capture | Window list reports a window excluded from capture (Windows: display affinity; macOS: sharing state) | High | Yes |
| Known cheating app running | Process name or bundle ID matches the signatures table | High | Yes |
| Traffic to AI services | Outbound connections to known AI API domains during the session | Suspicious | Yes |
| Agent stopped or tampered | Missed heartbeats, process killed, binary modified | High | Yes |
| Large paste | Paste event with character count above a threshold (count only) | Suspicious | Yes |
| Focus switches | Frontmost app changes away from the allowed apps | Info | Yes |
| Extra monitor or virtual machine | Display count and VM hardware fingerprints | Suspicious | Pre-check only |
| Virtual audio device | Audio routing tools that pipe call audio to another app | Suspicious | Later |
| Remote-access tool | Screen-sharing or remote-control apps running | High | Later |
| Typing rhythm anomalies | Bursts of perfect text after long idle gaps | Suspicious | Later |
| Class-wide pattern (universities) | Per-question paste, AI-traffic and timing compared across all sessions of one exam (question taken from the focused answer box, falling back to page, then time window); spikes far above the class baseline | Suspicious, on the exam, not a student | First after MVP |

Accommodations apply before any of these: an event matching a student's approved tools is stored but never raised as a flag.

**Rules of thumb**

- A single info flag never marks a session; combinations raise the risk level (e.g., focus switch + AI traffic + large paste within 30 seconds).
- Allowed apps and domains from the rule set suppress matching flags, so a permitted calculator or IDE is not flagged.
- Keep the signatures list updatable without shipping a new agent build.

## Build roadmap

Work moves through four phases as fast as possible, with no fixed dates; each phase ends at a gate that must pass before moving on.

&#91;embedded content: MVP roadmap · 4 phases, 4 gates\]

If a gate fails, stay in that phase until it passes.

## Demo prototype plan

The first build is a demo prototype, not the MVP: everything runs on one Windows laptop (Python agent, FastAPI backend with SQLite, simple web dashboard) and exists to run a 3-minute live demo for professors.

### Tech choices

| Piece | Choice | Why |
| --- | --- | --- |
| Agent | Python 3.12; `ctypes` for Windows system calls; `psutil` for processes | Direct access to the Windows functions we need, fast to change |
| Backend | FastAPI + SQLite | One language across the prototype; a single database file, same tables as the schema subset |
| Dashboard | Server-rendered HTML (Jinja2) with a few lines of JavaScript polling every 2 seconds | No build step; reuses the mockup styling |
| Test app | Small Python window that hides itself from screen capture | Triggers flags on demand without installing real cheating tools |
| Tests | `pytest` with recorded event files | Detection rules can be tested without Windows running |

Prototype tables: `sessions`, `events`, `flags` (a subset of the full schema). The list of known cheating apps is a JSON file for now.

### Event format (agent to backend)

The agent sends events in small batches every 2 seconds and a heartbeat every 5 seconds; unsent events wait in memory and retry.

```json
POST /api/sessions/{session_id}/events
{
  "agent_version": "0.1.0",
  "events": [
    {"occurred_at": "2026-11-17T14:26:41.120Z", "type": "window_capture_excluded",
     "data": {"process_name": "overlay.exe", "pid": 4412, "window_id": 1312}},
    {"occurred_at": "2026-11-17T14:26:59.004Z", "type": "paste",
     "data": {"process_name": "Code.exe", "chars": 1240}},
    {"occurred_at": "2026-11-17T14:27:00.000Z", "type": "heartbeat", "data": {}}
  ]
}
```

| Event type | Sent when | Data |
| --- | --- | --- |
| session\_started | Agent starts | OS version, display count |
| heartbeat | Every 5 seconds | None |
| process\_seen | A new process appears | Process name, pid |
| window\_capture\_excluded | A visible window is hidden from capture | Process name, pid, window id |
| foreground\_changed | The active app changes | Process name |
| paste | Ctrl+V into any app | Process name, character count, question label if known |
| answer\_focus | The cursor moves into a different answer box (exams only) | Question label, page, level: question, page, or none |
| agent\_stopped | Agent shuts down normally | Reason |

| Endpoint | Purpose |
| --- | --- |
| POST /api/sessions | Create a session; returns its id |
| POST /api/sessions/{id}/events | Agent sends events |
| POST /api/sessions/{id}/end | End the session |
| GET /api/sessions/{id}/flags | Dashboard polls for new flags |
| GET /sessions | Dashboard: session list |
| GET /sessions/{id} | Dashboard: session review timeline |

### How the agent detects each signal (Windows)

- **Hidden windows:** every second, list visible windows and ask Windows for each one's display-affinity setting; "exclude from capture" means hidden from screen sharing. Map the window to its process. Report each window once.
- **Known apps:** every 2 seconds, compare the process list against the signatures file.
- **Pastes:** a keyboard hook notices Ctrl+V; the agent reads only the clipboard text's length, then discards it.
- **App switches:** a Windows event fires when the foreground window changes.

### Detection rules for the demo

Thresholds are starting values to tune during testing.

| Flag | Trigger | Severity |
| --- | --- | --- |
| A window hidden from screen sharing opened | Any capture-excluded window from a process not on the allowed list | High |
| ...followed by a large paste | A paste of 300+ characters within 60 seconds after a hidden window; added to that flag's explanation | High |
| Known cheating app running | Process name matches the signatures file | High |
| Large paste | Paste of 500+ characters with no hidden window before it | Suspicious |
| Monitoring stopped | No heartbeat for 15+ seconds while the session is live | High |
| Switched to an app not on the allowed list | Foreground app outside the allowed list | Info |

Risk level: High if any High flag; Medium if 2 or more Suspicious; Low if 1 Suspicious; otherwise Clean.

### Test setup

- `test_overlay.py`: a small window that marks itself hidden from capture and shows sample answer text to copy.
- Check invisibility for real: share your screen in Zoom or Teams and confirm the test window does not appear.
- To test the known-app rule safely, add a harmless app (such as Notepad) to a test signatures file.
- Unit-test the rules with recorded event files, including an honest 15-minute session that must produce no flags.

### Success criteria before showing a professor

- [ ] Hidden test window flagged within 2 seconds, 10 times out of 10
- [ ] Zero flags in a 15-minute honest session using VS Code and a browser
- [ ] Hidden window plus paste appears as one flag with correct timing
- [ ] Closing the agent mid-session produces a monitoring-stopped flag
- [ ] Dashboard updates within 5 seconds without a manual refresh
- [ ] Setup from a fresh restart takes under 2 minutes

### Demo script

1. Start the backend and agent; the dashboard shows the session as All clear.
2. Share your screen in a video call so the professor sees your normal desktop.
3. Open the test overlay (invisible in the screen share) and paste its answer into VS Code.
4. The dashboard shows: a window hidden from screen sharing opened, followed by a 1,200-character paste 15 seconds later.
5. Open the session review and walk through the timeline and plain-English explanation.

### Project structure

```
integrity-agent/
  agent/
    main.py            # starts detectors, batches and sends events
    detectors/
      windows.py       # hidden-window check
      processes.py     # process list vs signatures
      paste.py         # Ctrl+V hook, clipboard length
      focus.py         # foreground app changes
    sender.py          # batching, retries, heartbeat
    config.py
  server/
    app.py             # FastAPI routes
    db.py              # SQLite setup
    rules.py           # events -> flags
    signatures.json
    templates/         # sessions.html, review.html
    static/
  tools/
    test_overlay.py
  tests/
    test_rules.py
    fixtures/          # recorded event files
  README.md
```

Run order: start the server, create a session, then start the agent with that session's id.

## Customer discovery

Interview 5 to 10 professors and 5 to 10 recruiters or engineering hiring managers before building past the first gate; ask about their problem, not our solution.

**Professor script (15 minutes)**

1. When did you last suspect a student used AI on graded work? What tipped you off?
2. What did you do about it, and how long did that take?
3. What have you tried (detectors, oral exams, in-class writing, lockdown browsers)? Why did it fall short?
4. Which assessments worry you most: exams, homework, or take-home projects?
5. Would students push back on installing software for an exam? What would make it acceptable?
6. Who at the school decides on and pays for tools like this?

**Recruiter / hiring manager script (15 minutes)**

1. Have you hired or nearly hired someone who couldn't do the work they interviewed well for? What happened?
2. How do you currently check for AI help or impersonation in remote interviews?
3. Roughly what share of candidates do you suspect use AI help? For which roles?
4. What does a bad hire cost you in time and money?
5. Would you ask candidates to install a session app? What would make that acceptable to them?
6. What would you pay per interview to know a session was clean?

**Log every interview**

| Date | Name / role | Org type | Pain (1 to 5) | Current workaround | Would pilot? | Price mentioned | Quote |
| --- | --- | --- | --- | --- | --- | --- | --- |
|  |  |  |  |  |  |  |  |

## Go-to-market and pricing

Lead with remote technical hiring, where buyers decide fast and lose real money on bad hires; target professional certification second; use universities for pilots and credibility. Universities are a weaker paying market: IT budgets are shrinking, many campuses are retreating from AI-detection tools, and several are returning to in-person exams; online and distance programs are the exception.

| Priority | Segment | Buyer | Starting price (to validate) | Sales motion |
| --- | --- | --- | --- | --- |
| 1 | Startups and companies hiring engineers | Head of engineering or recruiting lead | $5 to $15 per interview, or $99/month for small teams | Founder-led outreach, self-serve signup |
| 1 | Staffing and recruiting agencies | Agency owner | Volume pricing per interview | Direct sales, referrals |
| 2 | Certification and licensing bodies | Exam operations or security lead | Per exam | Direct, after hiring traction |
| 2 | Proctoring vendors and assessment platforms | Product or partnerships lead | License fee for the detection engine and tool database | Partnerships |
| 3 | Online and distance university programs | IT or provost's office | Per student per year | Slow procurement; needs SOC 2 and accessibility |
| Pilot | Professors on our campus | Individual professor | Free during pilot | Campus network; first demo audience |

**First goals after MVP**

- Convert 2 pilot hiring teams to paid.
- Publish a short benchmark: which cheating tools we detect and how often.
- Collect 3 testimonials, including at least one professor.

## Investor pitch outline

About twelve slides: open with the vision, prove it with the wedge. The live demo and pilot quotes will carry more weight than the deck itself.

1. **Vision:** the trust layer for work and assessment in an AI world: proving what was done, by whom, and how.
2. **Problem:** AI made remote interviews and exams unreliable (stats from Problem and evidence, plus professor and recruiter quotes).
3. **Why now:** invisible overlay tools went mainstream in 2025 and 2026; webcam proctoring cannot see them; some certification bodies are abandoning remote exams entirely.
4. **The wedge:** a lightweight agent that detects the cheating tools themselves, with explainable evidence and no webcam surveillance.
5. **Demo:** 60-second video of a hidden overlay running and our timeline flagging it live.
6. **Market:** hiring first, professional certification second, online university programs third.
7. **Business model:** per interview or seat for companies, per exam for certification, engine licensing for platforms.
8. **Traction:** pilots, detection benchmark, install completion rate, quotes, letters of intent.
9. **Competition:** webcam-first proctoring (Proctorio, Honorlock, Respondus), deepfake and identity tools in hiring, and interview platforms adding detection; our edge is computer-level detection, explainable flags, and privacy by design, and we work alongside existing setups.
10. **Path to the vision:** the five stages, from wedge to verified-work credential and AI-use receipts.
11. **Team:** students who see the problem daily and understand the cheating tools from the inside.
12. **Ask:** pre-seed of roughly $500K to $1.5M for 12 to 18 months (Chromebook research, integrations, first paying customers).

**Where to start:** the campus accelerator, plus student-friendly programs such as Z Fellows, Neo, Contrary and Y Combinator.

## Risks and open questions

The biggest risk is the second device: computer-level detection cannot see a phone or smart glasses, so we sell one strong layer, not a guarantee.

| Risk | Why it matters | Mitigation |
| --- | --- | --- |
| Second device or smart glasses | Leaves no trace on the computer | Position as one layer; add AI follow-up questions later |
| Arms race with cheating tools | Tools update to evade detection | Updatable signatures, behavior signals, fast releases |
| Install resistance | Candidates and students may refuse | Per-session install, auto-removal, clear privacy promise |
| OS permissions | macOS needs Screen Recording and Accessibility grants; Windows keyboard hooks can trigger antivirus warnings | Guided pre-check, plain-language explanations, code signing, antivirus testing |
| False positives | Wrongly accusing honest people damages trust | No auto-penalties, human review, explanations on every flag |
| Privacy and regulation | FERPA, GDPR, EU AI Act high-risk rules | Metadata only, short retention, audit log, compliance roadmap |
| Incumbents copy the feature | Proctorio already markets Cluely blocking | Win on hiring, explainability and speed rather than campus contracts |

**Open questions**

- [ ] Is the product name final, or should we test names with pilot users?
- [ ] Both platforms ship before pilots. Build the Windows agent first (its hidden-window flag is easy to read, and it is the founder's own machine), then Mac right after.
- [ ] Do hiring teams want the agent to run during the live call, a take-home, or both?
- [ ] What would make a professor require it rather than merely try it?
