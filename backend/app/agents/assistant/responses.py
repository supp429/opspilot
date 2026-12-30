"""Produce an answer and the exact report and trace for that turn."""
from collections import Counter

from app.llm import providers
from app.rag.citations import validate_source_ids
from . import guidance
from .prompts import record_prompt
from .routing import detect_topic
from .schemas import Answer, State


def _data_answer(state):
    rows, topic = state["records"], state["topic"]
    scope = state["cluster_id"] or ("all environments" if state["env"] == "all" else state["env"])
    if not rows:
        return f"No matching {topic} records in the current snapshot for {scope}. This does not establish that there are no issues outside this snapshot."
    lines = []
    for r in rows[:12]:
        cid = r["cluster_id"]
        if topic == "cluster":
            nodes = ("node health outside monitoring scope" if r["node_count"] is None else
                     f"{r['nodes_not_ready']}/{r['node_count']} nodes not ready")
            lines.append(f"• {cid}: {r['status']}, {r['firing_alerts']} firing alerts ({r['critical_alerts']} critical), {nodes}.")
        elif topic == "incident":
            lines.append(f"• P{r['priority']} · {r['incident_number']} · {cid} · {r['state']}: {r['short_description']}")
        elif topic == "alert":
            lines.append(f"• {r['alert_id']} · {cid} · {r['severity']} · {r['status']}: {r['alertname']}. {r['summary']}")
        elif topic == "change":
            lines.append(f"• {r['change_id']} · {cid}: {r['short_description']} (planned {r['planned_start']}). A nearby change is context, not proof of cause.")
        elif topic == "triage":
            lines.append(f"• {cid}: {r['title']} ({r['severity']}, {r['confidence']} confidence).\nLikely cause: {r['likely_cause']}\nNext steps: " + " ".join(r["steps"]) + "\nRelated incidents: " + (", ".join(r["incident_numbers"]) or "none in this snapshot"))
        else:
            lines.append(f"• {r['advisory_id']} · {r['severity']} · {cid} · {r['triage_status']}: {r['title']}\n{r['potential_impact']} Next: {r['next_step']}")
    intro = f"{len(rows)} {topic} record(s) for {scope}."
    if topic == "cluster" and state["snapshot"].get("lab"):
        intro = "Monitoring covers image pull failures in the opspilot-lab namespace only."
    elif topic == "cluster":
        unhealthy = sum(r["status"] != "healthy" for r in rows)
        intro = f"{scope}: {len(rows)} clusters, {len(rows) - unhealthy} healthy and {unhealthy} unhealthy (critical or degraded)."
    if topic == "triage":
        intro += f" Triage analysis: {state['snapshot']['triage']['engine']}. Recommendations have not been executed."
    if topic == "cve":
        intro += " Real advisories from a saved Kubernetes official CVE feed snapshot; cluster matches and triage statuses are simulated, not confirmed exposure."
    if len(rows) > 12:
        intro += " Showing the first 12; narrow to a cluster for more detail."
    if not detect_topic(state["request"].message) and not state["request"].history:
        intro = "I can look up health, alerts, incidents, changes, triage and CVEs in this snapshot. Here is the current health summary.\n\n" + intro
    return intro + "\n\n" + "\n\n".join(lines)


def _record_report(topic, rows):
    """Keep scope totals and display rows independent of the model's 12-record detail limit."""
    fields = {
        "cluster": ("cluster_id", "status", "firing_alerts", "nodes_not_ready", "node_count"),
        "alert": ("alert_id", "alertname", "cluster_id", "namespace", "severity", "status", "summary"),
        "incident": ("incident_number", "cluster_id", "priority", "state", "short_description"),
    }
    if not rows or topic not in fields:
        return None
    group = "priority" if topic == "incident" else "status"
    totals = dict(Counter(str(r[group]) for r in rows))
    if topic == "cluster":
        totals.update(firing_alerts=sum(r["firing_alerts"] for r in rows),
                      nodes_not_ready=(None if any(r["nodes_not_ready"] is None for r in rows)
                                       else sum(r["nodes_not_ready"] for r in rows)))
    return {"kind": topic, "totals": totals, "rows": [{k: row[k] for k in fields[topic]} for row in rows]}


def _llm_answer(state, provider):
    result = provider.generate(Answer, record_prompt(state))
    validate_source_ids(result.source_ids, state["sources"])
    return result


def respond(state: State) -> dict:
    if state.get("stop"):
        return {"engine": "rules", "trace": state.get("trace", {"route": "scope", "records": []})}
    if state["topic"] == "guidance":
        return guidance.answer(state)
    trace = {"route": state["topic"], "matched": len(state["records"]),
             "records": [dict(source, details=row) for source, row in
                         zip(state["sources"], state["records"][:12], strict=True)]}
    report = _record_report(state["topic"], state["records"])
    if report:
        trace["totals"] = report["totals"]
    provider = providers.current()
    if state["sources"] and provider:
        try:
            result = _llm_answer({**state, "report": report}, provider)
            return {"answer": result.answer, "engine": provider.engine, "model": provider.model, "trace": trace,
                    "report": report,
                    "sources": [s for s in state["sources"] if s["id"] in result.source_ids]}
        except Exception:
            # Provider failures never prevent access to the deterministic snapshot answer.
            trace["fallback"] = True
    return {"answer": _data_answer(state), "engine": "rules", "trace": trace, "report": report}
