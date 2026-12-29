"""Monitor observations and immutable investigation evidence for the operator UI."""
from datetime import timedelta

from app.core.config import SQL_DIR
from . import database as db


def start_scan(once):
    with db.connect() as conn:
        conn.execute((SQL_DIR / "monitor.sql").read_text())
        return conn.execute("""
            INSERT INTO monitor_status (started_at, once) VALUES (clock_timestamp(), %s)
            ON CONFLICT (singleton) DO UPDATE SET started_at = excluded.started_at,
                once = excluded.once, finished_at = NULL, failed = false
            RETURNING started_at
        """, (once,)).fetchone()["started_at"]


def finish_scan(started, result=None):
    # A slow earlier scanner must never overwrite the most recent scan.
    with db.connect() as conn:
        conn.execute("""
            UPDATE monitor_status SET finished_at = now(), failed = %s,
                last_success_at = CASE WHEN %s THEN last_success_at ELSE now() END,
                alerts_checked = coalesce(%s, alerts_checked),
                findings_saved = coalesce(%s, findings_saved)
            WHERE started_at = %s
        """, (result is None, result is None, result and result["alerts_considered"],
              len(result["findings"]) if result else None, started))


def monitor_state(row):
    if row["failed"]:
        return "Scan failed"
    if row["once"] and row["finished_at"]:
        return "One-time scan complete"
    if row["observed_at"] - (row["finished_at"] or row["started_at"]) > timedelta(seconds=150):
        return "No recent signal"
    return "Scan complete" if row["finished_at"] else "Investigating"


def activity():
    if not db.enabled():
        return {"monitor": {"status": "Unavailable in CSV mode"}, "runs": []}
    with db.connect() as conn:
        monitor = {"status": "No scans reported"}
        if conn.execute("SELECT to_regclass('monitor_status') AS name").fetchone()["name"]:
            row = conn.execute("SELECT *, now() AS observed_at FROM monitor_status").fetchone()
            if row:
                monitor = dict(row, status=monitor_state(row))
        runs = conn.execute("""
            SELECT run_id, investigation_id, triggered_by, recorded_at, as_of,
                   finding->>'title' AS title, finding->>'cluster_id' AS cluster_id,
                   finding->>'severity' AS severity, finding->>'environment' AS environment,
                   jsonb_array_length(finding->'alert_ids') AS alerts
            FROM triage_runs ORDER BY run_id DESC LIMIT 20
        """).fetchall()
        return {"monitor": monitor, "runs": runs}


def investigation(run_id, env):
    """Keep the cited evidence separate from today's status of those records."""
    with db.connect() as conn:
        conn.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY")
        run = conn.execute("""
            SELECT * FROM triage_runs WHERE run_id = %s
            AND (%s = 'all' OR finding->>'environment' = %s)
        """, (run_id, env, env)).fetchone()
        if not run:
            return None
        evidence = conn.execute("""
            SELECT e.role, e.version, h.snapshot, r.present, r.version AS current_version,
                   r.status AS current_status, r.updated_at
            FROM triage_evidence e JOIN record_history h USING(record_id, version)
            JOIN records r USING(record_id) WHERE e.run_id = %s ORDER BY e.role DESC, e.record_id
        """, (run_id,)).fetchall()
        subjects = [e for e in evidence if e["role"] == "subject"]
        sample_time = db.state(conn)["sample_time"]
        if (subjects and sample_time and sample_time > run["as_of"] and
                all(e["present"] and e["current_status"] == "resolved" and
                    e["current_version"] > e["version"] and e["updated_at"] > run["recorded_at"]
                    for e in subjects)):
            status = "Verified"
        elif any(not e["present"] or e["version"] != e["current_version"] for e in evidence):
            status = "Review required"
        else:
            status = "Recommendation ready"
        versions = conn.execute("""
            SELECT run_id, triggered_by, recorded_at FROM triage_runs
            WHERE investigation_id = %s AND finding->>'environment' = %s ORDER BY run_id DESC
        """, (run["investigation_id"], run["finding"]["environment"])).fetchall()
        return dict(run, evidence=evidence, status=status, versions=versions, checked_as_of=sample_time)
