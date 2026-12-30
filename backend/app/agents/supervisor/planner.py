"""A short, isolated Deep Agents session with only case-bound read delegates."""
import json
from time import monotonic

from deepagents import create_deep_agent
from langchain.agents.middleware import AgentMiddleware
from langchain_core.messages import AIMessage, SystemMessage
from langchain_core.runnables import RunnableLambda

from app.observability.usage import model_call
from .checks import CHECKS, MAX_CHECKS
from .lifecycle import OWNER

MAX_CALLS = MAX_CHECKS + 1
PROMPT = """Coordinate a read-only investigation. Call task once per turn with an available
subagent_type and a short description. Start with the most informative check. Consider
its evidence before requesting another check. Never repeat a check. Use at most two checks.
Related change windows are leads only. Finish with exactly REPORT to return the evidence
or HANDOFF when conflicting evidence requires human review. Do not write a narrative."""


class DelegatePolicy(AgentMiddleware):
    """Keep built-in file tools, shell and general-purpose agents unreachable."""

    def __init__(self, provider, review):
        self.provider = provider
        self.review = review

    def _validate(self, call):
        args = call["args"]
        if (call["name"] != "task" or set(args) != {"subagent_type", "description"}
                or args["subagent_type"] not in self.review.remaining
                or not isinstance(args["description"], str) or len(args["description"]) > 512
                or len(self.review.steps) >= MAX_CHECKS):
            raise ValueError("Invalid supervisor delegation")

    def wrap_model_call(self, request, handler):
        review = self.review
        if review.calls >= MAX_CALLS or monotonic() >= review.deadline:
            raise TimeoutError("Supervisor budget exhausted")
        review.calls += 1
        remaining = review.remaining if len(review.steps) < MAX_CHECKS else []
        tools = []
        if remaining:
            task = next(t for t in request.tools if getattr(t, "name", None) == "task")
            options = " ".join(f"{key}: {CHECKS[key][0]}." for key in remaining)
            tools = [task.model_copy(update={"description": "Choose one specialist. " + options})]
        prompt = PROMPT if tools else PROMPT + "\nNo checks remain. Finish now."
        with model_call(self.provider.name, self.provider.model, "supervisor") as usage:
            response = handler(request.override(tools=tools, system_message=SystemMessage(content=prompt)))
            message, = response.result
            usage.update(message.usage_metadata or {})
            usage.update(message.response_metadata.get("token_usage") or {})
            if monotonic() > review.deadline or message.invalid_tool_calls:
                raise ValueError("Unusable supervisor response")
            if message.tool_calls:
                call, = message.tool_calls
                self._validate(call)
            elif message.text.strip() not in ("REPORT", "HANDOFF"):
                raise ValueError("Invalid supervisor disposition")
            return response

    def wrap_tool_call(self, request, handler):
        self._validate(request.tool_call)
        return handler(request)


def _delegate(review, name):
    def run(_state):
        # Ignore all model-supplied instructions. The backend binds both target and operation.
        facts = review.check(name, by="deepagents")
        return {"messages": [AIMessage(content=json.dumps(facts))]}

    return dict(name=name, description=CHECKS[name][0], runnable=RunnableLambda(run))


def coordinate(provider, review):
    agent = create_deep_agent(
        name=OWNER, model=provider.chat(timeout=6), system_prompt=PROMPT,
        subagents=[_delegate(review, name) for name in review.remaining],
        middleware=[DelegatePolicy(provider, review)],
    )
    context = dict(reason=review.reason, alerts=len(review.group["alerts"]),
                   changes=len(review.group["related_changes"]),
                   incidents=len(review.group["related_incidents"]))
    result = agent.invoke({"messages": [("user", json.dumps(context))]},
                          config={"recursion_limit": 32})
    decision = result["messages"][-1].text.strip()
    if decision not in ("REPORT", "HANDOFF") or (decision == "REPORT" and not review.steps):
        raise ValueError("Missing supervisor decision or checks")
    return decision
