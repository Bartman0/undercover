import pytest
from fastapi.testclient import TestClient

from backend.main import app

client = TestClient(app)


def decide(claim_id, decision="approve", payout=420.0):
    client.post(f"/api/claims/{claim_id}/start")
    return client.post(
        f"/api/claims/{claim_id}/decision",
        json={
            "decision": decision,
            "payout": payout,
            "reason": "Covered by the wording.",
            "policy_section": "3. Trip Delay",
        },
    )


def pay(claim_id, amount):
    return client.post(f"/api/claims/{claim_id}/payment", json={"amount": amount})


def sign_off(claim_id, handler_id="HND-01"):
    return client.post(
        f"/api/claims/{claim_id}/sign-off", json={"handler_id": handler_id}
    )


def fail(claim_id, reason="The model timed out."):
    return client.post(
        f"/api/claims/{claim_id}/failure", json={"thread_id": "t1", "reason": reason}
    )


def test_start_claim_only_when_waiting():
    assert client.post("/api/claims/CLM-1001/start").json()["status"] == "in_progress"
    assert client.post("/api/claims/CLM-1001/start").status_code == 409
    decide("CLM-1003", payout=1250)
    assert client.post("/api/claims/CLM-1003/start").status_code == 409
    decide("CLM-1004", "decline", 0)
    assert client.post("/api/claims/CLM-1004/start").status_code == 409
    assert client.post("/api/claims/CLM-9999/start").status_code == 404


def test_a_failed_claim_goes_back_then_waits_for_a_handler():
    client.post("/api/claims/CLM-1001/start")
    claim = fail("CLM-1001").json()
    assert (claim["status"], claim["failures"]) == ("waiting", 1)
    steps = client.get("/api/claims/CLM-1001/steps").json()
    assert [(s["kind"], s["text"]) for s in steps] == [
        ("error", "The model timed out.")
    ]

    assert fail("CLM-1001").status_code == 409
    client.post("/api/claims/CLM-1001/start")
    claim = fail("CLM-1001", "Ended without a decision.").json()
    assert (claim["status"], claim["failures"]) == ("for_handler", 2)
    assert client.post("/api/claims/CLM-1001/start").status_code == 409


def test_a_decided_claim_cannot_be_sent_back():
    decide("CLM-1002", "decline", 0)
    assert fail("CLM-1002").status_code == 409
    assert client.get("/api/claims/CLM-1002").json()["status"] == "decided"
    assert fail("CLM-9999").status_code == 404


def test_approve_under_the_limit_then_pay():
    claim = decide("CLM-1001").json()
    assert (
        claim | {"status": "decided", "decision": "approve", "payout": 420.0} == claim
    )
    assert claim["policy_section"] == "3. Trip Delay"
    assert pay("CLM-1001", 400).status_code == 409
    assert pay("CLM-1001", 420).json()["paid_amount"] == 420.0
    assert pay("CLM-1001", 420).status_code == 409


def test_payout_over_the_limit_is_blocked_until_sign_off():
    assert decide("CLM-1003", payout=1250).json()["status"] == "awaiting_signoff"
    response = pay("CLM-1003", 1250)
    assert response.status_code == 403
    assert "sign-off" in response.json()["detail"]
    assert client.get("/api/claims/CLM-1003").json()["paid_amount"] is None

    assert sign_off("CLM-1003", "HND-99").status_code == 404
    claim = sign_off("CLM-1003").json()
    assert claim["status"] == "decided"
    assert claim["signed_off_by"] == "HND-01"
    assert claim["paid_amount"] == 1250.0
    assert pay("CLM-1003", 1250).status_code == 409
    assert sign_off("CLM-1003").status_code == 409


@pytest.mark.parametrize(
    ("decision", "payout", "status_code"),
    [
        ("decline", 10, 422),
        ("refer", 5, 422),
        ("approve", 0, 422),
        ("pay", 100, 422),
        ("refer", 0, 200),
    ],
)
def test_decision_rules(decision, payout, status_code):
    assert decide("CLM-1002", decision, payout).status_code == status_code


def test_decision_needs_a_claim_in_progress():
    response = client.post(
        "/api/claims/CLM-1004/decision",
        json={
            "decision": "refer",
            "payout": 0,
            "reason": "x",
            "policy_section": "x",
        },
    )
    assert response.status_code == 409


def test_unapproved_claim_cannot_be_paid():
    decide("CLM-1005", "decline", 0)
    assert pay("CLM-1005", 100).status_code == 409
    assert sign_off("CLM-1005").status_code == 409


def test_steps_round_trip():
    for kind, text in [("tool_call", "get_claim(CLM-1001)"), ("message", "Done.")]:
        client.post(
            "/api/claims/CLM-1001/steps",
            json={"thread_id": "t1", "kind": kind, "text": text},
        )
    steps = client.get("/api/claims/CLM-1001/steps").json()
    assert [(s["kind"], s["text"], s["thread_id"]) for s in steps] == [
        ("tool_call", "get_claim(CLM-1001)", "t1"),
        ("message", "Done.", "t1"),
    ]
    assert steps[0]["created_at"]
    assert client.get("/api/claims/CLM-9999/steps").status_code == 404
