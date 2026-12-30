"""Local, explicit operator decisions. No route accepts an image, patch or command."""
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, HTTPException, Request
from pydantic import BaseModel, ConfigDict

from app.agents import k8s_admin_agent as admin
from app.storage import remediation as ledger
from app.storage import database as db

router = APIRouter()


class Action(BaseModel):
    model_config = ConfigDict(extra="forbid")
    action: Literal["prepare", "approve", "reject", "revise", "verify"]
    change_id: UUID | None = None


def local(request):
    port = 8001 if db.lab_enabled() and not db.mixed_fleet() else 8000
    return (request.client and request.client.host in ("127.0.0.1", "::1")
            and request.headers.get("host") in (f"127.0.0.1:{port}", f"localhost:{port}")
            and not any(key == "forwarded" or key == "x-real-ip" or key.startswith("x-forwarded-")
                        for key in request.headers))


def require_local(request: Request):
    h = request.headers
    if (not local(request) or h.get("origin") != "http://" + h["host"]
            or h.get("sec-fetch-site", "same-origin") != "same-origin"
            or h.get("x-opspilot-review") != "local" or h.get("content-type") != "application/json"):
        raise HTTPException(403, "Review changes on the local OpsPilot dashboard.")


def require_operator(request: Request):
    require_local(request)
    if not admin.enabled():
        raise HTTPException(403, "Lab remediation is disabled.")


@router.post("/api/investigations/{run_id}/change")
def change(run_id: int, data: Action, request: Request, tasks: BackgroundTasks):
    require_operator(request)
    try:
        if data.action == "prepare" and data.change_id is None:
            admin.propose(run_id)
        elif not data.change_id or data.action == "prepare":
            raise HTTPException(422, "Select an exact proposal before making a decision.")
        elif data.action == "verify":
            admin.recheck(run_id, data.change_id)
            tasks.add_task(admin.verify, run_id, data.change_id)
        elif admin.decide(run_id, data.change_id, data.action):
            tasks.add_task(admin.verify, run_id, data.change_id)
    except ledger.Conflict as error:
        raise HTTPException(409, str(error)) from None
    return ledger.describe(run_id)
