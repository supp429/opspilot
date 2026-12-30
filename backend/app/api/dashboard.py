"""Expose the same read-only queries used by the assistant."""
from fastapi import APIRouter, Request

from app.api.remediation import local
from app.core.config import Environment
from app.storage import database as db
from app.tools.alerts import alerts
from app.tools.changes import changes
from app.tools.cluster_health import nodes, overview, vulnerabilities
from app.tools.incidents import incidents

router = APIRouter()


@router.get("/api/health")
def health():
    if db.enabled():
        with db.connect() as conn:
            db.state(conn)
    return {"ok": True, "storage": "postgres" if db.enabled() else "csv"}


@router.get("/api/overview")
def dashboard_overview(request: Request, env: Environment = "all"):
    result = overview(env)
    if db.mixed_fleet() and local(request) and env in ("all", "dev"):
        result["live_enabled"] = True
    return result


router.add_api_route("/api/alerts", alerts, methods=["GET"])
router.add_api_route("/api/incidents", incidents, methods=["GET"])
router.add_api_route("/api/changes", changes, methods=["GET"])
router.add_api_route("/api/nodes", nodes, methods=["GET"])
router.add_api_route("/api/vulnerabilities", vulnerabilities, methods=["GET"])
