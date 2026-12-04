import pytest

from helpdesk.service import HelpDesk, HelpDeskError


@pytest.fixture()
def desk():
    return HelpDesk(":memory:")


def make(desk, subject="Locked out", body="I am locked out after too many attempts", requester="alice"):
    return desk.create(requester, subject, body)


def test_create_triages_and_creates_steps(desk):
    t = make(desk)
    assert t["category"] == "account_locked" and t["status"] == "triaged"
    assert [s["step_key"] for s in t["steps"]] == ["verify_identity", "check_lockout", "unlock", "tell_user"]
    assert t["audit"][0]["action"] == "triaged"


def test_security_ticket_is_routed_and_has_no_steps(desk):
    t = desk.create("bob", "Suspicious", "a phishing link asked for my password")
    assert t["status"] == "routed_security" and t["steps"] == [] and t["route"] == "security"


def test_approval_gate_blocks_completion_until_approved(desk):
    t = make(desk)
    with pytest.raises(HelpDeskError, match="needs approval"):
        desk.complete(t["id"], "unlock", "helper1")
    with pytest.raises(HelpDeskError, match="does not need approval"):
        desk.approve(t["id"], "check_lockout", "helper1")
    t = desk.approve(t["id"], "unlock", "helper1")
    step = next(s for s in t["steps"] if s["step_key"] == "unlock")
    assert step["state"] == "approved" and step["approver"] == "helper1"


def test_requester_cannot_approve_own_ticket(desk):
    t = make(desk, requester="alice")
    with pytest.raises(HelpDeskError, match="separation of duties"):
        desk.approve(t["id"], "unlock", "Alice")  # case-insensitive match


def test_approval_only_once(desk):
    t = make(desk)
    desk.approve(t["id"], "unlock", "helper1")
    with pytest.raises(HelpDeskError, match="is approved"):
        desk.approve(t["id"], "unlock", "helper2")


def test_full_lifecycle_resolves_and_locks_ticket(desk):
    t = make(desk)
    for key in ["verify_identity", "check_lockout"]:
        desk.complete(t["id"], key, "helper1")
    desk.approve(t["id"], "unlock", "helper2")
    desk.complete(t["id"], "unlock", "helper1")
    t = desk.complete(t["id"], "tell_user", "helper1")
    assert t["status"] == "resolved"
    with pytest.raises(HelpDeskError, match="cannot change"):
        desk.complete(t["id"], "tell_user", "helper1")
    with pytest.raises(HelpDeskError, match="cannot change"):
        desk.escalate(t["id"], "late", "helper1")


def test_status_moves_to_in_progress_after_first_step(desk):
    t = desk.complete(make(desk)["id"], "verify_identity", "helper1")
    assert t["status"] == "in_progress"


def test_double_completion_rejected(desk):
    t = make(desk)
    desk.complete(t["id"], "verify_identity", "helper1")
    with pytest.raises(HelpDeskError, match="already done"):
        desk.complete(t["id"], "verify_identity", "helper1")


def test_unknown_step_rejected(desk):
    t = make(desk)
    with pytest.raises(KeyError):
        desk.approve(t["id"], "drop_database", "helper1")


def test_escalation_needs_reason_and_is_audited(desk):
    t = make(desk)
    with pytest.raises(HelpDeskError):
        desk.escalate(t["id"], "   ", "helper1")
    t = desk.escalate(t["id"], "Needs the identity team", "helper1")
    assert t["status"] == "escalated"
    assert t["audit"][-1]["action"] == "escalated"


def test_missing_ticket_and_bad_input(desk):
    with pytest.raises(HelpDeskError, match="not found"):
        desk.get(999)
    with pytest.raises(HelpDeskError):
        desk.create("", "subject", "body")
    with pytest.raises(HelpDeskError):
        desk.create("alice", "", "body")
    with pytest.raises(HelpDeskError):
        desk.create("alice", "s", "x" * 4001)


def test_audit_is_append_only_in_order(desk):
    t = make(desk)
    desk.complete(t["id"], "verify_identity", "helper1")
    desk.escalate(t["id"], "wait", "helper1")
    actions = [a["action"] for a in desk.get(t["id"])["audit"]]
    assert actions == ["triaged", "completed", "escalated"]


def test_metrics_and_listing(desk):
    make(desk)
    desk.create("bob", "Phish", "phishing email")
    m = desk.metrics()
    assert m["total"] == 2 and m["by_status"]["routed_security"] == 1 and m["open_p1"] == 1
    assert len(desk.list("triaged")) == 1
