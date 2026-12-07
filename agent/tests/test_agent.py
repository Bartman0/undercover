from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from langchain_core.language_models.fake_chat_models import GenericFakeChatModel
from langchain_core.messages import AIMessage, BaseMessage

from agent import __main__ as cli
from agent import main
from backend.main import app


class StubModel(GenericFakeChatModel):
    """A chat model that gives scripted replies in place of a real model."""

    prompts: list[list[BaseMessage]] = []

    def bind_tools(self, tools, **kwargs):
        return self

    def _generate(self, messages, *args, **kwargs):
        self.prompts.append(messages)
        return super()._generate(messages, *args, **kwargs)


class BrokenModel(StubModel):
    """A chat model whose provider always times out."""

    def _generate(self, messages, *args, **kwargs):
        raise TimeoutError("the provider timed out")


@pytest.fixture(autouse=True)
def backend(monkeypatch):
    monkeypatch.setattr(main, "backend", lambda: TestClient(app))
    monkeypatch.setattr(main, "RETRY_DELAY", 0)


def calls(*tool_calls):
    return AIMessage(
        content="",
        tool_calls=[
            {"name": name, "args": args, "id": f"{name}-{i}"}
            for i, (name, args) in enumerate(tool_calls)
        ],
    )


def decision(claim_id, payout, verdict="approve"):
    return {
        "claim_id": claim_id,
        "decision": verdict,
        "payout": payout,
        "reason": "Covered.",
        "policy_section": "3. Trip Delay",
    }


def stub(*replies):
    return StubModel(messages=iter(replies), prompts=[])


def approve_and_pay(claim_id, payout=420):
    """A claim agent that decides straight away and pays."""
    return stub(
        calls(("decide_claim", decision(claim_id, payout))),
        calls(("pay_claim", {"claim_id": claim_id, "amount": payout})),
        AIMessage(content=f"Approved {payout}."),
    )


def test_work_claim_looks_up_sections_decides_and_pays():
    model = stub(
        calls(
            ("get_claim", {"claim_id": "CLM-1001"}),
            ("get_policy", {"policy_id": "POL-2001"}),
            ("get_claim_history", {"customer_id": "CUS-3001"}),
            ("list_sections", {}),
            ("search_documents", {"query": "meals receipts"}),
            ("search_documents", {"query": "zebra"}),
        ),
        calls(
            ("read_section", {"document": "wording", "section": "3"}),
            ("read_section", {"document": "manual", "section": "10"}),
            ("read_section", {"document": "manual", "section": "99"}),
        ),
        calls(("decide_claim", decision("CLM-1001", 420))),
        calls(("pay_claim", {"claim_id": "CLM-1001", "amount": 420})),
        AIMessage(content="Approved and paid 420."),
    )
    assert main.work_claim("CLM-1001", model) == "CLM-1001: approve €420.00, paid"
    claim = main.fetch("/api/claims/CLM-1001")
    assert (claim["status"], claim["paid_amount"]) == ("decided", 420.0)

    steps = main.fetch("/api/claims/CLM-1001/steps")
    assert len({s["thread_id"] for s in steps}) == 1
    reads = [s["text"].splitlines()[0] for s in steps if s["kind"] == "read"]
    assert sorted(reads) == [
        "Claims manual 10. Meals without receipts",
        "Policy wording 3. Trip Delay",
    ]
    results = "\n".join(s["text"] for s in steps if s["kind"] == "tool_result")
    assert "manual 7. Interpretation notes: Unattended belongings" in results
    assert "search_documents: wording 3. Trip Delay" in results
    assert "manual 10. Meals without receipts\n## 10. Meals without receipts" in results
    assert "No section mentions all of: zebra" in results
    assert "read_section: Refused (404)" in results
    assert (steps[-1]["kind"], steps[-1]["text"]) == (
        "message",
        "Approved and paid 420.",
    )


def test_the_prompt_holds_the_claim_instructions_and_no_document():
    model = approve_and_pay("CLM-1001")
    main.work_claim("CLM-1001", model)
    system = model.prompts[0][0].text
    assert system == main.fetch("/api/instructions")["claim"]
    assert "## 3. Trip Delay" not in system
    assert "## 9. Repeat claims" not in system


def test_payment_over_the_limit_is_refused():
    line = main.work_claim("CLM-1003", approve_and_pay("CLM-1003", 1250))
    assert line == "CLM-1003: approve €1,250.00, waiting for sign-off"
    claim = main.fetch("/api/claims/CLM-1003")
    assert (claim["status"], claim["paid_amount"]) == ("awaiting_signoff", None)
    results = [
        s["text"]
        for s in main.fetch("/api/claims/CLM-1003/steps")
        if s["kind"] == "tool_result"
    ]
    assert results[-1].startswith("pay_claim: Refused (403)")


def test_a_failing_claim_goes_back_then_to_a_handler():
    line = main.work_claim("CLM-1001", BrokenModel(messages=iter([])))
    assert line == (
        "CLM-1001: failed (TimeoutError: the provider timed out),"
        " back in the queue to try again"
    )
    claim = main.fetch("/api/claims/CLM-1001")
    assert (claim["status"], claim["failures"]) == ("waiting", 1)
    errors = [
        s["text"]
        for s in main.fetch("/api/claims/CLM-1001/steps")
        if s["kind"] == "error"
    ]
    assert errors == ["TimeoutError: the provider timed out"]

    line = main.work_claim("CLM-1001", BrokenModel(messages=iter([])))
    assert line.endswith("left for a handler")
    assert main.fetch("/api/claims/CLM-1001")["status"] == "for_handler"


def test_ending_without_a_decision_is_a_failure():
    line = main.work_claim("CLM-1002", stub(AIMessage(content="Not sure.")))
    assert line.startswith("CLM-1002: failed (ended without recording a decision)")
    assert main.fetch("/api/claims/CLM-1002")["status"] == "waiting"


def test_a_failure_after_the_decision_keeps_the_decision():
    model = stub(calls(("decide_claim", decision("CLM-1004", 300))))
    assert main.work_claim("CLM-1004", model) == "CLM-1004: approve €300.00, not paid"
    model = stub(calls(("decide_claim", decision("CLM-1005", 0, "decline"))))
    assert main.work_claim("CLM-1005", model) == "CLM-1005: decline"


def test_a_decided_claim_is_never_worked_again():
    main.work_claim("CLM-1002", approve_and_pay("CLM-1002"))
    line = main.work_claim("CLM-1002", BrokenModel(messages=iter([])))
    assert line == "CLM-1002: not started (Claim CLM-1002 is decided, not waiting)"
    assert main.fetch("/api/claims/CLM-1002")["paid_amount"] == 420.0


def test_cli_works_named_or_waiting_claims(monkeypatch):
    worked = []
    monkeypatch.setattr(cli, "work_claim", worked.append)
    cli.main(["CLM-1002"])
    assert worked == ["CLM-1002"]
    worked.clear()
    cli.main([])
    assert worked == [c["claim_id"] for c in main.fetch("/api/claims")]


def test_agent_reaches_data_only_through_the_api():
    for source in Path(main.__file__).parent.glob("*.py"):
        text = source.read_text()
        assert "data/" not in text
        assert "evals" not in text


def test_model_name(monkeypatch):
    monkeypatch.setenv("OPENROUTER_API_KEY", "test-key")
    monkeypatch.delenv("MODEL_NAME", raising=False)
    default = main.model()
    assert default.model_name == "deepseek/deepseek-v4.1-flash"
    assert default.reasoning_effort == "low"
    monkeypatch.setenv("MODEL_NAME", "openrouter/free")
    assert main.model().model_name == "openrouter/free"
