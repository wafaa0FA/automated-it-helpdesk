from fastapi.testclient import TestClient

from helpdesk.app import create_app


def client():
    return TestClient(create_app(":memory:"))


def test_headers_and_index():
    c = client()
    r = c.get("/")
    assert r.status_code == 200 and "IT Help Desk" in r.text
    assert r.headers["x-frame-options"] == "DENY"
    assert "default-src 'self'" in r.headers["content-security-policy"]


def test_create_approve_complete_flow():
    c = client()
    r = c.post("/api/tickets", json={"requester": "alice", "subject": "Locked out", "body": "locked out after too many attempts"})
    assert r.status_code == 201
    tid = r.json()["id"]
    assert c.post(f"/api/tickets/{tid}/complete", json={"step": "unlock", "actor": "h1"}).status_code == 400
    assert c.post(f"/api/tickets/{tid}/approve", json={"step": "unlock", "actor": "alice"}).status_code == 400
    assert c.post(f"/api/tickets/{tid}/approve", json={"step": "unlock", "actor": "h2"}).json()["status"] == "triaged"
    assert c.get(f"/api/tickets/{tid}").json()["steps"][2]["state"] == "approved"


def test_not_found_is_404():
    c = client()
    assert c.get("/api/tickets/42").status_code == 404
    assert c.post("/api/tickets/42/escalate", json={"reason": "x", "actor": "h"}).status_code == 404


def test_validation_limits():
    c = client()
    assert c.post("/api/tickets", json={"requester": "a", "subject": "s" * 141, "body": "b"}).status_code == 422
    assert c.post("/api/tickets", json={"requester": "a" * 81, "subject": "s", "body": "b"}).status_code == 422
    assert c.post("/api/tickets", json={"requester": "a", "subject": "s", "body": "b" * 4001}).status_code == 422


def test_list_filter_and_metrics():
    c = client()
    c.post("/api/tickets", json={"requester": "a", "subject": "Phish", "body": "phishing email"})
    c.post("/api/tickets", json={"requester": "b", "subject": "Printer", "body": "printer jammed"})
    assert len(c.get("/api/tickets").json()) == 2
    assert len(c.get("/api/tickets", params={"status": "routed_security"}).json()) == 1
    assert c.get("/api/metrics").json()["total"] == 2
