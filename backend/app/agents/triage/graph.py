"""Read-only operational triage with versioned findings in PostgreSQL.

load_context -> correlate -> reason -> rank

`reason` uses the configured model and falls back to rules-based playbooks.
Only OpsPilot's internal investigation history is written.
"""
from langgraph.graph import END, StateGraph

from app.storage import records as data
from app.storage.fields import to_records
from .correlation import correlate
from .reasoning import reason
from .schemas import State


def load_context(state: State) -> State:
    env = state.get("env", "all")
    now = data.as_of()
    a = data.for_env(data.alerts(), env)
    statuses = ["firing", "acknowledged"] if state.get("target") or state.get("trigger") == "background" else ["firing"]
    a = a[a["status"].isin(statuses)]
    inc = data.for_env(data.incidents(), env)
    inc = inc[~inc["state"].isin(["Resolved", "Closed"])]
    ch = data.for_env(data.changes(), env)
    ch = ch[ch["planned_start"] <= now]
    return {"alerts": to_records(a), "incidents": to_records(inc), "changes": to_records(ch),
            "as_of": now.isoformat(timespec="seconds")}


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


def run_triage(env: str = "all", *, trigger="dashboard", target=None) -> dict:
    out = _graph.invoke({"env": env, "trigger": trigger, "target": target,
                         "revision": data.triage_revision()})
    findings = out["findings"]
    top = findings[0] if findings else None
    summary = (
        f"{len(findings)} issue group(s) found. Top priority: {top['title']} on {top['cluster_id']}."
        if top else "No actionable issue groups right now."
    )
    return {
        "env": env, "as_of": out["as_of"], "engine": out["engine"],
        "summary": summary, "findings": findings,
        "noise": out.get("noise", {}), "alerts_considered": len(out["alerts"]),
    }
