"""Assemble the scoped snapshot and attach usage and evidence to this reply."""
from time import monotonic

from fastapi import APIRouter, HTTPException

from app.agents.assistant import ChatRequest, run_assistant
from app.core.exceptions import SnapshotChanged
from app.observability import tracing, usage
from app.storage import records as data
from app.tools.alerts import alerts
from app.tools.changes import changes
from app.tools.cluster_health import overview
from app.tools.incidents import incidents
from . import triage

router = APIRouter()


@router.post("/api/assistant")
def assistant(request: ChatRequest):
    start = monotonic()
    with usage.capture_calls() as calls:
        result = _answer(request)
    trace = result["trace"]
    trace.update(question=request.message, calls=calls, duration_ms=round((monotonic() - start) * 1000),
                 citations=[s["id"] for s in result["sources"]])
    trace["id"] = tracing.save(result)
    return result


def _answer(request):
    revision = data.triage_revision()
    snapshot = overview(request.env)
    if request.cluster_id and request.cluster_id not in {c["cluster_id"] for c in snapshot["clusters"]}:
        raise HTTPException(status_code=422, detail="Choose a cluster in the selected environment.")
    snapshot.update(
        alerts=alerts(request.env),
        incidents=incidents(request.env, include_closed=True),
        changes=changes(request.env),
        get_triage=lambda: triage.get_triage(request.env),
    )
    result = run_assistant(request, snapshot)
    if revision != data.triage_revision():
        raise SnapshotChanged()
    return result
