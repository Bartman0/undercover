"""The SQLite store, seeded from the records in data/."""

import json
import os
import sqlite3
from collections.abc import Iterator
from contextlib import closing, contextmanager
from pathlib import Path
from typing import Any

DATA = Path(__file__).resolve().parent.parent / "data"
DEFAULT_DB = Path(__file__).resolve().parent / "undercover.db"

SCHEMA = """
CREATE TABLE claims (
    claim_id TEXT PRIMARY KEY,
    position INTEGER NOT NULL,
    data TEXT NOT NULL,
    status TEXT NOT NULL,
    decision TEXT,
    payout REAL,
    reason TEXT,
    policy_section TEXT,
    signed_off_by TEXT,
    paid_amount REAL,
    failures INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE records (
    kind TEXT NOT NULL,
    id TEXT NOT NULL,
    data TEXT NOT NULL,
    PRIMARY KEY (kind, id)
);
CREATE TABLE runs (
    run_id INTEGER PRIMARY KEY AUTOINCREMENT,
    cap INTEGER NOT NULL,
    started_at TEXT NOT NULL,
    finished_at TEXT,
    summary TEXT,
    todos TEXT NOT NULL DEFAULT '[]'
);
CREATE TABLE steps (
    step_id INTEGER PRIMARY KEY AUTOINCREMENT,
    claim_id TEXT NOT NULL,
    thread_id TEXT NOT NULL,
    kind TEXT NOT NULL,
    text TEXT NOT NULL,
    created_at TEXT NOT NULL
);
"""


def load(name: str) -> Any:
    """Read a JSON file from data/."""
    return json.loads((DATA / name).read_text())


def db_path() -> Path:
    """Return the database file, from UNDERCOVER_DB or the default."""
    return Path(os.getenv("UNDERCOVER_DB", str(DEFAULT_DB)))


def seed() -> None:
    """Rebuild the database from data/, with every claim waiting in queue order."""
    path = db_path()
    path.unlink(missing_ok=True)
    plans = load("plans.json")
    records = (
        [("policy", p["policy_id"], p) for p in load("policies.json")]
        + [("customer", c["customer_id"], c) for c in load("customers.json")]
        + [("handler", h["handler_id"], h) for h in load("handlers.json")]
        + [
            (
                "plan",
                p["plan"],
                p | {"deductible_applies_to": plans["deductible_applies_to"]},
            )
            for p in plans["plans"]
        ]
        + [("add_on", a["add_on"], a) for a in plans["add_ons"]]
    )
    with closing(sqlite3.connect(path)) as conn, conn:
        conn.executescript(SCHEMA)
        conn.executemany(
            "INSERT INTO claims (claim_id, position, data, status)"
            " VALUES (?, ?, ?, 'waiting')",
            [
                (c["claim_id"], i, json.dumps(c))
                for i, c in enumerate(load("claims.json"))
            ],
        )
        conn.executemany(
            "INSERT INTO records VALUES (?, ?, ?)",
            [(kind, key, json.dumps(data)) for kind, key, data in records],
        )


@contextmanager
def connect() -> Iterator[sqlite3.Connection]:
    """Open the database in a transaction, seeding it first if it doesn't exist."""
    if not db_path().exists():
        seed()
    with closing(sqlite3.connect(db_path())) as conn, conn:
        conn.row_factory = sqlite3.Row
        yield conn


def record(conn: sqlite3.Connection, kind: str, key: str) -> dict[str, Any] | None:
    """Return one reference record, or None if there is none."""
    row = conn.execute(
        "SELECT data FROM records WHERE kind = ? AND id = ?", (kind, key)
    ).fetchone()
    return json.loads(row["data"]) if row else None


def records(conn: sqlite3.Connection, kind: str) -> list[dict[str, Any]]:
    """Return every reference record of one kind."""
    rows = conn.execute("SELECT data FROM records WHERE kind = ? ORDER BY id", (kind,))
    return [json.loads(row["data"]) for row in rows]
