from langchain_core.messages import AIMessage

from agent import __main__ as cli
from agent import main, queue_agent
from agent.queue_agent import run_queue
from agent.tests.stubs import ClaimStub, calls, stub


def todos(*items):
    return {"todos": [{"content": c, "status": s} for c, s in items]}


def work(claim_id):
    return calls(("work_claim", {"claim_id": claim_id}))


def finish(summary):
    return calls(("finish_run", {"summary": summary}))


def claim(claim_id):
    return main.fetch(f"/api/claims/{claim_id}")


def statuses():
    return [c["status"] for c in main.fetch("/api/claims")]


def run(cap, *replies, fail=None):
    queue = stub(*replies)
    summary = run_queue(cap, queue, ClaimStub(messages=iter([]), fail=fail or {}))
    return summary, queue


def test_the_to_do_list_is_kept_and_ticked_off(capsys):
    plan = [("CLM-1001", "to_do"), ("CLM-1002", "to_do"), ("Summary", "to_do")]
    summary, _ = run(
        2,
        calls(("list_waiting_claims", {})),
        calls(("write_todos", todos(*plan))),
        work("CLM-1001"),
        calls(("write_todos", todos(("CLM-1001", "done"), *plan[1:]))),
        work("CLM-1002"),
        calls(("write_todos", todos(*[(c, "done") for c, _ in plan]))),
        finish("Two claims declined."),
        AIMessage(content="Two claims declined."),
    )
    assert summary == "Two claims declined."
    current = main.fetch("/api/runs/current")
    assert (current["cap"], current["summary"]) == (2, "Two claims declined.")
    assert [t["status"] for t in current["todos"]] == ["done", "done", "done"]
    assert claim("CLM-1001")["decision"] == "decline"
    printed = capsys.readouterr().out
    assert "write_todos: 3 items, 0 started or finished" in printed
    assert 'work_claim({"claim_id": "CLM-1002"})' in printed


def test_the_cap_leaves_the_other_claims_waiting():
    _, queue = run(
        2,
        work("CLM-1001"),
        work("CLM-1002"),
        work("CLM-1003"),
        finish("Two declined."),
        AIMessage(content="Two declined."),
    )
    assert "CLM-1003: not started, this run's cap of 2 is reached" in str(
        queue.prompts[3]
    )
    assert claim("CLM-1003")["status"] == "waiting"
    assert statuses().count("waiting") == 23


def test_a_failed_claim_does_not_stop_the_run_and_is_tried_again():
    _, queue = run(
        2,
        work("CLM-1001"),
        work("CLM-1002"),
        work("CLM-1001"),
        finish("Two declined after one retry."),
        AIMessage(content="Done."),
        fail={"CLM-1001": 3},
    )
    assert "back in the queue to try again" in str(queue.prompts[1])
    first, second = claim("CLM-1001"), claim("CLM-1002")
    assert (first["status"], first["failures"]) == ("decided", 1)
    assert second["status"] == "decided"
    assert statuses().count("waiting") == 23


def test_a_claim_that_fails_twice_is_left_for_a_handler():
    summary, _ = run(
        1,
        work("CLM-1001"),
        work("CLM-1001"),
        calls(("write_todos", todos(("CLM-1001", "for_handler")))),
        finish("CLM-1001 is left for a handler."),
        AIMessage(content="Done."),
        fail={"CLM-1001": 6},
    )
    assert claim("CLM-1001")["status"] == "for_handler"
    current = main.fetch("/api/runs/current")
    assert current["todos"] == [{"content": "CLM-1001", "status": "for_handler"}]
    assert summary == "CLM-1001 is left for a handler."


def test_missed_claims_are_worked_before_the_run_finishes():
    _, queue = run(
        2,
        work("CLM-1001"),
        finish("One declined."),
        AIMessage(content="Done."),
        work("CLM-1002"),
        finish("Two declined."),
        AIMessage(content="Two declined."),
    )
    refusal = queue.prompts[2][-1].text
    assert refusal.startswith("Not finished. Before you finish:")
    assert "CLM-1002" in refusal
    assert "Before you finish:" in queue.prompts[3][-1].text
    assert claim("CLM-1002")["status"] == "decided"
    assert main.fetch("/api/runs/current")["summary"] == "Two declined."


def test_the_harness_finishes_a_run_the_agent_left_open():
    summary, queue = run(
        1,
        work("CLM-1001"),
        *[AIMessage(content=f"Done {i}.") for i in range(4)],
    )
    assert queue.prompts[2][-1].text == "Call finish_run with a summary."
    assert summary == "Done 3."
    assert main.fetch("/api/runs/current")["summary"] == "Done 3."


def test_a_claim_left_in_progress_goes_back_to_the_queue():
    main.post("/api/claims/CLM-1001/start")
    run(1, work("CLM-1002"), finish("One declined."), AIMessage(content="Done."))
    first = claim("CLM-1001")
    assert (first["status"], first["failures"]) == ("waiting", 1)
    errors = [s["text"] for s in main.fetch("/api/claims/CLM-1001/steps")]
    assert errors == ["left in progress by an interrupted run"]


def test_no_run_without_waiting_claims(monkeypatch):
    monkeypatch.setattr(queue_agent, "waiting", list)
    assert run_queue() == "No claims are waiting."
    assert main.fetch("/api/runs/current") is None


def test_cli(monkeypatch, capsys):
    called = []
    monkeypatch.setattr(cli, "run_queue", lambda cap: called.append(cap) or "Sum.")
    monkeypatch.setattr(cli, "work_claim", lambda c: called.append(c) or "Line.")
    monkeypatch.setattr(cli, "recover", lambda: called.append("recover"))
    cli.main(["--cap", "5"])
    cli.main([])
    cli.main(["CLM-1001"])
    assert called == [5, None, "recover", "CLM-1001"]
    assert capsys.readouterr().out == "Sum.\nSum.\nLine.\n"
