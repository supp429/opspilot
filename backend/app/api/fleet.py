"""Loopback-only live portion of a mixed fleet. Never switch the process environment."""
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, ConfigDict

from app.agents import k8s_admin_agent as admin
from app.agents.k8s_admin_agent import exercise
from app.api import assistant, records, remediation, triage, workspace
from app.core.exceptions import SnapshotChanged
from app.storage import activity, database as db, history, remediation as ledger
from app.storage.records import triage_revision
from app.tools.alerts import alerts
from app.tools.cluster_health import overview


async def live_scope(request: Request):
    if not db.mixed_fleet() or not remediation.local(request):
        raise HTTPException(403, "Live fleet access requires the local OpsPilot dashboard.")
    if request.method == "POST" and request.headers.get("origin") != "http://" + request.headers["host"]:
        raise HTTPException(403, "Use the local dashboard for live requests.")
    token = db.live_request.set(True)
    try:
        yield
    finally:
        db.live_request.reset(token)


router = APIRouter(prefix="/live", dependencies=[Depends(live_scope)])
for routes in (records.router, workspace.router, remediation.router, assistant.router):
    router.include_router(routes)


@router.get("/api/fleet")
def snapshot():
    return _snapshot(False)


@router.post("/api/fleet/triage")
def investigate():
    return _snapshot(True)


def _snapshot(force):
    revision = triage_revision()
    ov = overview("dev")
    report = triage.get_triage("dev", force=force)
    live = dict(overview=ov, alerts=alerts("dev"), triage=report,
                records=history.list_records("dev", kind="alert"), activity=activity.activity())
    if admin.enabled():
        with db.connect() as conn:
            live["exercise"] = exercise.latest(conn)
    if revision != triage_revision():
        raise SnapshotChanged()
    return live


class ExerciseReview(BaseModel):
    model_config = ConfigDict(extra="forbid")
    action: Literal["prepare", "confirm", "cancel"]
    exercise_id: UUID | None = None


@router.post("/api/exercise")
def exercise_review(data: ExerciseReview, request: Request):
    remediation.require_operator(request)
    try:
        return exercise.review(data.action, data.exercise_id)
    except ledger.Conflict as error:
        raise HTTPException(409, str(error)) from None
