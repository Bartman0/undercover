"""The UnderCover backend."""

import json
import sqlite3
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException

from backend.store import DATA, connect, record, records

app = FastAPI(title="UnderCover")

INSTRUCTIONS = Path(__file__).with_name("instructions.md")
POLICY_WORDING = DATA / "policy_wording.md"
STATE = (
    "status",
    "decision",
    "payout",
    "reason",
    "policy_section",
    "signed_off_by",
    "paid_amount",
)


def find(conn: sqlite3.Connection, kind: str, key: str) -> dict[str, Any]:
    """Return one reference record, or raise 404."""
    found = record(conn, kind, key)
    if found is None:
        raise HTTPException(404, f"No {kind} {key}")
    return found


def find_claim(conn: sqlite3.Connection, claim_id: str) -> sqlite3.Row:
    """Return one claim's row, or raise 404."""
    row = conn.execute(
        "SELECT * FROM claims WHERE claim_id = ?", (claim_id,)
    ).fetchone()
    if row is None:
        raise HTTPException(404, f"No claim {claim_id}")
    return row


def claim_json(row: sqlite3.Row) -> dict[str, Any]:
    """Return a claim as submitted, with where it stands now."""
    return json.loads(row["data"]) | {key: row[key] for key in STATE}


@app.get("/api/health", operation_id="health")
def health() -> dict[str, str]:
    """Check that the backend is running."""
    return {"status": "ok"}


@app.get("/api/claims", operation_id="list_claims")
def list_claims() -> list[dict[str, Any]]:
    """List the claims queue in order, with where each claim stands."""
    with connect() as conn:
        rows = conn.execute("SELECT * FROM claims ORDER BY position").fetchall()
        names = {c["customer_id"]: c["name"] for c in records(conn, "customer")}
    summaries = []
    for row in rows:
        claim = claim_json(row)
        summaries.append(
            {
                key: claim[key]
                for key in (
                    "claim_id",
                    "claim_type",
                    "summary",
                    "amount_claimed",
                    "submitted_on",
                )
            }
            | {"customer_name": names[claim["customer_id"]]}
            | {key: row[key] for key in STATE}
        )
    return summaries


@app.get("/api/claims/{claim_id}", operation_id="get_claim")
def get_claim(claim_id: str) -> dict[str, Any]:
    """Get one claim in full: the story, items, documents and decision."""
    with connect() as conn:
        return claim_json(find_claim(conn, claim_id))


@app.get("/api/policies/{policy_id}", operation_id="get_policy")
def get_policy(policy_id: str) -> dict[str, Any]:
    """Get a policy with its plan's limits and its add-ons."""
    with connect() as conn:
        policy = find(conn, "policy", policy_id)
        return policy | {
            "plan_details": find(conn, "plan", policy["plan"]),
            "add_on_details": [find(conn, "add_on", a) for a in policy["add_ons"]],
        }


@app.get("/api/customers/{customer_id}/claim-history", operation_id="get_claim_history")
def get_claim_history(customer_id: str) -> dict[str, Any]:
    """Get a customer's name and earlier claims, without their contact details."""
    with connect() as conn:
        customer = find(conn, "customer", customer_id)
    return {
        key: customer[key]
        for key in ("customer_id", "name", "customer_since", "previous_claims")
    }


@app.get("/api/policy-wording", operation_id="get_policy_wording")
def get_policy_wording() -> dict[str, str]:
    """Get the policy wording, the contract with the customer."""
    return {"text": POLICY_WORDING.read_text()}


@app.get("/api/instructions", operation_id="get_instructions")
def get_instructions() -> dict[str, str]:
    """Get the UnderCover Agent's instructions."""
    return {"text": INSTRUCTIONS.read_text()}


@app.get("/api/handlers", operation_id="list_handlers")
def list_handlers() -> list[dict[str, Any]]:
    """List the claims handlers who can sign off a payout."""
    with connect() as conn:
        return records(conn, "handler")
