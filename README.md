# Automated IT Help Desk

![Overview](screenshots/overview.png)

A help desk back end and browser console that **triages** tickets with transparent rules, suggests a **runbook** for common requests, and enforces **approval gates** for changes. Every decision and step goes into an append-only **audit trail**. Security-related tickets are routed to a security team and never receive automated steps.

> **Nothing here changes a real system.** The runbooks describe steps for a person to follow. Completing a step records that an operator says they did it. Use synthetic names in the lab (the screenshot uses `alice.example`).

## Problem statement
Help desks spend much of their time on a few repeated requests: lockouts, password resets, VPN and printer faults. Automating the wrong thing is worse than not automating: a reply-to-reset flow can be phished, and an automated unlock without an approver can open an account to an attacker. The tool automates the routing, the checklist and the record-keeping, and keeps the change decision with a second person.

## Objectives
- Triage a ticket into a category, priority and route, and show the keywords and reasons.
- Route anything security-related to the security team, with no automated runbook.
- Gate every account or device change behind approval by someone other than the requester.
- Keep a complete, ordered audit trail that the application cannot edit or delete.

## Features
| Area | Detail |
|---|---|
| Triage | ordered keyword rules for eight categories plus `other`; urgency terms raise to P1; access and connectivity default to P2 |
| Security routing | security terms (phishing, malware, breach, etc.) route to `security` with P1 and no runbook |
| Runbooks | eight runbooks; each step is `info`, `approval` or `human` |
| Approval gate | `approval` steps need an approver whose name differs from the requester (case-insensitive); one approval per step |
| Lifecycle | `triaged` → `in_progress` → `resolved`; `escalated` on request; resolved and escalated tickets are closed |
| Audit | append-only table; every triage, approval, completion, resolution and escalation is recorded |
| Metrics | totals by status and category, open P1 count |
| Storage | SQLite (file or in memory), stdlib `sqlite3` |

## Architecture
```mermaid
flowchart LR
  T[Ticket] --> TR[triage: keyword rules]
  TR -->|security terms| SEC[route: security, no runbook]
  TR -->|category| RB[runbook steps]
  RB --> G{approval step?}
  G -->|approved by someone else| DONE[step done]
  G -->|requester or unapproved| X[refused]
  DONE --> AUD[(audit, append-only)]
  SEC --> AUD
  TR --> AUD
  UI[Browser console] --> API[FastAPI]
  API --> SVC[service: SQLite]
  SVC --> AUD
```

## Technology stack
Python 3.13, FastAPI, Uvicorn, Pydantic, SQLite (stdlib), pytest, httpx, Playwright (Edge channel, E2E and screenshot only).

## Installation
```powershell
cd 10-automated-it-helpdesk
python -m venv .venv; .\.venv\Scripts\Activate.ps1
pip install -r requirements-dev.txt
```

## Usage
```powershell
$env:HELPDESK_DB="$PWD\helpdesk.db"
python -m uvicorn helpdesk.app:create_app --factory --host 127.0.0.1 --port 8930
```
Open http://127.0.0.1:8930, submit a ticket, then approve the approval step as a different name.

```powershell
curl.exe -X POST -H "Content-Type: application/json" -d "{\"requester\":\"alice.example\",\"subject\":\"Locked out\",\"body\":\"locked out after too many attempts\"}" http://127.0.0.1:8930/api/tickets
curl.exe http://127.0.0.1:8930/api/metrics
```

## Testing
```powershell
python -m pytest -q                                # triage, service rules, API
$env:HD_E2E="1"; python -m pytest tests/e2e -q     # browser: submit ticket, approve, layout at 375 px
python -m pip_audit -r requirements.txt
gitleaks dir .
```

## Actual test results
Executed 2026-12-03; full detail in [reports/test-results.md](reports/test-results.md).
- **32 unit and API tests passed**; **1 browser E2E passed** (gated by `HD_E2E`).
- `pip-audit`: no known vulnerabilities. `gitleaks`: no leaks. `node --check` on the UI script: OK.
- Defects found and fixed: the word "email" alone was not a keyword, so "Email outage" fell to `other` (fixed); a step-button rule let a human click "Mark done" on an unapproved approval step (replaced with one explicit condition, and the server refuses it anyway).

## Security considerations
- Separation of duties is enforced in the service, not just the UI: the requester cannot approve their own ticket, and an approval step cannot be completed before approval.
- Closed tickets cannot change.
- Audit rows are only inserted; the code has no update or delete path for them.
- Phishing and malware words route to security; the tool never sends a password or reset link.
- **No authentication.** Names are typed by the caller, so the self-approval check is by name, not identity. In a real deployment this must sit behind SSO, and the approver identity must come from the directory.

## Known limitations
- Keyword triage misses paraphrases and typos; the reasons are shown so a person can correct the category.
- Runbook steps are text; nothing is executed against accounts, devices or the directory.
- No notifications, SLA timers, attachments or user accounts.
- The audit trail is append-only in code, not tamper-evident (no hash chain).

## Future improvements
SSO and directory-backed identities, a hash-chained audit, SLA timers, a local model for classification with the rule engine as fallback, and integration with a real ticketing system through a reviewed connector.

## Repository layout
`helpdesk/` (`triage`, `runbooks`, `service`, `app`, `static/`) · `tests/` (+`tests/e2e`) · `reports/` · `screenshots/` · `SECURITY.md` · `CHANGELOG.md` · `LICENSE`
