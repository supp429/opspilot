"""Monitor observations and immutable investigation evidence for the operator UI."""
from datetime import timedelta

from app.agents.supervisor.lifecycle import OWNER, assessment_status
from app.core.config import SQL_DIR
from . import database as db, identifiers, remediation, reviews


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
            SELECT run_id, run_uid::text, investigation_id, investigation_uid::text, triggered_by, recorded_at, as_of,
                   finding->>'title' AS title, finding->>'cluster_id' AS cluster_id,
                   finding->>'severity' AS severity, finding->>'environment' AS environment,
                   jsonb_array_length(finding->'alert_ids') AS alerts
            FROM triage_runs JOIN investigations USING(investigation_id) ORDER BY run_id DESC LIMIT 20
        """).fetchall()
        return {"monitor": monitor, "runs": runs}


def investigation(run_id, env):
    """Keep the cited evidence separate from today's status of those records."""
    with db.connect() as conn:
        conn.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY")
        run_id = identifiers.run_key(conn, run_id)
        run = conn.execute("""
            SELECT t.*, i.investigation_uid::text FROM triage_runs t JOIN investigations i USING(investigation_id)
            WHERE run_id = %s
            AND (%s = 'all' OR finding->>'environment' = %s)
        """, (run_id, env, env)).fetchone()
        if not run:
            return None
        evidence = conn.execute("""
            SELECT e.role, e.version, h.snapshot, r.record_uid::text, r.present, r.version AS current_version,
                   r.status AS current_status, r.updated_at
            FROM triage_evidence e JOIN record_history h USING(record_id, version)
            JOIN records r USING(record_id) WHERE e.run_id = %s ORDER BY e.role DESC, e.record_id
        """, (run_id,)).fetchall()
        sample_time = db.state(conn)["sample_time"]
        status = assessment_status(evidence, run, sample_time)
        versions = conn.execute("""
            SELECT run_id, run_uid::text, triggered_by, recorded_at, as_of, engine, model,
                   finding->'supervision' AS supervision, finding->>'agent' AS agent, finding->'diagnostic_signals' AS diagnostic_signals, finding->>'title' AS title,
                   finding->>'likely_cause' AS assessment, finding->>'confidence' AS confidence,
                   finding->'alert_ids' AS alert_ids, finding->>'needs_review' = 'true' AS needs_review
              FROM triage_runs
            WHERE investigation_id = %s AND finding->>'environment' = %s ORDER BY run_id DESC
        """, (run["investigation_id"], run["finding"]["environment"])).fetchall()
        run_ids = [v["run_id"] for v in versions]
        changes = remediation.events(conn, run_ids)
        subjects = conn.execute("""
            SELECT DISTINCT ON (e.record_id) e.record_id, r.record_uid::text, e.run_id, t.recorded_at,
                   h.snapshot->>'source_id' AS source_id, h.snapshot->>'title' AS title,
                   h.snapshot->>'source' AS source, h.snapshot->>'created_at' AS detected_at,
                   h.snapshot->'attributes'->>'pod' AS pod,
                   h.snapshot->'attributes'->>'namespace' AS namespace
              FROM triage_evidence e JOIN record_history h USING(record_id, version)
              JOIN records r USING(record_id) JOIN triage_runs t USING(run_id)
             WHERE e.run_id = ANY(%s) AND e.role='subject'
             ORDER BY e.record_id, e.run_id
        """, (run_ids,)).fetchall()
        return dict(run, owner=OWNER, evidence=evidence, status=status, versions=versions, checked_as_of=sample_time,
                    live=db.lab_enabled(), changes=changes, subjects=subjects, reviews=reviews.events(conn, run_ids))
