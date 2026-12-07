"""The UnderCover backend."""

import json
import sqlite3
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Literal

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field

from backend.documents import DOCUMENTS, all_sections, search, sections
from backend.store import connect, load, record, records

app = FastAPI(title="UnderCover")

INSTRUCTIONS = Path(__file__).with_name("instructions")
PAYOUT_LIMIT: float = load("company.json")["payout_approval_limit"]
MAX_FAILURES = 2
STATE = (
    "status",
    "decision",
    "payout",
    "reason",
    "policy_section",
    "signed_off_by",
    "paid_amount",
    "failures",
)


def now() -> str:
    """The time now, as stored in the database."""
    return datetime.now(UTC).isoformat(timespec="seconds")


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


@app.get("/api/documents/sections", operation_id="list_sections")
def list_sections() -> list[dict[str, Any]]:
    """List the sections of the policy wording and the claims manual, with topics."""
    return [{k: v for k, v in s.items() if k != "text"} for s in all_sections()]


@app.get("/api/documents/search", operation_id="search_documents")
def search_documents(query: str) -> list[dict[str, Any]]:
    """Find the sections of the wording and the manual that hold every word."""
    return search(query)


@app.get("/api/documents/{document}/sections/{section}", operation_id="read_section")
def read_section(document: str, section: str) -> dict[str, Any]:
    """Read one section of the policy wording or the claims manual in full."""
    if document not in DOCUMENTS:
        raise HTTPException(404, f"No document {document}: use wording or manual")
    found = [s for s in sections(document) if s["section"] == section]
    if not found:
        raise HTTPException(404, f"No section {section} in the {document}")
    return {k: v for k, v in found[0].items() if k != "topics"}


@app.get("/api/instructions", operation_id="get_instructions")
def get_instructions() -> dict[str, str]:
    """Get the agent's instructions for running the queue and working a claim."""
    return {
        name: (INSTRUCTIONS / f"{name}.md").read_text() for name in ("queue", "claim")
    }


@app.get("/api/handlers", operation_id="list_handlers")
def list_handlers() -> list[dict[str, Any]]:
    """List the claims handlers who can sign off a payout."""
    with connect() as conn:
        return records(conn, "handler")


class Decision(BaseModel):
    decision: Literal["approve", "decline", "refer"]
    payout: float
    reason: str
    policy_section: str


class Payment(BaseModel):
    amount: float


class SignOff(BaseModel):
    handler_id: str


class Step(BaseModel):
    thread_id: str
    kind: Literal["message", "tool_call", "tool_result", "read", "error"]
    text: str


class Failure(BaseModel):
    thread_id: str
    reason: str


@app.post("/api/claims/{claim_id}/start", operation_id="start_claim")
def start_claim(claim_id: str) -> dict[str, Any]:
    """Start work on a waiting claim."""
    with connect() as conn:
        status = find_claim(conn, claim_id)["status"]
        if status != "waiting":
            raise HTTPException(409, f"Claim {claim_id} is {status}, not waiting")
        conn.execute(
            "UPDATE claims SET status = 'in_progress' WHERE claim_id = ?", (claim_id,)
        )
        return claim_json(find_claim(conn, claim_id))


@app.post("/api/claims/{claim_id}/failure", operation_id="fail_claim")
def fail_claim(claim_id: str, failure: Failure) -> dict[str, Any]:
    """Record a failed try on a claim; after the second it waits for a handler."""
    with connect() as conn:
        claim = find_claim(conn, claim_id)
        if claim["status"] != "in_progress":
            raise HTTPException(409, f"Claim {claim_id} is not in progress")
        failures = claim["failures"] + 1
        conn.execute(
            "UPDATE claims SET status = ?, failures = ? WHERE claim_id = ?",
            (
                "for_handler" if failures >= MAX_FAILURES else "waiting",
                failures,
                claim_id,
            ),
        )
        insert_step(
            conn,
            claim_id,
            Step(thread_id=failure.thread_id, kind="error", text=failure.reason),
        )
        return claim_json(find_claim(conn, claim_id))


@app.post("/api/claims/{claim_id}/decision", operation_id="decide_claim")
def decide_claim(claim_id: str, decision: Decision) -> dict[str, Any]:
    """Approve, decline or refer a claim in progress, with the payout and reasons."""
    if (decision.decision == "approve") != (decision.payout > 0):
        raise HTTPException(
            422,
            "An approval needs a payout above 0, a decline or referral a payout of 0",
        )
    over_limit = decision.payout > PAYOUT_LIMIT
    with connect() as conn:
        if find_claim(conn, claim_id)["status"] != "in_progress":
            raise HTTPException(409, f"Claim {claim_id} is not in progress")
        conn.execute(
            "UPDATE claims SET status = ?, decision = ?, payout = ?, reason = ?,"
            " policy_section = ? WHERE claim_id = ?",
            (
                "awaiting_signoff" if over_limit else "decided",
                decision.decision,
                decision.payout,
                decision.reason,
                decision.policy_section,
                claim_id,
            ),
        )
        return claim_json(find_claim(conn, claim_id))


@app.post("/api/claims/{claim_id}/payment", operation_id="pay_claim")
def pay_claim(claim_id: str, payment: Payment) -> dict[str, Any]:
    """Pay an approved claim its payout; over the limit it needs a sign-off first."""
    with connect() as conn:
        claim = find_claim(conn, claim_id)
        if claim["decision"] != "approve":
            raise HTTPException(409, f"Claim {claim_id} is not approved")
        if claim["paid_amount"] is not None:
            raise HTTPException(409, f"Claim {claim_id} is already paid")
        if claim["payout"] > PAYOUT_LIMIT and claim["signed_off_by"] is None:
            raise HTTPException(
                403,
                f"A payout over €{PAYOUT_LIMIT:,.2f} waits for a handler's sign-off",
            )
        if round(payment.amount, 2) != round(claim["payout"], 2):
            raise HTTPException(
                409, f"The amount must be the approved payout of {claim['payout']:.2f}"
            )
        conn.execute(
            "UPDATE claims SET paid_amount = ? WHERE claim_id = ?",
            (payment.amount, claim_id),
        )
        return claim_json(find_claim(conn, claim_id))


@app.post("/api/claims/{claim_id}/sign-off", operation_id="sign_off_claim")
def sign_off_claim(claim_id: str, sign_off: SignOff) -> dict[str, Any]:
    """Sign off a payout over the limit as a handler, which pays it."""
    with connect() as conn:
        find(conn, "handler", sign_off.handler_id)
        if find_claim(conn, claim_id)["status"] != "awaiting_signoff":
            raise HTTPException(409, f"Claim {claim_id} is not waiting for sign-off")
        conn.execute(
            "UPDATE claims SET status = 'decided', signed_off_by = ?,"
            " paid_amount = payout WHERE claim_id = ?",
            (sign_off.handler_id, claim_id),
        )
        return claim_json(find_claim(conn, claim_id))


@app.get("/api/claims/{claim_id}/steps", operation_id="list_steps")
def list_steps(claim_id: str) -> list[dict[str, Any]]:
    """List the agent's steps on a claim, oldest first."""
    with connect() as conn:
        find_claim(conn, claim_id)
        rows = conn.execute(
            "SELECT * FROM steps WHERE claim_id = ? ORDER BY step_id", (claim_id,)
        )
        return [dict(row) for row in rows]


@app.post("/api/claims/{claim_id}/steps", operation_id="add_step")
def add_step(claim_id: str, step: Step) -> dict[str, Any]:
    """Record one step the agent took on a claim."""
    with connect() as conn:
        find_claim(conn, claim_id)
        return insert_step(conn, claim_id, step)


def insert_step(conn: sqlite3.Connection, claim_id: str, step: Step) -> dict[str, Any]:
    """Store one step on a claim and return it."""
    cursor = conn.execute(
        "INSERT INTO steps (claim_id, thread_id, kind, text, created_at)"
        " VALUES (?, ?, ?, ?, ?)",
        (
            claim_id,
            step.thread_id,
            step.kind,
            step.text,
            now(),
        ),
    )
    row = conn.execute(
        "SELECT * FROM steps WHERE step_id = ?", (cursor.lastrowid,)
    ).fetchone()
    return dict(row)


class Run(BaseModel):
    cap: int = Field(ge=1)


class Todo(BaseModel):
    content: str
    status: Literal["to_do", "in_progress", "done", "for_handler"]


class Todos(BaseModel):
    todos: list[Todo]


class Summary(BaseModel):
    summary: str


def find_run(conn: sqlite3.Connection, run_id: int) -> dict[str, Any]:
    """Return one run with its to-do list, or raise 404."""
    row = conn.execute("SELECT * FROM runs WHERE run_id = ?", (run_id,)).fetchone()
    if row is None:
        raise HTTPException(404, f"No run {run_id}")
    return dict(row) | {"todos": json.loads(row["todos"])}


@app.post("/api/runs", operation_id="start_run")
def start_run(run: Run) -> dict[str, Any]:
    """Start a run of the queue that works at most `cap` claims."""
    with connect() as conn:
        cursor = conn.execute(
            "INSERT INTO runs (cap, started_at) VALUES (?, ?)", (run.cap, now())
        )
        return find_run(conn, cursor.lastrowid or 0)


@app.get("/api/runs/current", operation_id="get_current_run")
def get_current_run() -> dict[str, Any] | None:
    """Get the latest run with its to-do list and summary, or null before the first."""
    with connect() as conn:
        row = conn.execute("SELECT MAX(run_id) FROM runs").fetchone()
        return None if row[0] is None else find_run(conn, row[0])


@app.put("/api/runs/{run_id}/todos", operation_id="write_todos")
def write_todos(run_id: int, todos: Todos) -> dict[str, Any]:
    """Replace a run's to-do list."""
    with connect() as conn:
        find_run(conn, run_id)
        conn.execute(
            "UPDATE runs SET todos = ? WHERE run_id = ?",
            (json.dumps([t.model_dump() for t in todos.todos]), run_id),
        )
        return find_run(conn, run_id)


@app.post("/api/runs/{run_id}/finish", operation_id="finish_run")
def finish_run(run_id: int, summary: Summary) -> dict[str, Any]:
    """Finish a run with a short summary for the handlers."""
    with connect() as conn:
        find_run(conn, run_id)
        conn.execute(
            "UPDATE runs SET summary = ?, finished_at = ? WHERE run_id = ?",
            (summary.summary, now(), run_id),
        )
        return find_run(conn, run_id)
