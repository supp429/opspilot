"""Persist investigations and the exact record versions behind every finding."""
from hashlib import sha256
import json

from psycopg.types.json import Jsonb

from app.core.exceptions import SnapshotChanged
from . import database as db, identifiers, operations, remediation, reviews


def list_records(env="all", *, kind=None, source_id=None, cluster=None, include_removed=False):
    with db.connect() as conn:
        return conn.execute("""
            SELECT r.record_id, r.record_uid::text, record_type, source, source_id, cluster_id, environment,
                   title, severity, status, present, r.version, advisory_record_id, updated_at,
                   latest.run_id AS latest_run_id, latest.run_uid::text AS latest_run_uid,
                   latest.investigation_uid::text, latest.recorded_at AS last_triaged_at,
                   CASE WHEN latest.version IS NULL THEN 'Not investigated'
                        WHEN latest.version = r.version THEN 'Investigated'
                        ELSE 'Updated since triage' END AS triage_status
              FROM records r
              LEFT JOIN LATERAL (
                  SELECT e.version, e.run_id, t.run_uid, t.recorded_at, i.investigation_uid
                    FROM triage_evidence e JOIN triage_runs t USING (run_id)
                    JOIN investigations i USING (investigation_id)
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
        record_id = identifiers.record_key(conn, record_id)
        versions = conn.execute("""
            SELECT h.version, recorded_at, snapshot, r.record_uid::text
              FROM record_history h JOIN records r USING(record_id)
             WHERE record_id = %s AND (%s = 'all' OR snapshot->>'environment' = %s)
             ORDER BY h.version DESC
        """, (record_id, env, env)).fetchall()
        if not versions:
            return None
        runs = conn.execute("""
            SELECT r.*, i.investigation_uid::text, link.role, link.version, (
                SELECT jsonb_agg(jsonb_build_object(
                    'record_id', e.record_id, 'record_uid', s.record_uid, 'version', e.version, 'role', e.role,
                    'source_id', h.snapshot->>'source_id', 'record_type', h.snapshot->>'record_type'
                ) ORDER BY e.record_id)
                FROM triage_evidence e JOIN record_history h USING (record_id, version)
                JOIN records s USING(record_id)
                WHERE e.run_id = r.run_id
            ) AS evidence
            FROM triage_evidence link JOIN triage_runs r USING (run_id)
            JOIN investigations i USING(investigation_id)
            WHERE link.record_id = %s AND (%s = 'all' OR r.finding->>'environment' = %s)
            ORDER BY r.run_id DESC
        """, (record_id, env, env)).fetchall()
        changes = remediation.events(conn, [r["run_id"] for r in runs if r["role"] == "subject"])
        return dict(record_id=record_id, record_uid=versions[0]["record_uid"], versions=versions,
                    runs=runs, changes=changes, live=db.lab_enabled())


def _fingerprint(group):
    # An acknowledgment alone is not new diagnostic evidence. Keep the full
    # status in record_history so a later run still cites the actual version.
    alerts = [{k: v for k, v in a.items() if k not in ("record_version", "status", "record_uid")}
              for a in group["alerts"]]
    context = [{k: v for k, v in row.items() if k != "record_uid"}
               for row in group["related_incidents"] + group["related_changes"]]
    payload = sorted(alerts + context, key=lambda r: r["record_id"])
    return sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()


def _prepare(conn, group, trigger):
    ids = sorted(a["record_id"] for a in group["alerts"])
    key = (group["cluster_id"], ids)
    current = conn.execute("""
        SELECT investigation_id, last_input FROM investigations
         WHERE cluster_id = %s AND subject_ids = %s::bigint[]
    """, key).fetchone()
    # Correlation has already determined the scope of this group. An unambiguous
    # expansion or contraction keeps the case, without changing any run's links.
    # A shared incident or change alone is never a match. Lab targets stay isolated.
    if not current and not db.lab_enabled():
        candidates = conn.execute("""
            SELECT i.investigation_id, i.last_input
              FROM investigations i
              JOIN LATERAL (
                  SELECT finding FROM triage_runs WHERE investigation_id=i.investigation_id
                  ORDER BY run_id DESC LIMIT 1
              ) last_run ON true
             WHERE i.cluster_id = %(cluster)s
               AND last_run.finding->>'environment' = %(env)s
               AND i.subject_ids && %(ids)s::bigint[]
               AND NOT EXISTS (
                   SELECT FROM records r WHERE r.record_id = ANY(i.subject_ids)
                    AND NOT r.record_id = ANY(%(ids)s::bigint[])
                    AND (NOT r.present OR r.status <> 'resolved')
               )
             LIMIT 2
        """, dict(cluster=group["cluster_id"], ids=ids, env=group["environment"])).fetchall()
        if len(candidates) == 1:
            current = candidates[0]
            conn.execute("UPDATE investigations SET subject_ids = %s WHERE investigation_id = %s",
                         (ids, current["investigation_id"]))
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
            SELECT investigation_id, investigation_uid::text, run_id, run_uid::text, finding, engine
              FROM triage_runs JOIN investigations USING(investigation_id)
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
        INSERT INTO triage_runs (investigation_id, triggered_by, as_of, engine, model, finding, recorded_at)
        VALUES (%s, %s, %s, %s, %s, %s, clock_timestamp()) RETURNING run_id, run_uid::text,
            (SELECT investigation_uid::text FROM investigations WHERE investigation_id = %s) AS investigation_uid
    """, (investigation_id, state["trigger"], state["as_of"], finding["engine"],
          finding.get("model"), Jsonb(finding), investigation_id)).fetchone()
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
        # An expanding case can change its subject IDs. Serialize by cluster
        # rather than the initial alert set, in a stable order across requests.
        # Only the live store shares the executor's lock.
        if db.lab_enabled():
            conn.execute("SELECT pg_advisory_xact_lock(721003)")
        elif groups:
            conn.execute("""
                SELECT pg_advisory_xact_lock(721005, key) FROM (
                    SELECT DISTINCT hashtext(cluster) AS key FROM unnest(%s::text[]) AS cluster
                    ORDER BY key
                ) locks
            """, ([g["cluster_id"] for g in groups],))
        pending, results = [], []
        for group in groups:
            investigation_id, saved = _prepare(conn, group, state["trigger"])
            if investigation_id:
                pending.append((investigation_id, group))
            elif saved:
                results.append(saved)
        if review := state.get("review"):
            if len(pending) != 1 or not state.get("target") or state["trigger"] != "on_demand":
                raise remediation.Conflict("This investigation is no longer active. Check the latest records.")
            case, group = pending[0]
            reviewed = reviews.check(conn, review, case, active=True)
            reviews.save(conn, reviewed, review, "resumed")
            group["operator_check"] = review["check"]
            if db.lab_enabled() and review["action"] == "confirm":
                group["operator_diagnosis"] = review["choice"]
        if pending:
            operations.publish_progress(conn, pending)
        fresh = generate([g for _, g in pending])
        if str(db.state(conn, lock=True)["revision"]) != state["revision"]:
            raise SnapshotChanged("Operational data changed during triage.")
        for (investigation_id, group), finding in zip(pending, fresh, strict=True):
            results.append(_save(conn, investigation_id, group, finding, state))
        return results
