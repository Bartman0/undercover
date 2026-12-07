"""The UnderCover Agent's queue agent, which runs the queue and hands out each claim."""

import json
from typing import Any, Literal, TypedDict

from langchain.agents import create_agent
from langchain.agents.middleware import AgentState, after_model
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, HumanMessage
from langchain_core.tools import BaseTool, tool
from langgraph.runtime import Runtime

from agent.main import (
    NOT_STARTED,
    answer,
    fetch,
    model,
    post,
    recover,
    request,
    retry,
    work_claim,
)

MAX_NUDGES = 3


class Todo(TypedDict):
    content: str
    status: Literal["to_do", "in_progress", "done", "for_handler"]


def waiting() -> list[dict[str, Any]]:
    """The claims waiting in the queue, oldest submission first."""
    claims = [c for c in fetch("/api/claims") if c["status"] == "waiting"]
    return sorted(claims, key=lambda c: c["submitted_on"])


def describe(call: Any) -> str:
    """One line on a tool call the queue agent made."""
    if call["name"] == "write_todos":
        todos = call["args"].get("todos", [])
        started = sum(t.get("status") != "to_do" for t in todos)
        return f"write_todos: {len(todos)} items, {started} started or finished"
    return f"{call['name']}({json.dumps(call['args'], ensure_ascii=False)})"


class QueueRun:
    """One run of the queue: its cap, the claims it has worked and its reminders."""

    def __init__(self, cap: int, claim_llm: BaseChatModel | None) -> None:
        self.cap = cap
        self.claim_llm = claim_llm
        self.run_id: int = post("/api/runs", {"cap": cap})["run_id"]
        self.worked: set[str] = set()
        self.nudges = 0

    def missed(self) -> list[str]:
        """The waiting claims this run can still work: retries, and new ones if room."""
        room = len(self.worked) < self.cap
        return [
            c["claim_id"] for c in waiting() if room or c["claim_id"] in self.worked
        ]

    def reminder(self, otherwise: str = "") -> str:
        """What's left before the run may finish, at most MAX_NUDGES times."""
        if self.nudges >= MAX_NUDGES:
            return ""
        left = self.missed()
        text = (
            f"Before you finish: {', '.join(left)} still waiting within this"
            " run's cap. Work them, then finish."
            if left
            else otherwise
        )
        self.nudges += bool(text)
        return text

    def list_waiting_claims(self) -> str:
        """List the waiting claims, oldest first, and how many this run may start."""
        lines = [
            f"{c['claim_id']}, submitted {c['submitted_on']}, {c['claim_type']},"
            f" €{c['amount_claimed']:,.2f}: {c['summary']}"
            + (" (tried before in this run)" if c["claim_id"] in self.worked else "")
            for c in waiting()
        ]
        return (
            f"This run may start {self.cap - len(self.worked)} more claims. Trying"
            " a claim again doesn't count.\n"
            + ("\n".join(lines) or "No claims are waiting.")
        )

    def write_todos(self, todos: list[Todo]) -> str:
        """Write your to-do list in full, replacing the last one."""
        path = f"/api/runs/{self.run_id}/todos"
        return answer(request("PUT", path, {"todos": todos}))

    def work_claim(self, claim_id: str) -> str:
        """Hand one claim to a fresh claim agent and get back a line on how it ended."""
        if claim_id not in self.worked and len(self.worked) >= self.cap:
            return f"{claim_id}: {NOT_STARTED}, this run's cap of {self.cap} is reached"
        line = work_claim(claim_id, self.claim_llm)
        if NOT_STARTED not in line:
            self.worked.add(claim_id)
        return line

    def finish_run(self, summary: str) -> str:
        """Finish the run with a short summary for the handlers. Call it last."""
        reminder = self.reminder()
        if reminder:
            return f"Not finished. {reminder}"
        post(f"/api/runs/{self.run_id}/finish", {"summary": summary})
        return "The run is finished."

    def check_before_finishing(
        self, state: AgentState[Any], runtime: Runtime[None]
    ) -> dict[str, Any] | None:
        """Send the agent back to work if it stops with claims left or no summary."""
        last = state["messages"][-1]
        if isinstance(last, AIMessage) and last.tool_calls:
            return None
        finished = fetch("/api/runs/current")["summary"] is not None
        reminder = self.reminder("" if finished else "Call finish_run with a summary.")
        if not reminder:
            return None
        return {"messages": [HumanMessage(reminder)], "jump_to": "model"}

    def tools(self) -> list[BaseTool]:
        """The queue agent's tools."""
        return [
            tool(self.list_waiting_claims),
            tool(self.write_todos),
            tool(self.work_claim),
            tool(self.finish_run),
        ]


def run_queue(
    cap: int | None = None,
    queue_llm: BaseChatModel | None = None,
    claim_llm: BaseChatModel | None = None,
) -> str:
    """Work the waiting claims, at most `cap` of them, and return the summary."""
    recover()
    cap = cap or len(waiting())
    if not cap:
        return "No claims are waiting."
    run = QueueRun(cap, claim_llm)
    check = after_model(can_jump_to=["model"], name="CheckBeforeFinishing")
    agent = create_agent(
        queue_llm or model(),
        tools=run.tools(),
        system_prompt=fetch("/api/instructions")["queue"],
        middleware=[retry(), check(run.check_before_finishing)],
    )
    reply = ""
    for update in agent.stream(
        {"messages": [{"role": "user", "content": "Please work the queue."}]},
        config={"configurable": {"thread_id": f"run-{run.run_id}"}},
        stream_mode="updates",
    ):
        for message in (update.get("model") or {}).get("messages", []):
            for call in message.tool_calls:
                print(describe(call))
            reply = str(message.text) or reply
    summary = fetch("/api/runs/current")["summary"]
    if summary is None:
        summary = post(f"/api/runs/{run.run_id}/finish", {"summary": reply})["summary"]
    return summary
