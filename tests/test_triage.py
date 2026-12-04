import pytest

from helpdesk.triage import triage


@pytest.mark.parametrize("subject,body,category,runbook", [
    ("Locked out", "I am locked out after too many attempts", "account_locked", "unlock_account"),
    ("Forgot password", "Please reset my password", "password_reset", "reset_password"),
    ("VPN", "VPN fails from home", "vpn", "vpn_checks"),
    ("Printer", "Cannot print to floor 2 printer", "printer", "printer_checks"),
    ("Outlook", "Mailbox not loading in Outlook", "email", "email_checks"),
    ("Internet", "No internet since this morning", "network", "network_checks"),
    ("Install", "Please install the approved PDF reader", "software", "software_request"),
    ("Disk", "Laptop says disk full", "disk_space", "disk_checks"),
])
def test_category_and_runbook(subject, body, category, runbook):
    t = triage(subject, body)
    assert (t.category, t.runbook, t.route) == (category, runbook, "helpdesk")


def test_security_terms_always_route_to_security_and_no_runbook():
    t = triage("Password reset", "I got a phishing email asking for my password, need a password reset")
    assert t.route == "security" and t.runbook is None and t.priority == 1 and t.category == "security"


def test_unknown_text_is_other_and_p3():
    t = triage("Hello", "Please help")
    assert t.category == "other" and t.priority == 3 and t.runbook is None


def test_urgency_raises_priority_and_reasons_are_listed():
    t = triage("Email outage", "Email outage for the whole office")
    assert t.priority == 1 and t.category == "email"
    assert any("urgency" in r for r in t.reasons)
    assert "outage" in t.as_dict()["reasons"][1] or "outage" in " ".join(t.reasons)


def test_access_issue_defaults_to_p2():
    assert triage("VPN", "vpn is down for me").priority == 2


def test_word_boundaries_avoid_substring_false_positives():
    # "installed" and "mailboxes" must not trigger the install / mailbox rules on their own
    assert triage("Note", "I already installed the update yesterday").category == "other"
    assert triage("Note", "The vpnless laptop is fine").category == "other"


def test_keywords_are_reported():
    t = triage("Printer", "the printer queue is stuck")
    assert "printer" in t.matched
