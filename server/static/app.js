// Dashboard script: draws the page from JSON and refreshes it every 2 seconds.
//
// Safety rule for this file: text that came from an agent (app names and so on)
// only ever goes into the page through el() below, which uses textContent / text
// nodes. Nothing here builds HTML from strings, so a process named "<script>" is
// shown as plain text and cannot run.
(() => {
  "use strict";

  const POLL_MS = 2000;
  const $ = (selector) => document.querySelector(selector);

  function el(tag, props = {}, ...children) {
    const node = document.createElement(tag);
    for (const [key, value] of Object.entries(props)) {
      if (key === "class") node.className = value;
      else if (key.startsWith("on")) node.addEventListener(key.slice(2), value);
      else node.setAttribute(key, value);
    }
    for (const child of children.flat()) if (child != null) node.append(child); // strings become text nodes
    return node;
  }

  async function getJSON(url) {
    const response = await fetch(url, { cache: "no-store" });
    if (!response.ok) throw new Error(`${url}: HTTP ${response.status}`);
    return response.json();
  }

  // --- Formatting -----------------------------------------------------------
  const plural = (n, word) => `${n} ${word}${n === 1 ? "" : "s"}`;
  const clock = (iso) => new Date(iso).toLocaleTimeString([], { hour12: false });
  const dateTime = (iso) => new Date(iso).toLocaleString([], { hour12: false, dateStyle: "medium", timeStyle: "medium" });

  function ago(seconds) {
    seconds = Math.max(0, Math.round(seconds));
    if (seconds < 60) return `${seconds}s ago`;
    if (seconds < 3600) return `${Math.floor(seconds / 60)}m ${seconds % 60}s ago`;
    return `${Math.floor(seconds / 3600)}h ${Math.floor((seconds % 3600) / 60)}m ago`;
  }

  // "+00:41": how far into the session something happened.
  function offset(iso, startIso) {
    if (!startIso) return "";
    const total = Math.max(0, Math.round((new Date(iso) - new Date(startIso)) / 1000));
    const mm = String(Math.floor(total / 60)).padStart(2, "0");
    const ss = String(total % 60).padStart(2, "0");
    return `+${mm}:${ss}`;
  }

  const silenceSeconds = (s) =>
    s.status === "live" && s.last_event_at ? (new Date(s.server_time) - new Date(s.last_event_at)) / 1000 : 0;

  function setConnection(ok) {
    const badge = $("#conn");
    if (badge) badge.hidden = ok;
  }

  function poll(task) {
    let busy = false;
    const tick = async () => {
      if (busy) return;
      busy = true;
      try { await task(); setConnection(true); } catch (error) { setConnection(false); } finally { busy = false; }
    };
    tick();
    setInterval(tick, POLL_MS);
  }

  const riskBadge = (s) => el("span", { class: `badge risk-${s.risk_level || "none"}` }, s.risk_text);
  const statusPill = (s) => el("span", { class: `pill ${s.status}` }, s.status_text);

  function flagSummary(counts) {
    const parts = [];
    if (counts.high) parts.push(`${counts.high} high`);
    if (counts.suspicious) parts.push(`${counts.suspicious} suspicious`);
    if (counts.info) parts.push(`${counts.info} info`);
    return parts.length ? parts.join(", ") : "None";
  }

  // --- Sessions list --------------------------------------------------------
  function renderSessions(sessions) {
    const rows = sessions.map((s) =>
      el("tr", {},
        el("td", {},
          el("a", { class: "session-link", href: `/sessions/${encodeURIComponent(s.id)}` }, s.label || "Untitled session"),
          el("div", { class: "small" }, s.id.slice(0, 8))),
        el("td", {}, statusPill(s)),
        el("td", {}, riskBadge(s)),
        el("td", {}, flagSummary(s.flag_counts)),
        el("td", {}, s.started_at ? dateTime(s.started_at) : "—"),
        el("td", {}, s.status === "live" && s.last_event_at ? ago(silenceSeconds(s)) : "—")));
    $("#sessions-body").replaceChildren(...rows);
    $("#sessions-table").hidden = sessions.length === 0;
    $("#sessions-empty").hidden = sessions.length > 0;
  }

  function initSessionsPage(initial) {
    renderSessions(initial.sessions || []);
    $("#new-session").addEventListener("submit", async (event) => {
      event.preventDefault();
      const response = await fetch("/api/sessions", {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ label: $("#new-label").value }),
      });
      if (response.ok) location.href = `/sessions/${encodeURIComponent((await response.json()).id)}`;
    });
    poll(async () => renderSessions((await getJSON("/api/sessions")).sessions));
  }

  // --- Session review -------------------------------------------------------
  function renderSummary(s) {
    const root = $("#summary");
    const waiting = s.status === "invited";
    const quiet = silenceSeconds(s);
    const verdict = waiting ? "Waiting for the agent" : s.risk_text;
    const total = s.flag_counts.high + s.flag_counts.suspicious + s.flag_counts.info;

    const meta = [el("li", {}, statusPill(s))];
    if (s.started_at) meta.push(el("li", {}, `Started ${dateTime(s.started_at)}`));
    if (s.ended_at) meta.push(el("li", {}, `Ended ${dateTime(s.ended_at)}`));
    if (s.status === "live" && s.last_event_at) {
      meta.push(quiet >= 15
        ? el("li", { class: "warn" }, `No signal from the agent for ${Math.round(quiet)}s`)
        : el("li", {}, `Last signal ${ago(quiet)}`));
    }
    if (s.agent_version) meta.push(el("li", {}, `Agent ${s.agent_version}`));
    if (s.os_version) meta.push(el("li", {}, s.os_version));

    const actions = [];
    if (s.status !== "ended") {
      actions.push(el("button", {
        class: "btn danger", type: "button",
        onclick: async () => {
          if (!confirm("End this session? The agent will stop monitoring.")) return;
          await fetch(`/api/sessions/${encodeURIComponent(s.id)}/end`, { method: "POST" });
          refreshReview(s.id);
        },
      }, "End session"));
    }

    root.className = `summary risk-${waiting ? "none" : (s.risk_level || "none")}`;
    root.replaceChildren(
      el("div", {},
        el("h1", {}, s.label || "Untitled session"),
        el("div", { class: "verdict" }, verdict),
        !waiting && total ? el("p", { class: "muted" }, `${plural(total, "flag")}: ${flagSummary(s.flag_counts)}`) : null,
        el("ul", { class: "meta" }, meta)),
      el("div", {}, actions));
  }

  // Info notes (for example "switched to an app not on the allowed list") never change the risk level,
  // so they are hidden by default to keep the flags that matter in view.
  function renderFlags(allFlags, s) {
    const showInfo = $("#show-info").checked;
    const infoCount = allFlags.filter((f) => f.severity === "info").length;
    const flags = showInfo ? allFlags : allFlags.filter((f) => f.severity !== "info");
    $("#info-count").textContent = infoCount ? `(${infoCount})` : "";
    const empty = $("#flags-empty");
    empty.hidden = flags.length > 0;
    if (s.status === "invited") empty.textContent = "Waiting for the agent to connect.";
    else if (infoCount && !showInfo) empty.textContent = `No flags. ${plural(infoCount, "info note")} hidden.`;
    else empty.textContent = "No flags. Nothing suspicious has been seen in this session so far.";
    $("#flags").replaceChildren(...flags.map((f) =>
      el("li", { class: `flag sev-${f.severity}` },
        el("div", { class: "flag-time" }, el("strong", {}, clock(f.occurred_at)), offset(f.occurred_at, s.started_at)),
        el("div", {},
          el("h3", {}, el("span", { class: `chip sev-${f.severity}` }, f.severity), " ", f.title),
          el("p", {}, f.explanation)))));
  }

  function renderEvents(events, s) {
    $("#events-body").replaceChildren(...events.map((e) =>
      el("tr", {},
        el("td", { class: "time" }, clock(e.occurred_at)),
        el("td", {}, e.summary))));
  }

  let latest = null; // the most recent flags response, so a checkbox can redraw without asking the server

  async function refreshReview(id) {
    const data = await getJSON(`/api/sessions/${encodeURIComponent(id)}/flags`);
    latest = data;
    renderSummary(data.session);
    renderFlags(data.flags, data.session);
    const setup = $("#setup");
    if (setup && data.session.status !== "invited") setup.hidden = true;
    const activity = $("#activity");
    if (activity.open) {
      const heartbeats = $("#show-heartbeats").checked ? "1" : "0";
      const events = await getJSON(`/api/sessions/${encodeURIComponent(id)}/events?heartbeats=${heartbeats}`);
      renderEvents(events.events, data.session);
    }
  }

  function initReviewPage(initial) {
    const id = $("#summary").dataset.sessionId;
    latest = initial;
    renderSummary(initial.session);
    renderFlags(initial.flags, initial.session);
    $("#show-info").addEventListener("change", () => renderFlags(latest.flags, latest.session));
    $("#activity").addEventListener("toggle", () => refreshReview(id).catch(() => setConnection(false)));
    $("#show-heartbeats").addEventListener("change", () => refreshReview(id).catch(() => setConnection(false)));
    poll(() => refreshReview(id));
  }

  // --- Start ----------------------------------------------------------------
  let initial = {};
  try { initial = JSON.parse($("#initial-data").textContent); } catch (error) { /* the first poll will fill the page */ }
  const page = document.body.dataset.page;
  if (page === "sessions") initSessionsPage(initial);
  if (page === "review") initReviewPage(initial);
})();
