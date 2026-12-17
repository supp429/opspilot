from dataclasses import dataclass
from pathlib import Path
from threading import Lock
from time import monotonic
from typing import Literal

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from . import data
from .agent import run_triage
from .assistant import ChatRequest, run_assistant

app = FastAPI(title="OpsPilot", version="0.1.0")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])

Environment = Literal["all", "prod", "test", "dev"]
TRIAGE_CACHE_SECONDS = 60


@dataclass
class CachedTriage:
    revision: str
    created_at: float
    result: dict


_triage_cache: dict[str, CachedTriage] = {}
_triage_locks = {env: Lock() for env in ("all", *data.ENVS)}


def _cluster_status(row, alerts_df) -> str:
    firing = alerts_df[(alerts_df["cluster_id"] == row["cluster_id"]) & (alerts_df["status"] == "firing")]
    if (firing["severity"] == "critical").any():
        return "critical"
    if (firing["severity"] == "warning").any() or row["nodes_not_ready"] > 0 or row["degraded_operators"] > 0:
        return "degraded"
    return "healthy"


@app.get("/api/health")
def health():
    return {"ok": True}


@app.get("/api/overview")
def overview(env: Environment = "all"):
    now = data.as_of()
    cl = data.for_env(data.clusters(), env).copy()
    al = data.for_env(data.alerts(), env)
    inc = data.for_env(data.incidents(), env)
    firing = al[al["status"] == "firing"]
    cl["status"] = cl.apply(lambda r: _cluster_status(r, al), axis=1)
    cl["critical_alerts"] = cl["cluster_id"].map(firing[firing["severity"] == "critical"].groupby("cluster_id").size()).fillna(0).astype(int)
    cl["warning_alerts"] = cl["cluster_id"].map(firing[firing["severity"] == "warning"].groupby("cluster_id").size()).fillna(0).astype(int)
    cl["firing_alerts"] = cl["cluster_id"].map(firing.groupby("cluster_id").size()).fillna(0).astype(int)

    # Alerts per hour for the last 12 hours, by severity
    bins = []
    for h in range(11, -1, -1):
        end = now - __import__("datetime").timedelta(hours=h)
        start = end - __import__("datetime").timedelta(hours=1)
        w = firing[(firing["fired_at"] > start) & (firing["fired_at"] <= end)]
        bins.append({"hour": end.strftime("%H:00"), **{s: int((w["severity"] == s).sum()) for s in ("critical", "warning", "info")}})

    open_inc = inc[~inc["state"].isin(["Resolved", "Closed"])]
    return {
        "as_of": now.isoformat(timespec="seconds"),
        "env": env,
        "kpis": {
            "clusters": len(cl),
            "healthy": int((cl["status"] == "healthy").sum()),
            "degraded": int((cl["status"] == "degraded").sum()),
            "critical": int((cl["status"] == "critical").sum()),
            "firing_alerts": len(firing),
            "critical_alerts": int((firing["severity"] == "critical").sum()),
            "open_incidents": len(open_inc),
            "p1_p2_incidents": int((open_inc["priority"] <= 2).sum()),
            "nodes_not_ready": int(cl["nodes_not_ready"].sum()),
        },
        "clusters": data.records(cl),
        "vulnerabilities": vulnerabilities(env),
        "alert_timeline": bins,
        "alerts_by_component": firing.groupby("component").size().sort_values(ascending=False).to_dict(),
    }


@app.get("/api/alerts")
def alerts(env: Environment = "all", cluster: str | None = None, severity: str | None = None):
    df = data.for_env(data.alerts(), env)
    df = df[df["status"].isin(["firing", "acknowledged"])]
    if cluster:
        df = df[df["cluster_id"] == cluster]
    if severity:
        df = df[df["severity"] == severity]
    return data.records(df.sort_values("fired_at", ascending=False))


@app.get("/api/incidents")
def incidents(env: Environment = "all", include_closed: bool = False):
    df = data.for_env(data.incidents(), env)
    if not include_closed:
        df = df[~df["state"].isin(["Resolved", "Closed"])]
    return data.records(df.sort_values(["priority", "opened_at"]))


@app.get("/api/changes")
def changes(env: Environment = "all"):
    return data.records(data.for_env(data.changes(), env).head(30))


@app.get("/api/nodes")
def nodes(cluster: str):
    df = data.nodes()
    return data.records(df[df["cluster_id"] == cluster])


@app.get("/api/vulnerabilities")
def vulnerabilities(env: Environment = "all"):
    rows = data.records(data.for_env(data.vulnerabilities(), env))
    order = {"critical": 0, "high": 1, "medium": 2, "low": 3}
    return sorted(rows, key=lambda row: (order.get(row["severity"], 4), row["advisory_id"]))


def _get_triage(env: Environment, *, force: bool = False) -> dict:
    # Serialize runs for the same environment so a late run cannot overwrite a newer one.
    with _triage_locks[env]:
        revision = data.triage_revision()
        cached = _triage_cache.get(env)
        if not force and cached and cached.revision == revision and monotonic() - cached.created_at < TRIAGE_CACHE_SECONDS:
            return cached.result

        result = run_triage(env)
        if data.triage_revision() != revision:
            _triage_cache.pop(env, None)
            raise HTTPException(status_code=409, detail="Data changed during triage. Reload CSVs and try again.")
        _triage_cache[env] = CachedTriage(revision, monotonic(), result)
        return result


@app.get("/api/triage")
def triage(env: Environment = "all"):
    return _get_triage(env)


@app.post("/api/triage/run")
def triage_run(env: Environment = "all"):
    return _get_triage(env, force=True)


@app.post("/api/assistant")
def assistant(request: ChatRequest):
    snapshot = overview(request.env)
    if request.cluster_id and request.cluster_id not in {c["cluster_id"] for c in snapshot["clusters"]}:
        raise HTTPException(status_code=422, detail="Choose a cluster in the selected environment.")
    snapshot.update(
        alerts=alerts(request.env),
        incidents=incidents(request.env, include_closed=True),
        changes=changes(request.env),
        triage=_get_triage(request.env),
    )
    return run_assistant(request, snapshot)


# Serve the built frontend when present
DIST = Path(__file__).resolve().parents[2] / "frontend" / "dist"


def spa(path: str):
    if path == "api" or path.startswith("api/"):
        raise HTTPException(status_code=404, detail="Not found")
    root = DIST.resolve()
    try:
        candidate = (root / path).resolve()
        if not candidate.is_relative_to(root):
            raise HTTPException(status_code=404, detail="Not found")
        if not candidate.is_file():
            candidate = (root / "index.html").resolve()
        if not candidate.is_relative_to(root) or not candidate.is_file():
            raise HTTPException(status_code=404, detail="Not found")
    except (OSError, RuntimeError, ValueError):
        raise HTTPException(status_code=404, detail="Not found") from None
    return FileResponse(candidate)


if DIST.exists():
    app.mount("/assets", StaticFiles(directory=DIST / "assets"), name="assets")
    app.add_api_route("/{path:path}", spa, methods=["GET"], include_in_schema=False)
