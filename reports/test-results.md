# Test results - Automated IT Help Desk 0.1.0

Environment: Windows 11 (10.0.26300), Python 3.13.17, FastAPI 0.165, SQLite (stdlib), Edge via Playwright. Date: 2026-12-03.

## Checks
| Check | Command | Result |
|---|---|---|
| Unit and API tests | `python -m pytest -q` | 32 passed, 1 skipped (browser test gated) |
| Browser E2E | `HD_E2E=1 python -m pytest tests/e2e -q` | 1 passed: ticket submitted and triaged, approval recorded, no page errors, no horizontal overflow at 375 px |
| UI script syntax | `node --check helpdesk/static/app.js` | OK |
| Dependency audit | `pip-audit -r requirements.txt` | No known vulnerabilities found |
| Secret scan | `gitleaks dir .` | no leaks found |

## Behaviour verified by tests
- Triage categories, word-boundary matching, urgency, security routing (`test_triage.py`).
- Approval before completion; self-approval refused case-insensitively; single approval; full lifecycle to resolved; closed tickets read-only; audit order (`test_service.py`).
- HTTP status codes (201, 400, 404), input limits (422), listing and metrics (`test_api.py`).

## Defects found and fixed during development
1. **"Email outage" not categorised**: "email" was missing from the email keywords, so the ticket fell to `other`. Added, with a triage test.
2. **Misleading button logic in the UI**: the condition for showing "Mark done" was hard to read and allowed a button on an unapproved approval step. Replaced with one explicit condition; the server refuses such a request in any case.
3. **Database path set only in code**: the E2E server could not choose a temporary database. Added `HELPDESK_DB` environment support.

## Not tested
Real identity providers, real ticketing systems, concurrent load, tamper detection (not implemented), triage accuracy on a labelled set of real tickets, clean-machine install.
