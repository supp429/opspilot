"""Read-only views for agent activity, saved evidence and reviewed knowledge."""
from fastapi import APIRouter, HTTPException

from app import rag
from app.core.config import Environment
from app.storage import activity, database as db

router = APIRouter()


@router.get("/api/activity")
def agent_activity():
    return activity.activity()


@router.get("/api/investigations/{run_id}")
def investigation(run_id: int, env: Environment = "all"):
    run = activity.investigation(run_id, env) if db.enabled() else None
    if not run:
        raise HTTPException(404, "Saved investigation not found in this scope.")
    return run


@router.get("/api/knowledge")
def knowledge():
    # Browse only reviewed files. A removed file may still be in an older index.
    indexed = {}
    if db.enabled():
        with db.connect() as conn:
            if conn.execute("SELECT to_regclass('knowledge_chunks') AS name").fetchone()["name"]:
                indexed = {row["chunk_id"]: row for row in conn.execute("""
                    SELECT chunk_id, alert_name, component, section_type, embedding IS NOT NULL AS embedded
                    FROM knowledge_chunks
                """)}
    passages = []
    for doc in rag.documents(rag.CORPUS):
        row = indexed.pop(doc.id, None)
        current = bool(row and all(row[k] == doc.metadata[k] for k in ("alert_name", "component", "section_type")))
        passages.append(dict(doc.metadata, chunk_id=doc.id, indexed=current,
                             embedded=current and row["embedded"]))
    return {"passages": passages, "obsolete": len(indexed), "storage": "postgres" if db.enabled() else "csv"}
