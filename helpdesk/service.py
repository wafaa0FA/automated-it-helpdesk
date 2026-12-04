"""Ticket service: SQLite storage, triage on intake, approval gates and an append-only audit trail.

Rules enforced here, not in the UI:
- Security-category tickets are routed to the security team and get no automated runbook.
- An approval step needs an approver who is not the requester (separation of duties).
- A step cannot be completed before its approval, when it needs one.
- Resolved or escalated tickets cannot change any further.
- Audit rows are only inserted, never updated or deleted.
"""
from __future__ import annotations

import sqlite3
from datetime import datetime, timezone

from .runbooks import find_step, steps_for
from .triage import triage

MAX_SUBJECT = 140
MAX_BODY = 4000
MAX_NAME = 80
CLOSED = ("resolved", "escalated")

SCHEMA = """
CREATE TABLE IF NOT EXISTS tickets (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  requester TEXT NOT NULL, subject TEXT NOT NULL, body TEXT NOT NULL,
  category TEXT NOT NULL, priority INTEGER NOT NULL, route TEXT NOT NULL, runbook TEXT,
  status TEXT NOT NULL, created_at TEXT NOT NULL, updated_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS steps (
  ticket_id INTEGER NOT NULL REFERENCES tickets(id), step_key TEXT NOT NULL, kind TEXT NOT NULL,
  state TEXT NOT NULL, approver TEXT, completed_by TEXT, updated_at TEXT NOT NULL,
  PRIMARY KEY (ticket_id, step_key));
CREATE TABLE IF NOT EXISTS audit (
  id INTEGER PRIMARY KEY AUTOINCREMENT, ticket_id INTEGER NOT NULL, at TEXT NOT NULL,
  actor TEXT NOT NULL, action TEXT NOT NULL, detail TEXT NOT NULL);
"""


class HelpDeskError(ValueError):
    pass


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _name(value: str, label: str) -> str:
    value = (value or "").strip()
    if not value or len(value) > MAX_NAME:
        raise HelpDeskError(f"{label} is required (max {MAX_NAME} characters)")
    return value


class HelpDesk:
    def __init__(self, path: str = ":memory:") -> None:
        self.db = sqlite3.connect(path, check_same_thread=False)
        self.db.row_factory = sqlite3.Row
        self.db.executescript(SCHEMA)

    # ---- helpers
    def _audit(self, ticket_id: int, actor: str, action: str, detail: str) -> None:
        self.db.execute("INSERT INTO audit (ticket_id, at, actor, action, detail) VALUES (?,?,?,?,?)",
                        (ticket_id, _now(), actor, action, detail))

    def _ticket(self, ticket_id: int) -> sqlite3.Row:
        row = self.db.execute("SELECT * FROM tickets WHERE id = ?", (ticket_id,)).fetchone()
        if row is None:
            raise HelpDeskError("ticket not found")
        return row

    def _check_open(self, row: sqlite3.Row) -> None:
        if row["status"] in CLOSED:
            raise HelpDeskError(f"ticket is {row['status']}; it cannot change")

    # ---- operations
    def create(self, requester: str, subject: str, body: str) -> dict:
        requester = _name(requester, "requester")
        subject = (subject or "").strip()
        body = (body or "").strip()
        if not subject or len(subject) > MAX_SUBJECT:
            raise HelpDeskError(f"subject is required (max {MAX_SUBJECT} characters)")
        if not body or len(body) > MAX_BODY:
            raise HelpDeskError(f"body is required (max {MAX_BODY} characters)")
        t = triage(subject, body)
        status = "routed_security" if t.route == "security" else "triaged"
        now = _now()
        cur = self.db.execute(
            "INSERT INTO tickets (requester, subject, body, category, priority, route, runbook, status, created_at, updated_at)"
            " VALUES (?,?,?,?,?,?,?,?,?,?)",
            (requester, subject, body, t.category, t.priority, t.route, t.runbook, status, now, now))
        tid = cur.lastrowid
        for s in steps_for(t.runbook):
            self.db.execute("INSERT INTO steps (ticket_id, step_key, kind, state, updated_at) VALUES (?,?,?,?,?)",
                            (tid, s.key, s.kind, "pending", now))
        self._audit(tid, "system", "triaged", f"{t.category}, P{t.priority}, route {t.route}; " + "; ".join(t.reasons))
        self.db.commit()
        return self.get(tid)

    def approve(self, ticket_id: int, step_key: str, approver: str) -> dict:
        approver = _name(approver, "approver")
        row = self._ticket(ticket_id)
        self._check_open(row)
        if row["runbook"] is None:
            raise HelpDeskError("this ticket has no runbook; nothing to approve")
        step = find_step(row["runbook"], step_key)
        if step.kind != "approval":
            raise HelpDeskError(f"{step_key} does not need approval")
        if approver.lower() == row["requester"].lower():
            raise HelpDeskError("separation of duties: the requester cannot approve their own ticket")
        state = self.db.execute("SELECT state FROM steps WHERE ticket_id=? AND step_key=?", (ticket_id, step_key)).fetchone()["state"]
        if state != "pending":
            raise HelpDeskError(f"{step_key} is {state}")
        self.db.execute("UPDATE steps SET state='approved', approver=?, updated_at=? WHERE ticket_id=? AND step_key=?",
                        (approver, _now(), ticket_id, step_key))
        self._audit(ticket_id, approver, "approved", step_key)
        self.db.commit()
        return self.get(ticket_id)

    def complete(self, ticket_id: int, step_key: str, actor: str) -> dict:
        actor = _name(actor, "actor")
        row = self._ticket(ticket_id)
        self._check_open(row)
        if row["runbook"] is None:
            raise HelpDeskError("this ticket has no runbook")
        step = find_step(row["runbook"], step_key)
        state = self.db.execute("SELECT state FROM steps WHERE ticket_id=? AND step_key=?", (ticket_id, step_key)).fetchone()["state"]
        if state == "done":
            raise HelpDeskError(f"{step_key} is already done")
        if step.kind == "approval" and state != "approved":
            raise HelpDeskError(f"{step_key} needs approval before it can be completed")
        now = _now()
        self.db.execute("UPDATE steps SET state='done', completed_by=?, updated_at=? WHERE ticket_id=? AND step_key=?",
                        (actor, now, ticket_id, step_key))
        self._audit(ticket_id, actor, "completed", step_key)
        pending = self.db.execute("SELECT COUNT(*) FROM steps WHERE ticket_id=? AND state!='done'", (ticket_id,)).fetchone()[0]
        if pending == 0:
            self.db.execute("UPDATE tickets SET status='resolved', updated_at=? WHERE id=?", (now, ticket_id))
            self._audit(ticket_id, "system", "resolved", "all runbook steps done")
        else:
            self.db.execute("UPDATE tickets SET status='in_progress', updated_at=? WHERE id=?", (now, ticket_id))
        self.db.commit()
        return self.get(ticket_id)

    def escalate(self, ticket_id: int, reason: str, actor: str) -> dict:
        actor = _name(actor, "actor")
        reason = (reason or "").strip()[:300]
        if not reason:
            raise HelpDeskError("an escalation needs a reason")
        row = self._ticket(ticket_id)
        self._check_open(row)
        self.db.execute("UPDATE tickets SET status='escalated', updated_at=? WHERE id=?", (_now(), ticket_id))
        self._audit(ticket_id, actor, "escalated", reason)
        self.db.commit()
        return self.get(ticket_id)

    def get(self, ticket_id: int) -> dict:
        row = self._ticket(ticket_id)
        steps = [dict(s) for s in self.db.execute("SELECT * FROM steps WHERE ticket_id=? ORDER BY rowid", (ticket_id,))]
        catalogue = {s.key: s.text for s in steps_for(row["runbook"])}
        for s in steps:
            s["text"] = catalogue.get(s["step_key"], "")
        audit = [dict(a) for a in self.db.execute("SELECT at, actor, action, detail FROM audit WHERE ticket_id=? ORDER BY id", (ticket_id,))]
        out = dict(row)
        out["steps"] = steps
        out["audit"] = audit
        return out

    def list(self, status: str | None = None) -> list[dict]:
        if status:
            rows = self.db.execute("SELECT id, requester, subject, category, priority, route, status, created_at FROM tickets WHERE status=? ORDER BY id DESC", (status,))
        else:
            rows = self.db.execute("SELECT id, requester, subject, category, priority, route, status, created_at FROM tickets ORDER BY id DESC")
        return [dict(r) for r in rows]

    def metrics(self) -> dict:
        by_status = {r["status"]: r["n"] for r in self.db.execute("SELECT status, COUNT(*) n FROM tickets GROUP BY status")}
        by_category = {r["category"]: r["n"] for r in self.db.execute("SELECT category, COUNT(*) n FROM tickets GROUP BY category")}
        open_p1 = self.db.execute("SELECT COUNT(*) FROM tickets WHERE priority=1 AND status NOT IN ('resolved','escalated')").fetchone()[0]
        return {"by_status": by_status, "by_category": by_category, "open_p1": open_p1,
                "total": sum(by_status.values())}
