"""Cluster status, infrastructure and simulated CVE assessments."""
from datetime import timedelta

from app.core.config import Environment
from app.core.exceptions import SnapshotChanged
from app.storage import database as db, records as data
from app.storage.fields import to_records


def _cluster_status(row, alerts_df) -> str:
    firing = alerts_df[(alerts_df["cluster_id"] == row["cluster_id"]) & (alerts_df["status"] == "firing")]
    if (firing["severity"] == "critical").any():
        return "critical"
    if (firing["severity"] == "warning").any() or row["nodes_not_ready"] > 0 or row["degraded_operators"] > 0:
        return "degraded"
    return "healthy"


def overview(env: Environment = "all"):
    revision = data.triage_revision() if db.enabled() else None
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
        end = now - timedelta(hours=h)
        start = end - timedelta(hours=1)
        w = firing[(firing["fired_at"] > start) & (firing["fired_at"] <= end)]
        bins.append({"hour": end.strftime("%H:00"), **{s: int((w["severity"] == s).sum()) for s in ("critical", "warning", "info")}})

    open_inc = inc[~inc["state"].isin(["Resolved", "Closed"])]
    cves = vulnerabilities(env)
    if revision is not None and revision != data.triage_revision():
        raise SnapshotChanged()
    return {
        "storage": "postgres" if db.enabled() else "csv",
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
        "clusters": to_records(cl),
        "vulnerabilities": cves,
        "alert_timeline": bins,
        "alerts_by_component": firing.groupby("component").size().sort_values(ascending=False).to_dict(),
    }


def nodes(cluster: str):
    df = data.nodes()
    return to_records(df[df["cluster_id"] == cluster])


def vulnerabilities(env: Environment = "all"):
    rows = to_records(data.for_env(data.vulnerabilities(), env))
    order = {"critical": 0, "high": 1, "medium": 2, "low": 3}
    return sorted(rows, key=lambda row: (order.get(row["severity"], 4), row["advisory_id"]))
