"""Rule-based triage: category, priority and routing for a ticket.

Rules are ordered; the first category whose keywords match wins. Security-related text always routes to the security
team, whatever else it says. The rules are transparent on purpose: every decision lists the keywords that caused it.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

SECURITY_TERMS = ["phishing", "malware", "ransomware", "suspicious email", "data leak", "compromised", "stolen laptop", "breach"]
URGENT_TERMS = ["outage", "all users", "whole office", "cannot work at all", "production down", "urgent"]

# (category, keywords, runbook id)
CATEGORY_RULES: list[tuple[str, list[str], str]] = [
    ("account_locked", ["locked out", "account locked", "account is locked", "too many attempts"], "unlock_account"),
    ("password_reset", ["forgot password", "reset my password", "password expired", "password reset", "change my password"], "reset_password"),
    ("vpn", ["vpn", "remote access", "globalprotect", "cannot connect from home"], "vpn_checks"),
    ("printer", ["printer", "print queue", "cannot print", "scanner"], "printer_checks"),
    ("email", ["outlook", "mailbox", "email", "mail profile"], "email_checks"),
    ("network", ["no internet", "network slow", "wifi", "cannot reach", "slow connection"], "network_checks"),
    ("software", ["install", "licence", "license", "application crashes", "software"], "software_request"),
    ("disk_space", ["disk full", "out of space", "low disk", "storage full"], "disk_checks"),
]

PRIORITY_NAMES = {1: "P1 - critical", 2: "P2 - high", 3: "P3 - normal"}


@dataclass
class Triage:
    category: str
    priority: int
    route: str                       # "helpdesk" | "security"
    runbook: str | None
    matched: list[str] = field(default_factory=list)
    reasons: list[str] = field(default_factory=list)

    def as_dict(self) -> dict:
        return {"category": self.category, "priority": self.priority, "priority_name": PRIORITY_NAMES[self.priority],
                "route": self.route, "runbook": self.runbook, "matched": self.matched, "reasons": self.reasons}


def _hits(text: str, terms: list[str]) -> list[str]:
    return [t for t in terms if re.search(r"(?<![a-z])" + re.escape(t) + r"(?![a-z])", text)]


def triage(subject: str, body: str) -> Triage:
    text = f"{subject}\n{body}".lower()
    reasons: list[str] = []

    sec = _hits(text, SECURITY_TERMS)
    if sec:
        reasons.append("security terms present: " + ", ".join(sec) + "; routed to the security team, not automated")
        return Triage("security", 1, "security", None, sec, reasons)

    category, runbook, matched = "other", None, []
    for name, keywords, rb in CATEGORY_RULES:
        hits = _hits(text, keywords)
        if hits:
            category, runbook, matched = name, rb, hits
            reasons.append(f"category {name} from keywords: {', '.join(hits)}")
            break
    if category == "other":
        reasons.append("no category keyword matched; a person should read this ticket")

    urgent = _hits(text, URGENT_TERMS)
    if urgent:
        priority = 1
        reasons.append("urgency terms: " + ", ".join(urgent))
    elif category in ("account_locked", "vpn", "network"):
        priority = 2
        reasons.append("access or connectivity issues default to P2")
    else:
        priority = 3
    return Triage(category, priority, "helpdesk", runbook, matched, reasons)
