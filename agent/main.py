"""The UnderCover Agent."""

import json
import os
from typing import Any, Literal

import httpx
from dotenv import load_dotenv
from langchain.agents import create_agent
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, BaseMessage, ToolMessage
from langchain_core.tools import tool
from langchain_openai import ChatOpenAI
from pydantic import SecretStr

load_dotenv(override=True)

BACKEND_URL = "http://localhost:8000"
OPENROUTER_BASE_URL = "https://openrouter.ai/api/v1"
DEFAULT_MODEL = "openai/gpt-6-luna"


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


TOOLS = [get_claim, get_policy, get_claim_history, decide_claim, pay_claim]


def model() -> ChatOpenAI:
    """Return the model named in MODEL_NAME, or GPT-6 Luna by default."""
    name = os.getenv("MODEL_NAME")
    return ChatOpenAI(
        model=name or DEFAULT_MODEL,
        base_url=OPENROUTER_BASE_URL,
        api_key=SecretStr(os.environ["OPENROUTER_API_KEY"]),
        reasoning_effort=None if name else "low",
    )


def steps(message: BaseMessage) -> list[tuple[str, str]]:
    """Turn one message from the agent into the steps the dashboard shows."""
    if isinstance(message, ToolMessage):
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
        body = {"thread_id": thread_id, "kind": kind, "text": text}
        request("POST", f"/api/claims/{claim_id}/steps", body).raise_for_status()


def run(claim_id: str, thread_id: str, llm: BaseChatModel | None = None) -> str:
    """Work one claim, record each step, and return the agent's final reply."""
    request("POST", f"/api/claims/{claim_id}/start").raise_for_status()
    instructions = fetch("/api/instructions")["text"]
    wording = fetch("/api/policy-wording")["text"]
    agent = create_agent(
        llm or model(), tools=TOOLS, system_prompt=f"{instructions}\n\n{wording}"
    )
    reply = ""
    for update in agent.stream(
        {"messages": [{"role": "user", "content": f"Please work claim {claim_id}."}]},
        config={"configurable": {"thread_id": thread_id}},
        stream_mode="updates",
    ):
        for message in [m for node in update.values() for m in node["messages"]]:
            record(claim_id, thread_id, message)
            reply = str(message.text)
    return reply
