"""Record lookup, investigation history and targeted triage."""
from uuid import UUID

from fastapi import APIRouter, HTTPException

from app.agents.supervisor import run_triage
from app.core.config import Environment
from app.storage import database as db, history, identifiers

router = APIRouter()


def _require_store():
    if not db.enabled():
        raise HTTPException(status_code=503, detail="Record history requires PostgreSQL.")


@router.get("/api/records")
def records(env: Environment = "all", kind: str | None = None, source_id: str | None = None,
            cluster: str | None = None, include_removed: bool = False):
    _require_store()
    return history.list_records(env, kind=kind, source_id=source_id, cluster=cluster, include_removed=include_removed)


@router.get("/api/records/{record_id}/history")
def record_history(record_id: int | UUID, env: Environment = "all"):
    _require_store()
    result = history.record_history(record_id, env)
    if result is None:
        raise HTTPException(status_code=404, detail="Record not found in this scope.")
    return result


@router.post("/api/records/{record_id}/triage")
def triage_record(record_id: int | UUID, env: Environment = "all"):
    _require_store()
    if isinstance(record_id, UUID):
        with db.connect() as conn:
            record_id = identifiers.record_key(conn, record_id)
        if record_id is None:
            raise HTTPException(status_code=404, detail="Record not found in this scope.")
    result = run_triage(env, trigger="on_demand", target=record_id)
    if not result["findings"]:
        raise HTTPException(status_code=404, detail="Choose an active alert in this scope.")
    return result
