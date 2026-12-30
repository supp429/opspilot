"""Current investigation stages and measured outcomes, scoped to one operational store."""
from psycopg.types.json import Jsonb

from app.agents.supervisor.lifecycle import OWNER, stage
from . import database as db, reviews
from .activity import monitor_state


def publish_progress(conn, pending):
    """Expose the batch while its findings are still uncommitted.

    Independent requests can investigate different clusters concurrently.
    Transaction identity hides a batch after commit, rollback or a lost worker.
    """
    owner = conn.execute("SELECT pg_backend_pid() AS pid, transaction_timestamp() AS started").fetchone()
    public_ids = {r["investigation_id"]: r["investigation_uid"] for r in conn.execute("""
        SELECT investigation_id, investigation_uid::text FROM investigations WHERE investigation_id=ANY(%s)
    """, ([key for key, _ in pending],))}
    batch = []
    for key, group in pending:
        alerts = group["alerts"]
        batch.append(dict(owner=OWNER, investigation_id=key, investigation_uid=public_ids[key],
                          cluster_id=group["cluster_id"], environment=group["environment"],
                          title=", ".join(sorted({a["alertname"] for a in alerts})),
                          severity=max((a["severity"] for a in alerts),
                                       key=lambda value: {"critical": 3, "warning": 2}.get(value, 1)),
                          alert_ids=[a["alert_id"] for a in alerts],
                          record_uids=[a["record_uid"] for a in alerts],
                          namespaces=sorted({a["namespace"] for a in alerts}),
                          updated_at=owner["started"].isoformat(), alerts=len(alerts), stage="investigating"))
    with db.connect() as progress:
        if not progress.execute("SELECT to_regclass('investigation_progress') AS name").fetchone()["name"]:
            progress.execute("SELECT pg_advisory_xact_lock(721006)")
            progress.execute("""
                CREATE TABLE IF NOT EXISTS investigation_progress (
                    pid integer PRIMARY KEY, started timestamptz NOT NULL, batch jsonb NOT NULL
                )
            """)
        progress.execute("""
            DELETE FROM investigation_progress p WHERE NOT EXISTS (
                SELECT FROM pg_stat_activity a WHERE a.pid=p.pid AND a.xact_start=p.started
            )
        """)
        progress.execute("""
            INSERT INTO investigation_progress(pid, started, batch) VALUES (%s, %s, %s)
            ON CONFLICT (pid) DO UPDATE SET started=excluded.started, batch=excluded.batch
        """, (owner["pid"], owner["started"], Jsonb(batch)))


def snapshot():
    if not db.enabled():
        return None
    with db.connect() as conn:
        conn.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY")
        tables = conn.execute("""
            SELECT to_regclass('investigation_progress') AS progress, to_regclass('lab_changes') AS changes,
                   to_regclass('monitor_status') AS monitor, now() AS observed_at,
                   now() - interval '24 hours' AS since
        """).fetchone()
        monitor = None
        if tables["monitor"]:
            monitor = conn.execute("SELECT *, now() AS observed_at FROM monitor_status").fetchone()
            if monitor:
                monitor["status"] = monitor_state(monitor)
        active = []
        if tables["progress"]:
            for work in conn.execute("""
                SELECT batch FROM investigation_progress p JOIN pg_stat_activity a
                  ON a.pid=p.pid AND a.xact_start=p.started
                 ORDER BY p.started
            """):
                active.extend(work["batch"])
        changes = []
        if db.lab_enabled() and tables["changes"]:
            changes = conn.execute("""
                SELECT c.run_id, t.run_uid::text, t.investigation_id, t.finding->>'environment' AS environment,
                       c.target->>'cluster' AS cluster_id, c.target->>'name' AS name,
                       c.created_at, c.updated_at, c.expires_at,
                       c.updated_at < now() - interval '2 minutes' AS interrupted,
                       CASE WHEN c.state='pending' AND c.expires_at <= now() THEN 'expired'
                            ELSE c.state END AS state
                  FROM lab_changes c JOIN triage_runs t USING (run_id)
                 ORDER BY c.created_at DESC
            """).fetchall()
        rows = conn.execute("""
            WITH latest AS (
                SELECT DISTINCT ON (investigation_id) investigation_id, run_id, run_uid, finding, recorded_at,
                       min(recorded_at) OVER (PARTITION BY investigation_id) AS first_run_at
                  FROM triage_runs ORDER BY investigation_id, run_id DESC
            )
            SELECT t.investigation_id, i.investigation_uid::text, t.run_id, t.run_uid::text,
                   t.recorded_at, t.first_run_at, runs.run_uids,
                   t.finding->>'cluster_id' AS cluster_id, t.finding->>'environment' AS environment,
                   t.finding->>'title' AS title, t.finding->>'severity' AS severity,
                   t.finding->'alert_ids' AS alert_ids, t.finding->'alert_names' AS alert_names,
                   t.finding->'score' AS score, t.finding->'supervision'->>'mode' AS supervision_mode,
                   (t.finding->>'needs_review')::boolean AS needs_review,
                   evidence.*
              FROM latest t JOIN investigations i USING(investigation_id)
              CROSS JOIN LATERAL (
                  SELECT array_agg(run_uid::text) AS run_uids FROM triage_runs
                   WHERE investigation_id=t.investigation_id
                     AND finding->>'environment'=t.finding->>'environment'
              ) runs CROSS JOIN LATERAL (
                  SELECT bool_and(r.present AND e.version=r.version) AS current,
                         bool_and(r.present AND r.status IN ('firing','acknowledged'))
                             FILTER (WHERE e.role='subject') AS active_subjects,
                         count(*) FILTER (WHERE e.role='subject') AS alerts,
                         min(r.created_at) FILTER (WHERE e.role='subject') AS detected_at,
                         max(r.updated_at) AS evidence_updated_at,
                         array_agg(r.record_uid::text) AS record_uids,
                         bool_and(NOT r.present) FILTER (WHERE e.role='subject') AS missing_subjects,
                         bool_and(h.snapshot->'attributes'->>'summary' ILIKE '%unauthorized%')
                             FILTER (WHERE e.role='subject') AS denied,
                         array_agg(h.snapshot->>'source_id') FILTER (WHERE e.role='context') AS context_ids,
                         array_agg(DISTINCT h.snapshot->'attributes'->>'namespace')
                             FILTER (WHERE e.role='subject') AS namespaces
                    FROM triage_evidence e JOIN record_history h USING (record_id, version)
                         JOIN records r USING (record_id)
                   WHERE e.run_id=t.run_id
              ) evidence ORDER BY t.recorded_at DESC, t.run_id DESC
        """).fetchall()
        recent = {r["run_id"]: r for r in reviews.events(conn, [row["run_id"] for row in rows])}
    by_run = {c["run_id"]: c for c in reversed(changes)}
    in_flight = {item["investigation_id"] for item in active}
    cases = []
    for row in rows:
        # Reimports retire sample scenarios. Retain their history without putting
        # them in the current queue. Missing live evidence still needs review.
        if not db.lab_enabled() and not row["active_subjects"]:
            continue
        change = by_run.get(row["run_id"])
        row["owner"] = OWNER
        row["stage"] = stage(current=row["current"], needs_review=row["needs_review"], change=change)
        if change:
            row["workload"] = change["name"]
        row["updated_at"] = max(row["recorded_at"], row.pop("evidence_updated_at"),
                                change["updated_at"] if change else row["recorded_at"])
        row["recent"] = row["recorded_at"] >= tables["since"]
        if change and row["stage"] == "resolved":
            row["verified_at"] = change["updated_at"]
            row["recent_recovery"] = change["updated_at"] >= tables["since"]
        decision = recent.get(row["run_id"])
        if decision:
            row["stage"] = reviews.disposition(row["stage"], decision)
            row["updated_at"] = max(row["updated_at"], decision["recorded_at"])
            if decision["outcome"] == "escalated":
                row["assignee"] = decision["detail"]
            if decision["outcome"] == "verified":
                row["verified_at"] = decision["recorded_at"]
                row["recent_recovery"] = decision["recorded_at"] >= tables["since"]
        if row["investigation_id"] not in in_flight:
            cases.append(row)
    return dict(observed_at=tables["observed_at"], since=tables["since"], monitor=monitor,
                cases=active + cases, changes=changes, live=db.lab_enabled())
