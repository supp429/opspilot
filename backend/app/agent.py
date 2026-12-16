"""Phase 1: single read-only triage agent built as a LangGraph graph.

load_context -> correlate -> reason -> rank

`reason` uses Claude when ANTHROPIC_API_KEY is set, otherwise the rules-based playbooks.
The agent never changes anything; it only reads CSV data and returns findings.
"""
import json
import os
from datetime import timedelta
from typing import TypedDict

from langgraph.graph import END, StateGraph

from . import data
from .knowledge import GENERIC, PLAYBOOKS

SEV_WEIGHT = {"critical": 10, "warning": 3, "info": 0.5}
ENV_WEIGHT = {"prod": 3.0, "test": 1.5, "dev": 1.0}
GROUP_GAP = timedelta(minutes=30)
CHANGE_LOOKBACK = timedelta(hours=6)
MODEL = os.environ.get("SRE_MODEL", "claude-sonnet-5-5")


class State(TypedDict, total=False):
    env: str
    alerts: list[dict]
    incidents: list[dict]
    changes: list[dict]
    groups: list[dict]
    findings: list[dict]
    noise: dict
    engine: str


def load_context(state: State) -> State:
    env = state.get("env", "all")
    now = data.as_of()
    a = data.for_env(data.alerts(), env)
    a = a[a["status"] == "firing"]
    inc = data.for_env(data.incidents(), env)
    inc = inc[~inc["state"].isin(["Resolved", "Closed"])]
    ch = data.for_env(data.changes(), env)
    ch = ch[ch["planned_start"] <= now]
    return {"alerts": data.records(a), "incidents": data.records(inc), "changes": data.records(ch)}


def correlate(state: State) -> State:
    """Chain alerts on the same cluster that fire within GROUP_GAP of each other."""
    from datetime import datetime

    def t(s):
        return datetime.fromisoformat(s)

    by_cluster: dict[str, list[dict]] = {}
    for a in state["alerts"]:
        by_cluster.setdefault(a["cluster_id"], []).append(a)

    groups, noise = [], {}
    for cid, items in by_cluster.items():
        items.sort(key=lambda x: x["fired_at"])
        chains, cur = [], [items[0]]
        for a in items[1:]:
            if t(a["fired_at"]) - t(cur[-1]["fired_at"]) <= GROUP_GAP:
                cur.append(a)
            else:
                chains.append(cur)
                cur = [a]
        chains.append(cur)
        for ch in chains:
            has_crit = any(a["severity"] == "critical" for a in ch)
            names = {a["alertname"] for a in ch}
            # A group is worth a finding if it has >=3 alerts, or any critical, or a known pattern
            known = any(p["match_any"] & names for p in PLAYBOOKS)
            if len(ch) >= 4 or has_crit or (known and len(ch) >= 2):
                groups.append({"cluster_id": cid, "environment": ch[0]["environment"], "alerts": ch})
            else:
                noise[cid] = noise.get(cid, 0) + len(ch)
    return {"groups": groups, "noise": noise}


def _attach_context(g: dict, state: State) -> dict:
    from datetime import datetime

    first = min(datetime.fromisoformat(a["fired_at"]) for a in g["alerts"])
    g["first_fired"] = first.isoformat(timespec="seconds")
    g["related_incidents"] = [i for i in state["incidents"] if i["cluster_id"] == g["cluster_id"]]
    g["related_changes"] = [
        c for c in state["changes"]
        if c["cluster_id"] == g["cluster_id"]
        and timedelta(0) <= first - datetime.fromisoformat(c["planned_start"]) <= CHANGE_LOOKBACK
    ]
    return g


def _score(g: dict) -> float:
    base = sum(SEV_WEIGHT[a["severity"]] for a in g["alerts"])
    inc_bonus = sum(max(0, 5 - int(i["priority"])) * 2 for i in g["related_incidents"])
    return round((base + inc_bonus) * ENV_WEIGHT[g["environment"]], 1)


def _severity(g: dict) -> str:
    sevs = {a["severity"] for a in g["alerts"]}
    return "critical" if "critical" in sevs else "warning" if "warning" in sevs else "info"


def _rules_reason(g: dict) -> dict:
    names = {a["alertname"] for a in g["alerts"]}
    pb = next((p for p in PLAYBOOKS if p["match_any"] & names), None)
    # Prefer the first matching playbook in catalog order, but let a specific root cause win over operator noise
    specific = [p for p in PLAYBOOKS if p["match_any"] & names and "ClusterOperatorDegraded" not in p["match_any"]]
    pb = specific[0] if specific else pb or GENERIC
    namespaces = sorted({a["namespace"] for a in g["alerts"]})
    impact = f"{len(g['alerts'])} firing alerts across {len(namespaces)} namespaces on {g['cluster_id']}."
    if g["related_incidents"]:
        impact += " Linked incident: " + ", ".join(i["incident_number"] for i in g["related_incidents"]) + "."
    cause = pb["cause"]
    if g["related_changes"]:
        c = g["related_changes"][0]
        cause += f" A recent change may be related: {c['change_id']} ({c['short_description']})."
    return {"title": pb["title"], "likely_cause": cause, "impact": impact, "steps": pb["steps"],
            "confidence": "medium" if pb is not GENERIC else "low"}


def _llm_reason(groups: list[dict]) -> list[dict] | None:
    if not os.environ.get("ANTHROPIC_API_KEY"):
        return None
    try:
        from langchain_anthropic import ChatAnthropic
        from pydantic import BaseModel, Field

        class Finding(BaseModel):
            index: int = Field(description="Index of the alert group this finding is about")
            title: str
            likely_cause: str
            impact: str
            steps: list[str] = Field(description="3 to 5 concrete, read-only diagnostic or remediation steps")
            confidence: str = Field(description="low, medium or high")

        class Findings(BaseModel):
            findings: list[Finding]

        llm = ChatAnthropic(model=MODEL, temperature=0, max_tokens=4000).with_structured_output(Findings)
        slim = [
            {"index": i, "cluster": g["cluster_id"], "env": g["environment"],
             "alerts": [{k: a[k] for k in ("alertname", "severity", "namespace", "summary", "fired_at")} for a in g["alerts"]],
             "incidents": [{k: x[k] for k in ("incident_number", "priority", "short_description")} for x in g["related_incidents"]],
             "changes": [{k: x[k] for k in ("change_id", "short_description", "planned_start")} for x in g["related_changes"]]}
            for i, g in enumerate(groups)
        ]
        prompt = (
            "You are a platform SRE for enterprise OpenShift and Kubernetes. For each alert group below, "
            "name the most likely shared root cause, the business impact, and next steps. "
            "Use only the evidence given; say low confidence when unsure. Do not invent metrics.\n\n"
            + json.dumps(slim, indent=1)
        )
        res = llm.invoke(prompt)
        return [f.model_dump() for f in res.findings]
    except Exception as e:  # fall back quietly; the dashboard shows which engine was used
        print(f"[agent] LLM reasoning failed, using rules: {e}")
        return None


def reason(state: State) -> State:
    groups = [_attach_context(g, state) for g in state["groups"]]
    llm_out = _llm_reason(groups) if groups else None
    engine = "claude" if llm_out else "rules"
    llm_by_idx = {f["index"]: f for f in (llm_out or [])}
    findings = []
    for i, g in enumerate(groups):
        r = llm_by_idx.get(i) or _rules_reason(g)
        findings.append({
            "id": f"F-{g['cluster_id']}-{i + 1}",
            "cluster_id": g["cluster_id"], "environment": g["environment"],
            "severity": _severity(g), "score": _score(g),
            "title": r["title"], "likely_cause": r["likely_cause"], "impact": r["impact"],
            "steps": r["steps"], "confidence": r["confidence"],
            "alert_ids": [a["alert_id"] for a in g["alerts"]],
            "alert_names": sorted({a["alertname"] for a in g["alerts"]}),
            "incident_numbers": [x["incident_number"] for x in g["related_incidents"]],
            "related_changes": [{"change_id": c["change_id"], "short_description": c["short_description"],
                                 "planned_start": c["planned_start"]} for c in g["related_changes"]],
            "first_fired": g["first_fired"],
        })
    return {"findings": findings, "engine": engine}


def rank(state: State) -> State:
    return {"findings": sorted(state["findings"], key=lambda f: f["score"], reverse=True)}


def build_graph():
    g = StateGraph(State)
    g.add_node("load_context", load_context)
    g.add_node("correlate", correlate)
    g.add_node("reason", reason)
    g.add_node("rank", rank)
    g.set_entry_point("load_context")
    g.add_edge("load_context", "correlate")
    g.add_edge("correlate", "reason")
    g.add_edge("reason", "rank")
    g.add_edge("rank", END)
    return g.compile()


_graph = build_graph()


def run_triage(env: str = "all") -> dict:
    out = _graph.invoke({"env": env})
    findings = out["findings"]
    top = findings[0] if findings else None
    summary = (
        f"{len(findings)} issue group(s) found. Top priority: {top['title']} on {top['cluster_id']}."
        if top else "No actionable issue groups right now."
    )
    return {
        "env": env, "as_of": data.as_of().isoformat(timespec="seconds"), "engine": out["engine"],
        "summary": summary, "findings": findings,
        "noise": out.get("noise", {}), "alerts_considered": len(out["alerts"]),
    }
