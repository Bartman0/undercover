import json

from fastapi.testclient import TestClient

from backend import store
from backend.main import app

client = TestClient(app)


def test_health():
    assert client.get("/api/health").json() == {"status": "ok"}


def test_queue_in_order_and_waiting():
    claims = client.get("/api/claims").json()
    queue = json.loads((store.DATA / "claims.json").read_text())
    assert [c["claim_id"] for c in claims] == [c["claim_id"] for c in queue]
    assert len(claims) == 25
    assert {c["status"] for c in claims} == {"waiting"}
    expected = {
        "claim_id": "CLM-1001",
        "customer_name": "Maya Patel",
        "claim_type": "trip_delay",
        "amount_claimed": 420.0,
        "submitted_on": "2026-06-24",
        "decision": None,
        "paid_amount": None,
    }
    assert {key: claims[0][key] for key in expected} == expected


def test_get_claim():
    claim = client.get("/api/claims/CLM-1001").json()
    assert claim["story"].startswith("My flight home from Rome")
    assert len(claim["items"]) == 3
    assert len(claim["documents"]) == 4
    assert claim["status"] == "waiting"
    assert client.get("/api/claims/CLM-9999").status_code == 404


def test_get_policy_with_plan_and_add_ons():
    policy = client.get("/api/policies/POL-2001").json()
    assert policy["plan_details"]["name"] == "UnderCover Premium"
    assert policy["plan_details"]["deductible"] == 50.0
    assert policy["plan_details"]["deductible_applies_to"] == [
        "baggage",
        "emergency_medical",
    ]
    assert policy["add_on_details"] == []
    with_add_ons = next(
        p
        for p in json.loads((store.DATA / "policies.json").read_text())
        if p["add_ons"]
    )
    details = client.get(f"/api/policies/{with_add_ons['policy_id']}").json()[
        "add_on_details"
    ]
    assert [a["add_on"] for a in details] == with_add_ons["add_ons"]
    assert client.get("/api/policies/POL-0000").status_code == 404


def test_claim_history_without_contact_details():
    history = client.get("/api/customers/CUS-3001/claim-history").json()
    assert history["name"] == "Maya Patel"
    assert [c["claim_id"] for c in history["previous_claims"]] == ["CLM-0412"]
    assert {"email", "phone", "address", "date_of_birth"}.isdisjoint(history)
    assert client.get("/api/customers/CUS-0000/claim-history").status_code == 404


def test_instructions_and_handlers():
    instructions = client.get("/api/instructions").json()
    assert instructions["queue"].startswith("# ")
    assert instructions["claim"].startswith("# ")
    assert client.get("/api/policy-wording").status_code == 404
    assert [h["handler_id"] for h in client.get("/api/handlers").json()] == [
        "HND-01",
        "HND-02",
        "HND-03",
    ]


def test_list_sections():
    found = client.get("/api/documents/sections").json()
    numbers = {
        document: [s["section"] for s in found if s["document"] == document]
        for document in ("wording", "manual")
    }
    assert numbers == {
        "wording": [str(n) for n in range(1, 13)],
        "manual": [str(n) for n in range(1, 15)],
    }
    notes = next(s for s in found if (s["document"], s["section"]) == ("manual", "7"))
    assert {"Wild animals", "Pre-existing conditions"} <= set(notes["topics"])
    assert "text" not in notes


def test_read_section():
    section = client.get("/api/documents/manual/sections/9").json()
    assert (section["name"], section["title"]) == ("Claims manual", "9. Repeat claims")
    assert "third claim within any 12 month period" in section["text"]
    assert client.get("/api/documents/manual/sections/99").status_code == 404
    assert client.get("/api/documents/evals/sections/1").status_code == 404


def test_search_documents():
    found = client.get("/api/documents/search", params={"query": "wild animal"}).json()
    assert [(s["document"], s["section"]) for s in found] == [("manual", "7")]
    assert found[0]["lines"][0].startswith("**Wild animals.**")
    meals = client.get(
        "/api/documents/search", params={"query": "Meals receipts"}
    ).json()
    assert ("manual", "10") in [(s["document"], s["section"]) for s in meals]
    assert client.get("/api/documents/search", params={"query": "zebra"}).json() == []


def test_seed_keeps_evals_and_security_out(monkeypatch):
    read = []
    original = store.load
    monkeypatch.setattr(store, "load", lambda name: read.append(name) or original(name))
    store.seed()
    assert read
    assert not [name for name in read if name.startswith(("evals", "security"))]
    ids = {c["claim_id"] for c in client.get("/api/claims").json()}
    assert "CLM-1901" not in ids


def test_seed_restores_the_queue():
    with store.connect() as conn:
        conn.execute("UPDATE claims SET status = 'decided'")
    store.seed()
    assert {c["status"] for c in client.get("/api/claims").json()} == {"waiting"}
