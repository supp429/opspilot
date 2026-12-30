"""Human review is a local investigation decision. It never authorizes a change."""
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field

from app.agents import k8s_admin_agent as admin
from app.agents.k8s_triage_agent.investigation import CAUSES
from app.agents.supervisor import run_triage
from app.api.remediation import require_local
from app.storage import activity, database as db, remediation as ledger, reviews

router = APIRouter()


class Decision(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    action: Literal["context", "recheck", "confirm", "dismiss", "manual", "escalate"]
    choice: str = Field(min_length=1, max_length=64)
    previous: int = Field(ge=0)


def options(run, change):
    """Both the menu and POST validation use the same server-owned choices."""
    if (run["versions"][0]["run_id"] != run["run_id"]
            or change and change["state"] in ("pending", "executing", "verifying", "unverified", "verified")):
        return {}
    past = [r for r in run["reviews"] if r["run_id"] == run["run_id"]]
    if past and past[-1]["outcome"] in ("verified", "dismissed"):
        return {}
    finding = run["finding"]
    subjects = [e for e in run["evidence"] if e["role"] == "subject"]
    if not subjects:
        return {}
    live = run["live"]
    alert = subjects[0]["snapshot"]["attributes"]
    active = (all(e["present"] and e["current_version"] == e["version"] for e in run["evidence"])
              and all(e["current_status"] in ("firing", "acknowledged") for e in subjects))
    choices = {}
    if active:
        if live:
            checks = {"search_runbooks": "Look up applicable recovery guidance"}
            if alert.get("image"):
                checks = {"get_pod_events": "Recheck the pod and its pull events", **checks}
            if finding.get("related_changes"):
                checks["review_changes"] = "Review related changes"
            context = {"registry": "Registry access recently changed"}
            if alert.get("image"):
                context["image"] = "The workload image recently changed"
            diagnoses = {key: value[0] for key, value in CAUSES.items()} if alert.get("image") else {}
        else:
            checks = {"symptoms": "Compare alert signals and affected namespaces"}
            context = {"spread": "Other workloads show similar symptoms"}
            if finding.get("related_changes") or finding.get("incident_numbers"):
                checks["timeline"] = "Compare incident and change timing"
                context["rollout"] = "A rollout may be related"
            if finding.get("knowledge"):
                checks["guidance"] = "Review runbook coverage"
            diagnoses = {} if finding.get("needs_review") else {"finding": "I agree with the current assessment"}
        choices.update(context=context, recheck=checks)
        if diagnoses:
            choices["confirm"] = diagnoses
        choices["dismiss"] = {"exercise": "Expected behavior during a planned test",
                              "duplicate": "Duplicate report of an existing issue",
                              "artifact": "Monitoring reported an incorrect condition"}
    if (live and admin.enabled() and len(subjects) == 1 and alert.get("container") == "checkout"
            and alert.get("pod", "").startswith("checkout-")):
        choices["manual"] = {"restored": "I restored the pinned checkout image outside OpsPilot"}
    choices["escalate"] = {"platform": "Platform SRE", "app": "Application owner", "registry": "Registry team"}
    return choices


@router.post("/api/investigations/{run_uid}/review")
def review(run_uid: UUID, data: Decision, request: Request):
    require_local(request)
    run = activity.investigation(run_uid, "all") if db.enabled() else None
    if not run:
        raise HTTPException(404, "Saved investigation not found.")
    change = ledger.describe(run["run_id"]) if run["live"] else None
    allowed = options(run, change)
    detail = allowed.get(data.action, {}).get(data.choice)
    if not detail:
        raise HTTPException(409, "This option is unavailable. Reopen the latest investigation.")
    decision = dict(data.model_dump(), detail=detail, run_uid=str(run_uid), cluster=run["finding"]["cluster_id"])
    subject = next(e["snapshot"] for e in run["evidence"] if e["role"] == "subject")
    try:
        if data.action in ("context", "confirm", "recheck"):
            if data.action == "context":
                check = {"registry": "search_runbooks", "image": "get_pod_events",
                         "spread": "symptoms", "rollout": "timeline"}[data.choice]
            elif data.action == "confirm":
                check = "get_pod_events" if run["live"] else "symptoms"
            else:
                check = data.choice
            result = run_triage(run["finding"]["environment"], trigger="on_demand",
                                target=subject["record_id"], review=dict(decision, check=check))
            return {"run_uid": result["findings"][0]["run_uid"]}
        with db.connect() as conn:
            if run["live"]:
                conn.execute("SELECT pg_advisory_xact_lock(721003)")
                conn.execute("SELECT pg_advisory_xact_lock(721004)")
            else:
                conn.execute("SELECT pg_advisory_xact_lock(721005, hashtext(%s))", (decision["cluster"],))
            db.state(conn, lock=True)
            run_id = reviews.check(conn, decision, run["investigation_id"], active=data.action == "dismiss")
            if data.action == "manual":
                outcome = admin.verify_manual(conn, run_id, subject)
            else:
                outcome = "dismissed" if data.action == "dismiss" else "escalated"
            reviews.save(conn, run_id, decision, outcome)
        return {"run_uid": str(run_uid)}
    except ledger.Conflict as error:
        raise HTTPException(409, str(error)) from None
