"""Scoped operational questions, saved investigations and explicit read-only triage."""
from langgraph.graph import END, StateGraph

from .responses import respond
from .routing import select_context
from .schemas import ChatRequest, State

_graph = StateGraph(State)
_graph.add_node("select_context", select_context)
_graph.add_node("respond", respond)
_graph.set_entry_point("select_context")
_graph.add_edge("select_context", "respond")
_graph.add_edge("respond", END)
_assistant = _graph.compile()


def run_assistant(request: ChatRequest, snapshot: dict) -> dict:
    result = _assistant.invoke({"request": request, "snapshot": snapshot})
    return {"answer": result["answer"], "engine": result["engine"], "env": result.get("env", request.env),
            "cluster_id": result.get("cluster_id"), "as_of": snapshot["as_of"], "sources": result["sources"],
            "trace": result["trace"], "report": result.get("report"),
            "retrieval": result.get("retrieval"), "model": result.get("model"),
            "suggestions": result.get("suggestions", ["What needs triage?", "Show related incidents", "Which CVEs need review?"])}
