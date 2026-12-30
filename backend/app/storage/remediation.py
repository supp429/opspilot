"""Lab-only approval ledger. Keep each decision and every subsequent observation."""
from psycopg.types.json import Jsonb

from app.tools.kubernetes.observations import CLUSTER, CONDITION
from . import database as db


class Conflict(Exception):
    """A safe, operator-facing refusal to perform a transition."""


def current_alert(conn, run_id):
    """The latest investigation must still describe exactly one current lab alert."""
    rows = conn.execute("""
        SELECT r.*, e.role, e.version AS observed_version, t.finding,
               (SELECT max(run_id) FROM triage_runs WHERE investigation_id=t.investigation_id) AS latest
        FROM triage_runs t JOIN triage_evidence e USING(run_id)
        JOIN records r USING(record_id) WHERE t.run_id=%s
    """, (run_id,)).fetchall()
    fresh = conn.execute("""
        SELECT NOT failed AND last_success_at > clock_timestamp() - interval '150 seconds' AS ok
        FROM monitor_status
    """).fetchone()
    if not fresh or not fresh["ok"]:
        raise Conflict("A successful, recent monitoring scan is required.")
    if (len(rows) != 1 or (row := rows[0])["role"] != "subject" or row["latest"] != run_id
            or row["version"] != row["observed_version"] or not row["present"]
            or row["status"] not in ("firing", "acknowledged") or row["source"] != "kubernetes"
            or row["record_type"] != "alert" or row["cluster_id"] != CLUSTER or row["environment"] != "dev"
            or row["title"] != CONDITION or row["finding"].get("needs_review", True)
            or row["finding"].get("diagnostic_signals") != row["attributes"].get("signals")
            or row["attributes"].get("signals") not in (["no such host"], ["manifest unknown"])):
        raise Conflict("The investigation is out of date or ineligible. Review the latest alert.")
    from . import reviews
    decisions = reviews.events(conn, [run_id])
    if decisions:
        raise Conflict("A human decision is recorded. Reassess the current evidence before proposing a change.")
    return row["attributes"]


def verified_image(conn, target):
    """Only a verified recovery of this exact Deployment can supply a restore point."""
    match = conn.execute("""
        SELECT change_id::text, updated_at FROM lab_changes
        WHERE state='verified' AND target @> %s
          AND (target->>'generation')::bigint < %s
        ORDER BY updated_at DESC LIMIT 1
    """, (Jsonb({k: target[k] for k in ("cluster", "namespace", "kind", "name", "container", "uid", "after")}),
          target["generation"])).fetchone()
    if not match:
        raise Conflict("No verified image for this Deployment. Escalate for a manual review.")
    return dict(target, verified_change=match["change_id"], verified_at=match["updated_at"].isoformat())


def require_restore_claim(conn, target):
    if verified_image(conn, target) != target or not conn.execute("""
        SELECT 1 FROM lab_changes c
        WHERE c.state='executing' AND c.target=%s AND c.expires_at > clock_timestamp()
          AND EXISTS (SELECT FROM lab_change_events e WHERE e.change_id=c.change_id
                      AND e.event='approved' AND e.actor='Local operator')
    """, (Jsonb(target),)).fetchone():
        raise Conflict("A current approval and verified restore point are required.")


def log(conn, change, event, detail, actor="k8s-admin-agent"):
    conn.execute("""
        INSERT INTO lab_change_events (change_id, actor, event, detail) VALUES (%s,%s,%s,%s)
    """, (change["change_id"], actor, event, detail))


def transition(conn, change, state, detail, actor="k8s-admin-agent"):
    conn.execute("UPDATE lab_changes SET state=%s, updated_at=clock_timestamp() WHERE change_id=%s",
                 (state, change["change_id"]))
    log(conn, change, state, detail, actor)


def create(conn, run_id, target):
    row = conn.execute("""
        INSERT INTO lab_changes (run_id,target) VALUES (%s,%s)
        ON CONFLICT DO NOTHING RETURNING *
    """, (run_id, Jsonb(target))).fetchone()
    if not row:
        raise Conflict("An earlier change still needs a decision or verification.")
    log(conn, row, "pending", "Confirmed the live Pod, ReplicaSet, Deployment and failing image.")
    return row


def locked(conn, run_id, change_id):
    row = conn.execute("""
        SELECT *, expires_at <= clock_timestamp() AS expired,
            updated_at < clock_timestamp() - interval '2 minutes' AS interrupted
        FROM lab_changes WHERE run_id=%s AND change_id=%s FOR UPDATE
    """, (run_id, change_id)).fetchone()
    if not row:
        raise Conflict("No matching change for this investigation.")
    return row


def describe(run_id):
    with db.connect() as conn:
        if not conn.execute("SELECT to_regclass('lab_changes') AS name").fetchone()["name"]:
            return None
        row = conn.execute("""
            SELECT *, expires_at <= clock_timestamp() AS expired,
                updated_at < clock_timestamp() - interval '2 minutes' AS interrupted
            FROM lab_changes WHERE run_id=%s ORDER BY created_at DESC LIMIT 1
        """, (run_id,)).fetchone()
        if row:
            row["events"] = conn.execute("""
                SELECT recorded_at, actor, event, detail FROM lab_change_events
                WHERE change_id=%s ORDER BY id
            """, (row["change_id"],)).fetchall()
            if row["state"] == "pending" and row["expired"]:
                row["state"] = "expired"
        return row


def events(conn, run_ids):
    """Read the complete ledger, including earlier proposals for the same run."""
    if not run_ids or not db.lab_enabled():
        return []
    if not conn.execute("SELECT to_regclass('lab_change_events') AS name").fetchone()["name"]:
        return []
    return conn.execute("""
        SELECT c.run_id, e.id, e.recorded_at, e.actor, e.event, e.detail, c.change_id,
               c.target->>'name' AS workload, c.target->>'before' AS before_image,
               c.target->>'after' AS after_image
          FROM lab_change_events e JOIN lab_changes c USING (change_id)
         WHERE c.run_id = ANY(%s) ORDER BY e.recorded_at, e.id
    """, (run_ids,)).fetchall()


def resolve(conn, change):
    # A replaced Pod has a different UID. Only a verified change can resolve
    # the original alert through its exact run without observing that UID ready.
    conn.execute("""
        UPDATE records r SET status='resolved' FROM triage_evidence e
        WHERE e.run_id=%s AND e.role='subject' AND e.record_id=r.record_id
        AND r.source='kubernetes' AND r.record_type='alert' AND r.cluster_id=%s
        AND r.attributes->>'pod_uid'=%s AND r.attributes->>'image'=%s
        AND r.status IN ('firing','acknowledged')
    """, (change["run_id"], CLUSTER, change["target"]["pod_uid"], change["target"]["before"]))
