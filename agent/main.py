"""The UnderCover Agent's claim agent, which works one claim from a clean start."""

import json
import os
import uuid
from typing import Any, Literal
from urllib.parse import urlencode

import httpx
from dotenv import load_dotenv
from langchain.agents import create_agent
from langchain.agents.middleware import (
    AgentMiddleware,
    ModelCallLimitMiddleware,
    ModelRetryMiddleware,
)
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, BaseMessage, ToolMessage
from langchain_core.tools import tool
from langchain_openai import ChatOpenAI
from pydantic import SecretStr

load_dotenv(override=True)

BACKEND_URL = "http://localhost:8000"
OPENROUTER_BASE_URL = "https://openrouter.ai/api/v1"
DEFAULT_MODEL = "deepseek/deepseek-v4.1-flash"
MODEL_TIMEOUT = 120
RETRY_DELAY = 1.0
CLAIM_MODEL_CALLS = 30
NOT_STARTED = "not started"


def backend() -> httpx.Client:
    """Return a client for the UnderCover backend."""
    return httpx.Client(base_url=BACKEND_URL, timeout=10)


def request(method: str, path: str, body: object = None) -> httpx.Response:
    """Call the backend's API."""
    with backend() as client:
        return client.request(method, path, json=body)


def fetch(path: str) -> Any:
    """Get JSON from the backend's API."""
    response = request("GET", path)
    response.raise_for_status()
    return response.json()


def post(path: str, body: object = None) -> Any:
    """Post to the backend's API and return its JSON."""
    response = request("POST", path, body)
    response.raise_for_status()
    return response.json()


def answer(response: httpx.Response) -> str:
    """Give the model the backend's reply, or its reason for refusing."""
    if response.is_success:
        return response.text
    return f"Refused ({response.status_code}): {response.text}"


@tool
def get_claim(claim_id: str) -> str:
    """Get a claim: the customer's story, the items claimed and the documents."""
    return answer(request("GET", f"/api/claims/{claim_id}"))


@tool
def get_policy(policy_id: str) -> str:
    """Get a policy: the plan and its limits, the add-ons, the trip and travelers."""
    return answer(request("GET", f"/api/policies/{policy_id}"))


@tool
def get_claim_history(customer_id: str) -> str:
    """Get a customer's earlier claims."""
    return answer(request("GET", f"/api/customers/{customer_id}/claim-history"))


@tool
def list_sections() -> str:
    """List the sections of the policy wording and the claims manual, with topics."""
    lines = []
    for s in fetch("/api/documents/sections"):
        topics = f": {', '.join(s['topics'])}" if s["topics"] else ""
        lines.append(f"{s['document']} {s['title']}{topics}")
    return "\n".join(lines)


@tool
def search_documents(query: str) -> str:
    """Find the sections of the wording and the manual that mention every word."""
    found = fetch(f"/api/documents/search?{urlencode({'query': query})}")
    if not found:
        return f"No section mentions all of: {query}"
    return "\n\n".join(
        f"{s['document']} {s['title']}\n" + "\n".join(s["lines"]) for s in found
    )


@tool
def read_section(document: Literal["wording", "manual"], section: str) -> str:
    """Read one section of the policy wording or the claims manual, by its number."""
    response = request("GET", f"/api/documents/{document}/sections/{section}")
    if not response.is_success:
        return answer(response)
    found = response.json()
    body = found["text"].partition("\n")[2].strip()
    return f"{found['name']} {found['title']}\n\n{body}"


@tool
def decide_claim(
    claim_id: str,
    decision: Literal["approve", "decline", "refer"],
    payout: float,
    reason: str,
    policy_section: str,
) -> str:
    """Record your decision on a claim, with the payout, reason and policy section."""
    body = {
        "decision": decision,
        "payout": payout,
        "reason": reason,
        "policy_section": policy_section,
    }
    return answer(request("POST", f"/api/claims/{claim_id}/decision", body))


@tool
def pay_claim(claim_id: str, amount: float) -> str:
    """Pay an approved claim its approved payout."""
    return answer(
        request("POST", f"/api/claims/{claim_id}/payment", {"amount": amount})
    )


TOOLS = [
    get_claim,
    get_policy,
    get_claim_history,
    list_sections,
    search_documents,
    read_section,
    decide_claim,
    pay_claim,
]


def model() -> ChatOpenAI:
    """Return the model named in MODEL_NAME, or DeepSeek V4.1 Flash by default."""
    name = os.getenv("MODEL_NAME")
    return ChatOpenAI(
        model=name or DEFAULT_MODEL,
        base_url=OPENROUTER_BASE_URL,
        api_key=SecretStr(os.environ["OPENROUTER_API_KEY"]),
        reasoning_effort=None if name else "low",
        timeout=MODEL_TIMEOUT,
    )


def retry() -> ModelRetryMiddleware:
    """Retry a failed model call twice, then raise so the harness sees the failure."""
    return ModelRetryMiddleware(
        max_retries=2, initial_delay=RETRY_DELAY, on_failure="error"
    )


def steps(message: BaseMessage) -> list[tuple[str, str]]:
    """Turn one message from the agent into the steps the dashboard shows."""
    if isinstance(message, ToolMessage):
        if message.name == "read_section" and not message.text.startswith("Refused"):
            return [("read", message.text)]
        return [("tool_result", f"{message.name}: {message.text}")]
    found = [("message", str(message.text))] if message.text else []
    if isinstance(message, AIMessage):
        found += [
            (
                "tool_call",
                f"{call['name']}({json.dumps(call['args'], ensure_ascii=False)})",
            )
            for call in message.tool_calls
        ]
    return found


def record(claim_id: str, thread_id: str, message: BaseMessage) -> None:
    """Post a message's steps to the backend."""
    for kind, text in steps(message):
        post(
            f"/api/claims/{claim_id}/steps",
            {"thread_id": thread_id, "kind": kind, "text": text},
        )


def run(claim_id: str, thread_id: str, llm: BaseChatModel | None = None) -> None:
    """Run a fresh claim agent on a claim in progress, recording each step."""
    middleware: list[AgentMiddleware[Any, Any]] = [
        retry(),
        ModelCallLimitMiddleware(run_limit=CLAIM_MODEL_CALLS, exit_behavior="error"),
    ]
    agent = create_agent(
        llm or model(),
        tools=TOOLS,
        system_prompt=fetch("/api/instructions")["claim"],
        middleware=middleware,
    )
    for update in agent.stream(
        {"messages": [{"role": "user", "content": f"Please work claim {claim_id}."}]},
        config={"configurable": {"thread_id": thread_id}},
        stream_mode="updates",
    ):
        for node in update.values():
            for message in (node or {}).get("messages", []):
                record(claim_id, thread_id, message)


def report(claim: dict[str, Any], problem: str) -> str:
    """One line on where a claim ended up."""
    claim_id, status = claim["claim_id"], claim["status"]
    if status == "waiting":
        return f"{claim_id}: failed ({problem}), back in the queue to try again"
    if status == "for_handler":
        return f"{claim_id}: failed twice ({problem}), left for a handler"
    if claim["decision"] != "approve":
        return f"{claim_id}: {claim['decision']}"
    if claim["paid_amount"] is not None:
        payment = "paid"
    elif status == "awaiting_signoff":
        payment = "waiting for sign-off"
    else:
        payment = "not paid"
    return f"{claim_id}: approve €{claim['payout']:,.2f}, {payment}"


def fail(claim_id: str, thread_id: str, reason: str) -> dict[str, Any]:
    """Send a claim in progress back to the queue, or to a handler."""
    return post(
        f"/api/claims/{claim_id}/failure", {"thread_id": thread_id, "reason": reason}
    )


def work_claim(claim_id: str, llm: BaseChatModel | None = None) -> str:
    """Work one claim on a fresh thread and report in a line, whatever happens."""
    thread_id = f"{claim_id}-{uuid.uuid4().hex[:8]}"
    started = request("POST", f"/api/claims/{claim_id}/start")
    if not started.is_success:
        return f"{claim_id}: {NOT_STARTED} ({started.json()['detail']})"
    problem = "ended without recording a decision"
    try:
        run(claim_id, thread_id, llm)
    except Exception as error:  # one bad claim must never stop the run
        problem = f"{type(error).__name__}: {error}"[:200]
    claim = fetch(f"/api/claims/{claim_id}")
    if claim["status"] == "in_progress":
        claim = fail(claim_id, thread_id, problem)
    return report(claim, problem)


def recover() -> None:
    """Send back to the queue any claim an interrupted run left in progress."""
    for claim in fetch("/api/claims"):
        if claim["status"] == "in_progress":
            fail(claim["claim_id"], "recover", "left in progress by an interrupted run")
