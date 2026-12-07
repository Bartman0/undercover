"""Stub chat models that stand in for the real model in tests."""

import itertools
import re

from langchain_core.language_models.fake_chat_models import GenericFakeChatModel
from langchain_core.messages import AIMessage, BaseMessage, ToolMessage
from langchain_core.outputs import ChatGeneration, ChatResult

ids = itertools.count()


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


class ClaimStub(StubModel):
    """A claim agent's model that declines any claim, timing out `fail` times first."""

    fail: dict[str, int] = {}

    def _generate(self, messages, *args, **kwargs):
        claim_id = re.findall(r"CLM-\d+", messages[1].text)[0]
        if self.fail.get(claim_id):
            self.fail[claim_id] -= 1
            raise TimeoutError("the provider timed out")
        if any(isinstance(m, ToolMessage) for m in messages):
            reply = AIMessage(content="Declined.")
        else:
            reply = calls(("decide_claim", decision(claim_id, 0, "decline")))
        return ChatResult(generations=[ChatGeneration(message=reply)])


def calls(*tool_calls):
    return AIMessage(
        content="",
        tool_calls=[
            {"name": name, "args": args, "id": f"{name}-{next(ids)}"}
            for name, args in tool_calls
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
