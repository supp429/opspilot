"""Bounded, read-only investigation of an individual lab image pull failure."""
import asyncio
from datetime import UTC, datetime
import json
from typing import Literal, TypedDict

from langgraph.graph import END, StateGraph
from pydantic import BaseModel, ConfigDict

from app import rag
from app.llm import providers
from app.tools.kubernetes import client
from app.tools.kubernetes.observations import CLUSTER, CONDITION, EVENT_REASONS, NAMESPACE, PULL_SIGNALS

AGENT = "k8s-triage-agent"
MAX_DECISIONS = 2
CHECKS = ("get_pod_events", "review_changes", "search_runbooks")
CAUSES = {
    "no such host": ("The registry hostname could not be resolved. The image tag remains unverified.",
                     "Confirm the intended registry hostname and DNS resolution from the affected node."),
    "manifest unknown": ("The registry could not find the requested manifest.",
                         "Compare the repository, tag or digest and platform with the approved release."),
    "unauthorized": ("The registry rejected the pull request.",
                     "Check the pull identity and repository permissions without reading secret values."),
    "connection timeout": ("The image pull timed out before the request completed.",
                           "Review node connectivity to the registry and its availability."),
    "certificate error": ("The image pull encountered a certificate validation error.",
                          "Check the registry hostname, certificate validity and trusted issuers."),
    "rate limit": ("The registry reported a request limit.",
                   "Check the registry quota and retry interval with the registry owner."),
}


class Decision(BaseModel):
    model_config = ConfigDict(extra="forbid")
    check: Literal["get_pod_events", "review_changes", "search_runbooks", "handoff"]


class Investigation(TypedDict):
    alert: dict
    changes: list
    signals: list[str]
    completed: list[str]
    journal: list[dict]
    choices: int
    planner: str | None
    next_check: str
    selected_by: str
    knowledge: list[dict]
    retrieval: str | None
    stopped: bool
    requested: str | None
    observed_signals: list[str]


def _step(check, detail, *, by="rules", status="completed"):
    return dict(check=check, detail=detail, selected_by=by, status=status,
                at=datetime.now(UTC).isoformat(timespec="seconds"))


def _decide(state: Investigation):
    alert = state["alert"]
    remaining = [c for c in CHECKS if c not in state["completed"]]
    if not state["changes"] and "review_changes" in remaining:
        remaining.remove("review_changes")
    if not alert.get("image") and "get_pod_events" in remaining:
        remaining.remove("get_pod_events")
    if state["stopped"]:
        return {"next_check": "handoff", "selected_by": "rules"}
    if state.get("requested") in remaining:
        return {"next_check": state["requested"], "selected_by": "Local operator"}
    if len(state["signals"]) == 1:
        return {"next_check": "search_runbooks" if "search_runbooks" in remaining else "assess",
                "selected_by": "rules"}
    if not remaining:
        return {"next_check": "handoff", "selected_by": "rules"}
    fallback = {"next_check": remaining[0], "selected_by": "rules"}
    if state["choices"] >= MAX_DECISIONS:
        return fallback
    provider = providers.current(planner=True)
    if not provider or provider.name not in ("openai", "openrouter"):
        return fallback
    # The model receives only categorical evidence. It cannot set a target or pass tool arguments.
    options = [*remaining, "handoff"]
    context = dict(condition=CONDITION, signals=state["signals"], completed=state["completed"],
                   events=sorted(EVENT_REASONS.intersection(alert.get("events", []))), changes=len(state["changes"]),
                   runbook_matches=len(state["knowledge"]), allowed=options)
    prompt = ("Choose one allowed read-only check for an ambiguous Kubernetes image pull. "
              "Prefer pod events to establish the failure, then scoped runbooks or relevant changes. "
              "Handoff if the remaining checks cannot help. Return only the check. " + json.dumps(context))
    try:
        choice = provider.generate(Decision, prompt, purpose="triage_planning").check
        if choice not in options:
            raise ValueError("Unavailable check")
        return dict(next_check=choice, selected_by="GPT", planner=provider.model,
                    choices=state["choices"] + 1)
    except Exception:
        # Avoid retrying a broken planner for every remaining check.
        failure = _step("planner", "Planner unavailable or invalid choice. Continuing with rules.",
                        status="fallback")
        return {**fallback, "journal": [*state["journal"], failure], "choices": MAX_DECISIONS}


def _execute(state: Investigation):
    check, alert = state["next_check"], state["alert"]
    updates = {"completed": [*state["completed"], check]}
    status = "completed"
    if check == "get_pod_events":
        try:
            extra = asyncio.run(client.inspect_failure(alert))
            if extra is None:
                updates["stopped"] = True
                status, detail = "stopped", "Pod identity, image or state changed. Recheck the target."
            else:
                updates["observed_signals"] = extra
                updates["signals"] = sorted(set(state["signals"]) | set(extra))
                # A runbook search made before this read may address a different cause.
                # Only new symptoms allow a second search, always with a different query.
                if updates["signals"] != state["signals"] and "search_runbooks" in state["completed"]:
                    updates["completed"].remove("search_runbooks")
                    updates.update(knowledge=[], retrieval=None)
                detail = ", ".join(extra) or "No additional failure signature for this image."
        except Exception:
            status, detail = "unavailable", "MCP read failed. Check the next scan before acting."
    elif check == "review_changes":
        detail = f"{len(state['changes'])} related changes. Timing alone cannot establish the cause."
    elif check == "search_runbooks":
        symptoms = " ".join([alert["summary"], *state["signals"]])
        passages, mode = rag.image_passages("diagnosis recovery", symptoms, CLUSTER, "dev", kind="runbook")
        updates["knowledge"] = [{k: p[k] for k in ("chunk_id", "document", "section", "excerpt")}
                                for p in passages[:2]]
        updates["retrieval"] = mode
        detail = ", ".join(p["section"] for p in passages[:2]) or "No applicable passages available."
        if not passages:
            status = "unavailable"
    else:
        raise ValueError("Unsupported investigation check")
    step = _step(check, detail, by=state["selected_by"], status=status)
    return {**updates, "journal": [*state["journal"], step]}


def _build():
    graph = StateGraph(Investigation)
    graph.add_node("decide", _decide)
    graph.add_node("execute", _execute)
    graph.set_entry_point("decide")
    graph.add_conditional_edges("decide", lambda s: "execute" if s["next_check"] in CHECKS else END)
    graph.add_edge("execute", "decide")
    return graph.compile()


_graph = _build()


def investigate(group):
    alert, = group["alerts"]
    if (alert["cluster_id"], alert["environment"], alert["namespace"], alert["alertname"]) != (
            CLUSTER, "dev", NAMESPACE, CONDITION):
        raise ValueError("Unexpected investigation scope")
    signals = sorted(set(alert.get("signals", [])) & PULL_SIGNALS.keys())
    journal = [_step("inspect_pod", alert["summary"], by="k8s-monitoring-agent")]
    result = _graph.invoke(Investigation(
        alert=alert, changes=group["related_changes"], signals=signals, completed=[], journal=journal,
        choices=0, planner=None, selected_by="rules", next_check="", knowledge=[], retrieval=None,
        stopped=False, requested=group.get("operator_check")), config={"recursion_limit": 12})
    handoff = result["next_check"] == "handoff"
    # A claimed diagnosis cannot stand in for a fresh, independent observation.
    if group.get("operator_diagnosis") and result.get("observed_signals") != [group["operator_diagnosis"]]:
        handoff = True
        result["next_check"] = "handoff"
    if handoff:
        cause = ("The latest evidence does not confirm the operator’s diagnosis. Human review is needed."
                 if group.get("operator_diagnosis") else
                 "The available evidence does not establish one cause. Human review is needed.")
        action = "Review the latest failed pull event and confirm the intended image with the workload owner."
    else:
        cause, action = CAUSES[result["signals"][0]]
    journal = result["journal"]
    if "no such host" in result["signals"]:
        journal.append(_step("check_image_manifest", "DNS lookup failed before registry access.", status="skipped"))
    journal.append(_step(result["next_check"], cause, by=result["selected_by"],
                         status="review" if handoff else "completed"))
    return dict(investigation_steps=journal, needs_review=handoff, diagnostic_signals=result["signals"],
                title=f"Image pull failure in {NAMESPACE}", likely_cause=cause, impact=alert["summary"],
                steps=[action], confidence="low" if handoff else "high",
                knowledge=result["knowledge"], retrieval=result["retrieval"], planner=result["planner"])
