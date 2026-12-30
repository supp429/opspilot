"""Read-only views for agent activity, saved evidence and reviewed knowledge."""
from uuid import UUID

from fastapi import APIRouter, HTTPException, Request

from app import rag
from app.agents import k8s_admin_agent as admin
from app.agents.supervisor.lifecycle import stage
from app.api import review
from app.api.remediation import local
from app.storage import remediation as ledger
from app.core.config import Environment
from app.storage import activity, database as db, operations, reviews

router = APIRouter()
router.include_router(review.router)


@router.get("/api/operations")
def operations_overview():
    return operations.snapshot()


@router.get("/api/activity")
def agent_activity():
    return activity.activity()


@router.get("/api/investigations/{run_id}")
def investigation(run_id: int | UUID, request: Request, env: Environment = "all"):
    run = activity.investigation(run_id, env) if db.enabled() else None
    if not run:
        raise HTTPException(404, "Saved investigation not found in this scope.")
    change = None
    if db.lab_enabled():
        run_id = run["run_id"]
        change = ledger.describe(run_id)
        if change and change["state"] == "verified":
            run.update(status="Recovery verified", checked_as_of=change["updated_at"])
        eligible = (run["versions"][0]["run_id"] == run_id and run["status"] == "Recommendation ready"
                    and any(admin.candidate(e["snapshot"]["attributes"]) for e in run["evidence"]
                            if e["role"] == "subject"))
        if change or (eligible and admin.enabled()):
            run.update(remediation={"change": change, "eligible": eligible,
                                    "local": bool(admin.enabled() and local(request))})
    run["stage"] = stage(current=run["status"] in ("Recommendation ready", "Verified"),
                         needs_review=run["finding"].get("needs_review"), change=change)
    decision = next((r for r in reversed(run["reviews"]) if r["run_id"] == run["run_id"]), None)
    run["stage"] = reviews.disposition(run["stage"], decision)
    if decision and decision["outcome"] != "resumed":
        run.pop("remediation", None)
        if decision["outcome"] == "verified":
            run.update(status="Recovery verified", checked_as_of=decision["recorded_at"])
    if local(request):
        run["review_options"] = review.options(run, change)
    return run


@router.get("/api/knowledge")
def knowledge():
    # Browse only reviewed files. A removed file may still be in an older index.
    indexed = {}
    if db.enabled():
        with db.knowledge_connect() as conn:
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
