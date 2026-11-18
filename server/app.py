"""FastAPI app: the agent's ingest API plus the reviewer dashboard.

Run it (from the project root):
    python -m server                      # http://127.0.0.1:8000
API docs are generated automatically at http://127.0.0.1:8000/docs

Security notes for this prototype:
  * Listens on 127.0.0.1 only (everything runs on one laptop). There is no
    reviewer login yet; before any hosted pilot, add one and put the dashboard
    behind it.
  * The agent can only write to ONE session, and only with that session's secret
    invite token (header X-Invite-Token). Wrong token -> 401, unknown session -> 404.
  * Dashboard pages draw agent-supplied text (app names) with textContent / Jinja
    auto-escaping, never as raw HTML, and send a strict Content-Security-Policy.
"""
from __future__ import annotations

import logging
import os
import threading
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any, Dict, Optional

from fastapi import FastAPI, Header, HTTPException, Query, Request
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from server import rules
from server.schemas import EventBatch, SessionCreate
from server.service import NotFound, Service, SessionEnded, Unauthorized

log = logging.getLogger("server")

SERVER_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = SERVER_DIR.parent

# Pages may only load their own script and stylesheet; nothing can be framed.
CONTENT_SECURITY_POLICY = "default-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'"


def create_app(
    db_path: Optional[Path] = None,
    rules_config_path: Optional[Path] = None,
    signatures_path: Optional[Path] = None,
    run_watcher: bool = True,
    watch_interval: float = 2.0,
    service: Optional[Service] = None,
) -> FastAPI:
    """Build the app. Paths default to environment variables, then to the files in this repo."""
    if service is None:
        db_path = Path(db_path or os.environ.get("INTEGRITY_DB") or PROJECT_ROOT / "data" / "integrity.db")
        rules_config_path = Path(rules_config_path or os.environ.get("INTEGRITY_RULES") or SERVER_DIR / "rules_config.json")
        signatures_path = Path(signatures_path or os.environ.get("INTEGRITY_SIGNATURES") or SERVER_DIR / "signatures.json")
        document, _ = rules.load_signatures(signatures_path)
        service = Service(db_path, rules.RuleConfig.load(rules_config_path), document)

    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        stop = threading.Event()
        thread = None
        if run_watcher:
            def watch() -> None:
                # Re-checks live sessions every couple of seconds so "monitoring stopped"
                # appears even when nobody has the dashboard open.
                while not stop.wait(watch_interval):
                    try:
                        service.refresh_live_sessions()
                    except Exception:  # noqa: BLE001 - the watcher must survive a bad moment
                        log.exception("session watcher failed")

            thread = threading.Thread(target=watch, name="session-watcher", daemon=True)
            thread.start()
        yield
        stop.set()
        if thread:
            thread.join(timeout=2)

    app = FastAPI(title="Integrity Agent backend (demo prototype)", lifespan=lifespan)
    app.state.service = service
    app.mount("/static", StaticFiles(directory=SERVER_DIR / "static"), name="static")
    templates = Jinja2Templates(directory=SERVER_DIR / "templates")

    def page(request: Request, name: str, context: Dict[str, Any], status_code: int = 200):
        response = templates.TemplateResponse(request, name, context, status_code=status_code)
        response.headers["Content-Security-Policy"] = CONTENT_SECURITY_POLICY
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Cache-Control"] = "no-store"
        return response

    def not_found(session_id: str) -> HTTPException:
        return HTTPException(status_code=404, detail="session not found")

    # --- Agent-facing API ---------------------------------------------------

    @app.post("/api/sessions", status_code=201)
    def create_session(body: Optional[SessionCreate] = None):
        """Create a session. The response includes the invite token the agent needs."""
        return service.create_session(body.label if body else None)

    @app.post("/api/sessions/{session_id}/events")
    def post_events(session_id: str, batch: EventBatch, x_invite_token: Optional[str] = Header(default=None)):
        """The agent sends batches of events here."""
        try:
            return service.ingest(session_id, x_invite_token, batch.agent_version, batch.events)
        except NotFound:
            raise not_found(session_id)
        except Unauthorized:
            raise HTTPException(status_code=401, detail="invalid invite token")
        except SessionEnded:
            return JSONResponse(status_code=409, content={"detail": "session has ended", "session_status": "ended"})

    @app.get("/api/signatures")
    def get_signatures():
        """The list of known cheating tools; the agent downloads it at start-up."""
        return service.signatures_document

    # --- Dashboard-facing API -----------------------------------------------

    @app.post("/api/sessions/{session_id}/end")
    def end_session(session_id: str):
        try:
            return service.end_session(session_id)
        except NotFound:
            raise not_found(session_id)

    @app.get("/api/sessions")
    def list_sessions():
        return {"sessions": service.list_session_views()}

    @app.get("/api/sessions/{session_id}/flags")
    def get_flags(session_id: str):
        """The dashboard polls this every 2 seconds."""
        try:
            return service.flags_view(session_id)
        except NotFound:
            raise not_found(session_id)

    @app.get("/api/sessions/{session_id}/events")
    def get_events(session_id: str, heartbeats: bool = False, limit: int = Query(default=500, ge=1, le=2000)):
        try:
            return service.events_view(session_id, include_heartbeats=heartbeats, limit=limit)
        except NotFound:
            raise not_found(session_id)

    @app.get("/healthz")
    def healthz():
        return {"ok": True}

    # --- Dashboard pages ----------------------------------------------------

    @app.get("/", include_in_schema=False)
    def home():
        return RedirectResponse("/sessions")

    @app.get("/sessions", response_class=HTMLResponse, include_in_schema=False)
    def sessions_page(request: Request):
        return page(request, "sessions.html", {"initial": {"sessions": service.list_session_views()}})

    @app.get("/sessions/{session_id}", response_class=HTMLResponse, include_in_schema=False)
    def review_page(request: Request, session_id: str):
        try:
            initial = service.flags_view(session_id)
        except NotFound:
            return HTMLResponse("Session not found", status_code=404)
        token = service.invite_token_if_waiting(session_id)
        base = str(request.base_url).rstrip("/")
        commands = None
        if token:  # only shown until the agent connects
            arguments = f"--server {base} --session {session_id} --token {token}"
            commands = {"dev": f"python -m agent.main {arguments}", "exe": f"integrity-agent.exe {arguments}"}
        return page(request, "review.html", {"initial": initial, "session": initial["session"], "commands": commands})

    return app
