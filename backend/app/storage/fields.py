"""Common field definitions and conversions for CSV and PostgreSQL records."""
import pandas as pd

FILES = {
    "cluster": ("clusters.csv", []),
    "node": ("nodes.csv", []),
    "alert": ("alerts.csv", ["fired_at"]),
    "incident": ("incidents.csv", ["opened_at", "updated_at"]),
    "change": ("changes.csv", ["planned_start", "planned_end"]),
    "cve_assessment": ("vulnerabilities.csv", ["updated_at"]),
}
IDS = {"cluster": "cluster_id", "node": "node_name", "alert": "alert_id",
       "incident": "incident_number", "change": "change_id", "cve": "advisory_id",
       "cve_assessment": "advisory_id"}
TITLES = {"alert": "alertname", "incident": "short_description", "change": "short_description",
          "cve": "title"}
STATUSES = {"alert": "status", "incident": "state", "change": "state", "node": "status",
            "cve_assessment": "triage_status"}
ADVISORY_FIELDS = ("title", "severity", "source_url", "published_at", "component", "next_step",
                   "source", "feed_url", "feed_updated_at")
# SQL may return no rows. Preserve the same columns as a header-only import.
COLUMNS = {
    "node": "cluster_id node_name role status cpu_util_pct mem_util_pct disk_util_pct gpu_util_pct kubelet_version age_days",
    "cluster": "cluster_id environment platform version region node_count gpu_node_count nodes_not_ready degraded_operators api_latency_p99_ms etcd_commit_p99_ms cpu_util_pct mem_util_pct pods_running pods_failing",
    "alert": "alert_id cluster_id environment alertname severity component namespace summary fired_at status",
    "incident": "incident_number cluster_id environment priority state short_description assignment_group opened_at updated_at caller",
    "change": "change_id cluster_id environment type short_description state risk planned_start planned_end assigned_to",
    "cve_assessment": "advisory_id cluster_id environment potential_impact triage_status assessment_basis updated_at " + " ".join(ADVISORY_FIELDS),
}


def parse_dates(frame, kind):
    for column in FILES[kind][1]:
        frame[column] = pd.to_datetime(frame[column], errors="raise")
        if frame[column].isna().any():
            raise ValueError(f"Missing {column} in {kind}")
    return frame


def to_records(df: pd.DataFrame) -> list[dict]:
    out = df.copy()
    for c in out.columns:
        if str(out[c].dtype).startswith("datetime"):
            out[c] = out[c].dt.strftime("%Y-%m-%dT%H:%M:%S")
    return out.to_dict(orient="records")
