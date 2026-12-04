"""FastAPI app for the help desk. Storage is SQLite (a file path, or ':memory:' for tests).

Authentication is not implemented: requester and approver names are typed by the caller. The approval rule therefore
prevents self-approval by name, but it is not identity proof. See SECURITY.md.
"""
from __future__ import annotations

import os
import threading
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from . import __version__
from .service import HelpDesk, HelpDeskError

STATIC = Path(__file__).parent / "static"


class NewTicket(BaseModel):
    requester: str = Field(..., max_length=80)
    subject: str = Field(..., max_length=140)
    body: str = Field(..., max_length=4000)


class StepAction(BaseModel):
    step: str = Field(..., max_length=40)
    actor: str = Field(..., max_length=80)


class Escalation(BaseModel):
    reason: str = Field(..., max_length=300)
    actor: str = Field(..., max_length=80)


def create_app(db_path: str | None = None) -> FastAPI:
    desk = HelpDesk(db_path or os.environ.get("HELPDESK_DB", ":memory:"))
    lock = threading.Lock()
    app = FastAPI(title="Automated IT Help Desk", version=__version__)
    app.mount("/static", StaticFiles(directory=STATIC), name="static")

    @app.middleware("http")
    async def headers(request: Request, call_next):
        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Content-Security-Policy"] = "default-src 'self'; style-src 'self' 'unsafe-inline'; frame-ancestors 'none'"
        response.headers["X-Frame-Options"] = "DENY"
        return response

    def run(fn, *args):
        with lock:
            try:
                return fn(*args)
            except HelpDeskError as exc:
                code = 404 if str(exc) == "ticket not found" else 400
                raise HTTPException(code, str(exc))

    @app.get("/", response_class=HTMLResponse)
    def index() -> str:
        return (STATIC / "index.html").read_text(encoding="utf-8")

    @app.get("/api/health")
    def health() -> dict:
        return {"status": "ok", "version": __version__}

    @app.post("/api/tickets", status_code=201)
    def create(body: NewTicket) -> dict:
        return run(desk.create, body.requester, body.subject, body.body)

    @app.get("/api/tickets")
    def list_tickets(status: str | None = None) -> list[dict]:
        return run(desk.list, status)

    @app.get("/api/tickets/{ticket_id}")
    def get_ticket(ticket_id: int) -> dict:
        return run(desk.get, ticket_id)

    @app.post("/api/tickets/{ticket_id}/approve")
    def approve(ticket_id: int, body: StepAction) -> dict:
        return run(desk.approve, ticket_id, body.step, body.actor)

    @app.post("/api/tickets/{ticket_id}/complete")
    def complete(ticket_id: int, body: StepAction) -> dict:
        return run(desk.complete, ticket_id, body.step, body.actor)

    @app.post("/api/tickets/{ticket_id}/escalate")
    def escalate(ticket_id: int, body: Escalation) -> dict:
        return run(desk.escalate, ticket_id, body.reason, body.actor)

    @app.get("/api/metrics")
    def metrics() -> dict:
        return run(desk.metrics)

    return app
