"""Central investigation ownership for the worker, assistant, dashboard and record actions."""
from langgraph.graph import END, StateGraph

from app.agents.k8s_triage_agent.correlation import attach_context, correlate, score
from app.storage import database as db, history, records as data
from app.storage.fields import to_records
from .coordination import investigate
from .lifecycle import OWNER
from .schemas import State


def load_context(state: State) -> State:
    env = state.get("env", "all")
    now = data.as_of()
    a = data.for_env(data.alerts(), env)
    # Correlate the same subjects on every path. Acknowledging one member
    # must not split the investigation when a dashboard next opens it.
    a = a[a["status"].isin(["firing", "acknowledged"])]
    inc = data.for_env(data.incidents(), env)
    inc = inc[~inc["state"].isin(["Resolved", "Closed"])]
    ch = data.for_env(data.changes(), env)
    ch = ch[ch["planned_start"] <= now]
    return {"alerts": to_records(a), "incidents": to_records(inc), "changes": to_records(ch),
            "as_of": now.isoformat(timespec="seconds")}


def prioritize(state: State) -> State:
    groups = [attach_context(group, state) for group in state["groups"]]
    return {"groups": sorted(groups, key=score, reverse=True)}


def dispatch(state: State) -> State:
    # The store removes unchanged groups before any specialist or model runs.
    groups = state["groups"]
    findings = history.investigate(groups, state, investigate) if db.enabled() else investigate(groups)
    engines = {f["engine"] for f in findings}
    engine = "mixed" if len(engines) > 1 else next(iter(engines), "rules")
    return {"findings": findings, "engine": engine}


def rank(state: State) -> State:
    return {"findings": sorted(state["findings"], key=lambda f: f["score"], reverse=True)}


def build_graph():
    g = StateGraph(State)
    g.add_node("load_context", load_context)
    g.add_node("correlate", correlate)
    g.add_node("prioritize", prioritize)
    g.add_node("dispatch", dispatch)
    g.add_node("rank", rank)
    g.set_entry_point("load_context")
    g.add_edge("load_context", "correlate")
    g.add_edge("correlate", "prioritize")
    g.add_edge("prioritize", "dispatch")
    g.add_edge("dispatch", "rank")
    g.add_edge("rank", END)
    return g.compile(name=OWNER)


_graph = build_graph()


def run_triage(env: str = "all", *, trigger="dashboard", target=None, review=None) -> dict:
    out = _graph.invoke({"env": env, "trigger": trigger, "target": target,
                         "revision": data.triage_revision(), "review": review})
    findings = out["findings"]
    counted = out["alerts"]
    if not target and trigger != "background":
        counted = [a for a in counted if a["status"] == "firing"]
        firing = {a["alert_id"] for a in counted}
        findings = [dict(f, firing_alert_ids=[a for a in f["alert_ids"] if a in firing]) for f in findings]
    top = findings[0] if findings else None
    summary = (
        f"{len(findings)} issue group(s) found. Top priority: {top['title']} on {top['cluster_id']}."
        if top else "No actionable issue groups right now."
    )
    return {
        "env": env, "as_of": out["as_of"], "engine": out["engine"],
        "summary": summary, "findings": findings, "owner": OWNER,
        "noise": out.get("noise", {}), "alerts_considered": len(counted),
    }
