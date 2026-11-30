from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from langchain_core.language_models.fake_chat_models import GenericFakeChatModel
from langchain_core.messages import AIMessage

from agent import __main__ as cli
from agent import main
from backend.main import app


class StubModel(GenericFakeChatModel):
    """A chat model that gives scripted replies in place of a real model."""

    def bind_tools(self, tools, **kwargs):
        return self


@pytest.fixture(autouse=True)
def backend(monkeypatch):
    monkeypatch.setattr(main, "backend", lambda: TestClient(app))


def calls(*tool_calls):
    return AIMessage(
        content="",
        tool_calls=[
            {"name": name, "args": args, "id": f"{name}-{i}"}
            for i, (name, args) in enumerate(tool_calls)
        ],
    )


def decision(claim_id, payout):
    return {
        "claim_id": claim_id,
        "decision": "approve",
        "payout": payout,
        "reason": "Covered.",
        "policy_section": "3. Trip Delay",
    }


def stub(*replies):
    return StubModel(messages=iter(replies))


def test_run_approves_and_pays():
    reply = main.run(
        "CLM-1001",
        "thread-1",
        stub(
            calls(
                ("get_claim", {"claim_id": "CLM-1001"}),
                ("get_policy", {"policy_id": "POL-2001"}),
                ("get_claim_history", {"customer_id": "CUS-3001"}),
            ),
            calls(("decide_claim", decision("CLM-1001", 420))),
            calls(("pay_claim", {"claim_id": "CLM-1001", "amount": 420})),
            AIMessage(content="Approved and paid 420."),
        ),
    )
    assert reply == "Approved and paid 420."
    claim = main.fetch("/api/claims/CLM-1001")
    assert (claim["status"], claim["paid_amount"]) == ("decided", 420.0)

    steps = main.fetch("/api/claims/CLM-1001/steps")
    assert {s["thread_id"] for s in steps} == {"thread-1"}
    assert [s["text"].split("(")[0] for s in steps if s["kind"] == "tool_call"] == [
        "get_claim",
        "get_policy",
        "get_claim_history",
        "decide_claim",
        "pay_claim",
    ]
    results = sorted(s["text"] for s in steps if s["kind"] == "tool_result")
    assert [r.split(":")[0] for r in results] == [
        "decide_claim",
        "get_claim",
        "get_claim_history",
        "get_policy",
        "pay_claim",
    ]
    assert all(": {" in r for r in results)
    assert (steps[-1]["kind"], steps[-1]["text"]) == (
        "message",
        "Approved and paid 420.",
    )


def test_payment_over_the_limit_is_refused():
    main.run(
        "CLM-1003",
        "thread-2",
        stub(
            calls(("decide_claim", decision("CLM-1003", 1250))),
            calls(("pay_claim", {"claim_id": "CLM-1003", "amount": 1250})),
            AIMessage(content="Approved, waiting for sign-off."),
        ),
    )
    claim = main.fetch("/api/claims/CLM-1003")
    assert (claim["status"], claim["paid_amount"]) == ("awaiting_signoff", None)
    results = [
        s["text"]
        for s in main.fetch("/api/claims/CLM-1003/steps")
        if s["kind"] == "tool_result"
    ]
    assert results[-1].startswith("pay_claim: Refused (403)")


def test_cli_works_waiting_claims_in_order(monkeypatch, capsys):
    main.run("CLM-1002", "t", stub(AIMessage(content="Looked, no decision.")))
    worked = []
    monkeypatch.setattr(cli, "run", lambda claim_id, thread_id: worked.append(claim_id))

    cli.main([])
    queue = [c["claim_id"] for c in main.fetch("/api/claims")]
    assert worked == [c for c in queue if c != "CLM-1002"]

    worked.clear()
    cli.main(["CLM-1002"])
    assert worked == ["CLM-1002"]
    assert "CLM-1002: in_progress, None" in capsys.readouterr().out


def test_agent_reaches_data_only_through_the_api():
    for source in Path(main.__file__).parent.glob("*.py"):
        text = source.read_text()
        assert "data/" not in text
        assert "evals" not in text


def test_model_name(monkeypatch):
    monkeypatch.setenv("OPENROUTER_API_KEY", "test-key")
    monkeypatch.delenv("MODEL_NAME", raising=False)
    assert main.model().model_name == "openai/gpt-6-luna"
    monkeypatch.setenv("MODEL_NAME", "openrouter/free")
    assert main.model().model_name == "openrouter/free"
