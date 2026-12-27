"""Persist investigations and the exact record versions behind every finding."""
from hashlib import sha256
import json

from psycopg.types.json import Jsonb

from app.core.exceptions import SnapshotChanged
from . import database as db


def list_records(env="all", *, kind=None, source_id=None, cluster=None, include_removed=False):
    with db.connect() as conn:
        return conn.execute("""
            SELECT r.record_id, record_type, source, source_id, cluster_id, environment,
                   title, severity, status, present, r.version, advisory_record_id, updated_at,
                   latest.run_id AS latest_run_id, latest.recorded_at AS last_triaged_at,
                   CASE WHEN latest.version IS NULL THEN 'Not investigated'
                        WHEN latest.version = r.version THEN 'Investigated'
                        ELSE 'Updated since triage' END AS triage_status
              FROM records r
              LEFT JOIN LATERAL (
                  SELECT e.version, e.run_id, t.recorded_at
                    FROM triage_evidence e JOIN triage_runs t USING (run_id)
                   WHERE e.record_id = r.record_id AND e.role = 'subject'
                   ORDER BY e.run_id DESC LIMIT 1
              ) latest ON true
             WHERE (present OR %(removed)s) AND (%(env)s = 'all' OR environment = %(env)s)
               AND (%(kind)s::text IS NULL OR record_type = %(kind)s)
               AND (%(source_id)s::text IS NULL OR source_id = %(source_id)s)
               AND (%(cluster)s::text IS NULL OR cluster_id = %(cluster)s)
             ORDER BY record_id
        """, dict(env=env, kind=kind, source_id=source_id, cluster=cluster,
                  removed=include_removed)).fetchall()


def record_history(record_id, env="all"):
    with db.connect() as conn:
        conn.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY")
        versions = conn.execute("""
            SELECT version, recorded_at, snapshot FROM record_history
             WHERE record_id = %s AND (%s = 'all' OR snapshot->>'environment' = %s)
             ORDER BY version DESC
        """, (record_id, env, env)).fetchall()
        if not versions:
            return None
        runs = conn.execute("""
            SELECT r.*, link.role, link.version, (
                SELECT jsonb_agg(jsonb_build_object(
                    'record_id', e.record_id, 'version', e.version, 'role', e.role,
                    'source_id', h.snapshot->>'source_id', 'record_type', h.snapshot->>'record_type'
                ) ORDER BY e.record_id)
                FROM triage_evidence e JOIN record_history h USING (record_id, version)
                WHERE e.run_id = r.run_id
            ) AS evidence
            FROM triage_evidence link JOIN triage_runs r USING (run_id)
            WHERE link.record_id = %s AND (%s = 'all' OR r.finding->>'environment' = %s)
            ORDER BY r.run_id DESC
        """, (record_id, env, env)).fetchall()
        return {"record_id": record_id, "versions": versions, "runs": runs}


def _fingerprint(group):
    # An acknowledgment alone is not new diagnostic evidence. Keep the full
    # status in record_history so a later run still cites the actual version.
    alerts = [{k: v for k, v in a.items() if k not in ("record_version", "status")}
              for a in group["alerts"]]
    context = group["related_incidents"] + group["related_changes"]
    payload = sorted(alerts + context, key=lambda r: r["record_id"])
    return sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()


def _prepare(conn, group, trigger):
    ids = sorted(a["record_id"] for a in group["alerts"])
    key = (group["cluster_id"], ids)
    current = conn.execute("""
        SELECT investigation_id, last_input FROM investigations
         WHERE cluster_id = %s AND subject_ids = %s::bigint[]
    """, key).fetchone()
    fingerprint = _fingerprint(group)
    if not current:
        current = conn.execute("""
            INSERT INTO investigations(cluster_id, subject_ids, last_input) VALUES (%s, %s, %s)
            RETURNING investigation_id
        """, (*key, fingerprint)).fetchone()
        # First sight of an already acknowledged group establishes a baseline.
        if trigger == "background" and all(a["status"] == "acknowledged" for a in group["alerts"]):
            return None, None
    elif current["last_input"] == fingerprint and trigger in ("background", "dashboard"):
        if trigger == "background":
            return None, None
        saved = conn.execute("""
            SELECT investigation_id, run_id, finding, engine FROM triage_runs
             WHERE investigation_id = %s ORDER BY run_id DESC LIMIT 1
        """, (current["investigation_id"],)).fetchone()
        if saved:
            return None, {**saved.pop("finding"), **saved}
    else:
        conn.execute("UPDATE investigations SET last_input = %s WHERE investigation_id = %s",
                     (fingerprint, current["investigation_id"]))
    return current["investigation_id"], None


def _save(conn, investigation_id, group, finding, state):
    run = conn.execute("""
        INSERT INTO triage_runs (investigation_id, triggered_by, as_of, engine, model, finding)
        VALUES (%s, %s, %s, %s, %s, %s) RETURNING run_id
    """, (investigation_id, state["trigger"], state["as_of"], finding["engine"],
          finding.get("model"), Jsonb(finding))).fetchone()
    with conn.cursor() as cursor:
        cursor.executemany("""
            INSERT INTO triage_evidence(run_id, record_id, version, role)
            VALUES (%s, %s, %s, %s)
        """, [(run["run_id"], r["record_id"], r["record_version"], role)
              for role, rows in (("subject", group["alerts"]),
                                 ("context", group["related_incidents"] + group["related_changes"]))
              for r in rows])
    return {**finding, "investigation_id": investigation_id, **run}


def investigate(groups, state, generate):
    """Share completed work across callers and reject evidence changes during analysis."""
    with db.connect() as conn:
        # A separate lock from the importer lets imports complete during reasoning.
        conn.execute("SELECT pg_advisory_xact_lock(721003)")
        pending, results = [], []
        for group in groups:
            investigation_id, saved = _prepare(conn, group, state["trigger"])
            if investigation_id:
                pending.append((investigation_id, group))
            elif saved:
                results.append(saved)
        fresh = generate([g for _, g in pending])
        if str(db.state(conn, lock=True)["revision"]) != state["revision"]:
            raise SnapshotChanged("Operational data changed during triage.")
        for (investigation_id, group), finding in zip(pending, fresh, strict=True):
            results.append(_save(conn, investigation_id, group, finding, state))
        return results
