from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from . import data
from .agent import run_triage

app = FastAPI(title="OpsPilot", version="0.1.0")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])

_triage_cache: dict[str, dict] = {}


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
def overview(env: str = "all"):
    now = data.as_of()
    cl = data.for_env(data.clusters(), env).copy()
    al = data.for_env(data.alerts(), env)
    inc = data.for_env(data.incidents(), env)
    firing = al[al["status"] == "firing"]
    cl["status"] = cl.apply(lambda r: _cluster_status(r, al), axis=1)
    cl["critical_alerts"] = cl["cluster_id"].map(firing[firing["severity"] == "critical"].groupby("cluster_id").size()).fillna(0).astype(int)
    cl["warning_alerts"] = cl["cluster_id"].map(firing[firing["severity"] == "warning"].groupby("cluster_id").size()).fillna(0).astype(int)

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
        "alert_timeline": bins,
        "alerts_by_component": firing.groupby("component").size().sort_values(ascending=False).to_dict(),
    }


@app.get("/api/alerts")
def alerts(env: str = "all", cluster: str | None = None, severity: str | None = None):
    df = data.for_env(data.alerts(), env)
    df = df[df["status"] != "resolved"]
    if cluster:
        df = df[df["cluster_id"] == cluster]
    if severity:
        df = df[df["severity"] == severity]
    return data.records(df.sort_values("fired_at", ascending=False))


@app.get("/api/incidents")
def incidents(env: str = "all", include_closed: bool = False):
    df = data.for_env(data.incidents(), env)
    if not include_closed:
        df = df[~df["state"].isin(["Resolved", "Closed"])]
    return data.records(df.sort_values(["priority", "opened_at"]))


@app.get("/api/changes")
def changes(env: str = "all"):
    return data.records(data.for_env(data.changes(), env).head(30))


@app.get("/api/nodes")
def nodes(cluster: str):
    df = data.nodes()
    return data.records(df[df["cluster_id"] == cluster])


@app.get("/api/triage")
def triage(env: str = "all"):
    if env not in _triage_cache:
        _triage_cache[env] = run_triage(env)
    return _triage_cache[env]


@app.post("/api/triage/run")
def triage_run(env: str = "all"):
    _triage_cache[env] = run_triage(env)
    return _triage_cache[env]


# Serve the built frontend when present
DIST = Path(__file__).resolve().parents[2] / "frontend" / "dist"
if DIST.exists():
    app.mount("/assets", StaticFiles(directory=DIST / "assets"), name="assets")

    @app.get("/{path:path}")
    def spa(path: str):
        f = DIST / path
        return FileResponse(f if f.is_file() else DIST / "index.html")
