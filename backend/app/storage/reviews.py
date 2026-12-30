"""Local human decisions. Never copy reviewer input into operational evidence or prompts."""
from app.core.config import SQL_DIR
from . import database as db, remediation as ledger


def events(conn, run_ids):
    if not run_ids or not conn.execute("SELECT to_regclass('investigation_reviews') AS name").fetchone()["name"]:
        return []
    return conn.execute("""
        SELECT * FROM investigation_reviews WHERE run_id=ANY(%s) ORDER BY id
    """, (run_ids,)).fetchall()


def disposition(stage, review):
    if not review or stage not in ("triaged", "review"):
        return stage
    return {"dismissed": "dismissed", "escalated": "review", "unverified": "review",
            "verified": "resolved"}.get(review["outcome"], stage)


def check(conn, review, investigation_id, *, active):
    """Called with the same per-cluster lock as the supervisor and executor."""
    row = conn.execute("""
        SELECT t.run_id, t.run_uid::text, t.finding->>'cluster_id' AS cluster_id
        FROM triage_runs t WHERE t.investigation_id=%s ORDER BY t.run_id DESC LIMIT 1
    """, (investigation_id,)).fetchone()
    if not row or row["run_uid"] != review["run_uid"] or row["cluster_id"] != review["cluster"]:
        raise ledger.Conflict("A newer assessment is available. Reopen the investigation.")
    run_id = row["run_id"]
    past = events(conn, [run_id])
    if (past[-1]["id"] if past else 0) != review["previous"]:
        raise ledger.Conflict("Someone already reviewed this assessment. Refresh the investigation.")
    if past and past[-1]["outcome"] in ("verified", "dismissed"):
        raise ledger.Conflict("This assessment already has a final decision.")
    if db.lab_enabled() and conn.execute("""
        SELECT 1 FROM lab_changes WHERE run_id=%s AND
        (state IN ('executing','verifying','unverified','verified')
         OR (state='pending' AND expires_at > clock_timestamp()))
    """, (run_id,)).fetchone():
        raise ledger.Conflict("A change already has a decision or is awaiting review. Check the change first.")
    if active and conn.execute("""
        SELECT 1 FROM triage_evidence e JOIN records r USING(record_id)
        WHERE e.run_id=%s AND (e.version<>r.version OR NOT r.present
          OR (e.role='subject' AND r.status NOT IN ('firing','acknowledged')))
    """, (run_id,)).fetchone():
        raise ledger.Conflict("The evidence has changed. Check the current alert before resuming triage.")
    return run_id


def save(conn, run_id, review, outcome):
    if not conn.execute("SELECT to_regclass('investigation_reviews') AS name").fetchone()["name"]:
        conn.execute("SELECT pg_advisory_xact_lock(721007)")
        conn.execute((SQL_DIR / 'investigation_reviews.sql').read_text())
    conn.execute("""
        INSERT INTO investigation_reviews (run_id,actor,action,choice,detail,outcome)
        VALUES (%s,'Local operator',%s,%s,%s,%s)
    """, (run_id, review["action"], review["choice"], review["detail"], outcome))
