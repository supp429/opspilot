"""An explicit local review starts the exercise. Repair always needs another approval."""
from datetime import UTC, datetime

from kubernetes.client.exceptions import ApiException
from psycopg.types.json import Jsonb

from app.storage import database as db
from app.storage.remediation import Conflict
from . import _guard, _lock, cluster


def latest(conn):
    row = conn.execute("""
        SELECT *, clock_timestamp() >= expires_at AS expired,
               EXISTS(SELECT FROM lab_changes c WHERE c.state='verified'
                      AND c.updated_at > x.decided_at AND c.target->>'uid'=x.target->>'uid') AS recovered
          FROM lab_exercises x ORDER BY created_at DESC LIMIT 1
    """).fetchone()
    if row and row["expired"] and row["state"] == "pending":
        row["state"] = "expired"
    return row


def _target(conn):
    ok = conn.execute("""
        SELECT NOT failed AND NOT once AND last_success_at > clock_timestamp() - interval '150 seconds'
            AND NOT EXISTS (SELECT FROM records WHERE source='kubernetes' AND present
                            AND record_type='alert' AND status IN ('firing','acknowledged'))
            AND NOT EXISTS (SELECT FROM lab_changes WHERE state IN ('executing','verifying','unverified'))
            AS ready FROM monitor_status
    """).fetchone()
    if not ok or not ok["ready"]:
        raise Conflict("Wait for a successful background scan and resolve active lab alerts first.")
    try:
        return cluster.exercise_target()
    except cluster.Changed:
        raise Conflict("Checkout must have a complete rollout with one healthy, approved Pod.") from None
    except Exception:
        raise Conflict("Cannot verify checkout. Check the lab reader and executor credentials.") from None


def review(action, exercise_id=None):
    _guard()
    if not db.mixed_fleet() or not db.live_request.get():
        raise Conflict("Exercises are available only in the local fleet.")
    with db.connect() as conn:
        _lock(conn)
        row = latest(conn)
        if action == "prepare" and exercise_id is None:
            target = _target(conn)
            if row and row["state"] == "pending" and row["target"] == target:
                return row
            if row and row["state"] == "executing":
                raise Conflict("The earlier request has an uncertain outcome. Inspect the Deployment.")
            conn.execute("""
                UPDATE lab_exercises SET state=CASE WHEN expires_at <= clock_timestamp()
                    THEN 'expired' ELSE 'stale' END WHERE state='pending'
            """)
            conn.execute("INSERT INTO lab_exercises (target) VALUES (%s)", (Jsonb(target),))
            return latest(conn)
        if (not row or row["exercise_id"] != exercise_id or row["state"] != "pending"
                or action not in ("confirm", "cancel")):
            raise Conflict("This exercise requires a new review.")
        state = "cancelled"
        if action == "confirm":
            try:
                state = "executing" if _target(conn) == row["target"] else "stale"
            except Conflict:
                state = "stale"
            if row["expires_at"] <= datetime.now(UTC):
                state = "expired"
        conn.execute("""
            UPDATE lab_exercises SET state=%s, decision=%s, decided_at=clock_timestamp()
            WHERE exercise_id=%s AND state='pending'
        """, (state, action, exercise_id))
        if state != "executing":
            return latest(conn)
    # Commit the one-use approval before dispatch. Never replay an ambiguous write.
    try:
        cluster.start_exercise(row["target"])
        state = "started"
    except Exception as exc:
        state = "failed" if isinstance(exc, ApiException) and exc.status in (401, 403, 404, 409, 422) else "unknown"
    with db.connect() as conn:
        conn.execute("""
            UPDATE lab_exercises SET state=%s, finished_at=clock_timestamp()
            WHERE exercise_id=%s AND state='executing'
        """, (state, exercise_id))
        return latest(conn)
