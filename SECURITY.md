# Security Policy

## Scope
A ticketing and runbook lab. It changes no accounts or devices.

## Reporting
Open an issue, or contact the owner privately. Do not post real tickets, names or addresses publicly.

## Controls in this build
- Security-category tickets never get automated steps.
- Self-approval refused; approval before completion enforced in the service.
- Input length limits on every field; SQLite parameterised queries.
- Strict Content-Security-Policy, `nosniff`, `X-Frame-Options: DENY`; all text rendered with `textContent`.
- Audit rows are insert-only in code.

## Known gaps
No authentication (names are typed, so self-approval is checked by name only); the audit trail is not tamper-evident; no rate limiting; the service must stay on loopback.
