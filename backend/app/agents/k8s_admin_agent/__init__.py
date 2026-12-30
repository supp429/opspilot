"""One-shot execution of a human-reviewed image correction in the development lab."""
from datetime import UTC, datetime
import os
from time import sleep

from kubernetes.client.exceptions import ApiException

from app.storage import database as db, remediation as ledger
from . import cluster

AGENT = "k8s-admin-agent"
LOCAL = "Local operator"


def candidate(alert):
    """A display hint only. The executor always proves live Deployment ownership."""
    return (alert.get("container") == cluster.NAME and alert.get("pod", "").startswith(cluster.NAME + "-")
            and cluster.supported_failure(alert.get("image"), alert.get("signals")))


def enabled():
    return db.lab_enabled() and os.environ.get("OPSPILOT_K8S_ADMIN") == "1"


def _guard():
    if not enabled() or not db.enabled():
        raise ledger.Conflict("Lab remediation is disabled.")


def _lock(conn):
    # Serialize with live publishing and the selection of a new investigation run.
    conn.execute("SELECT pg_advisory_xact_lock(721003)")
    conn.execute("SELECT pg_advisory_xact_lock(721004)")


def _target(conn, alert):
    cluster.require(cluster.supported_failure(alert.get("image"), alert.get("signals")))
    target = cluster.inspect(alert)
    if alert["image"] == cluster.BEFORE:
        return target
    cluster.require(target["before"] == alert["image"] and target["after"] == cluster.AFTER)
    return ledger.verified_image(conn, target)


def propose(run_id):
    _guard()
    with db.connect() as conn:
        _lock(conn)
        alert = ledger.current_alert(conn, run_id)
        try:
            target = _target(conn, alert)
        except ledger.Conflict:
            raise
        except cluster.Changed:
            raise ledger.Conflict("The failing Pod no longer matches the checkout lab Deployment.") from None
        except ApiException as error:
            if error.status in (401, 403):
                raise ledger.Conflict("Kubernetes denied the deployment check. Check the lab executor token and permissions.") from None
            raise ledger.Conflict("Cannot confirm the live Deployment. Check the lab connection.") from None
        except Exception:
            raise ledger.Conflict("Cannot confirm the live target. Check MCP and the lab credentials.") from None
        previous = conn.execute("""
            SELECT *, expires_at <= clock_timestamp() AS expired FROM lab_changes
            WHERE target->>'uid'=%s ORDER BY created_at DESC LIMIT 1 FOR UPDATE
        """, (target["uid"],)).fetchone()
        if previous and previous["state"] == "pending":
            if previous["expired"]:
                ledger.transition(conn, previous, "expired", "Review window elapsed.")
            elif previous["run_id"] == run_id and previous["target"] == target:
                return
            else:
                ledger.transition(conn, previous, "stale", "A newer proposal superseded this review.")
        elif previous and previous["run_id"] == run_id and previous["state"] not in ("expired", "stale"):
            raise ledger.Conflict("Run a new investigation before requesting another change.")
        ledger.create(conn, run_id, target)


def decide(run_id, change_id, decision):
    """Consume a decision exactly once, then make at most one conditional API request."""
    _guard()
    with db.connect() as conn:
        _lock(conn)
        row = ledger.locked(conn, run_id, change_id)
        if row["state"] != "pending":
            raise ledger.Conflict("This proposal has already been handled.")
        if row["expired"]:
            ledger.transition(conn, row, "expired", "Review window elapsed. Prepare a fresh proposal.")
            return False
        if decision in ("reject", "revise"):
            state = "rejected" if decision == "reject" else "revision_requested"
            ledger.transition(conn, row, state, "No change applied. A new proposal needs a fresh review.", LOCAL)
            return False
        if decision != "approve":
            raise ledger.Conflict("Explicit approval is required.")
        ledger.log(conn, row, "approved", "Approved this exact image change for one execution.", LOCAL)
        try:
            alert = ledger.current_alert(conn, run_id)
            cluster.require(_target(conn, alert) == row["target"])
        except (ledger.Conflict, cluster.Changed):
            ledger.transition(conn, row, "stale", "Evidence or target changed. Review again before applying.")
            return False
        except Exception:
            ledger.transition(conn, row, "stale", "Revalidation unavailable. No change sent.")
            return False
        if row["expires_at"] <= datetime.now(UTC):
            ledger.transition(conn, row, "expired", "Review expired during revalidation.")
            return False
        ledger.transition(conn, row, "executing", "Revalidated the approved target and evidence.")
    # Commit the one-use claim before I/O. Crashes and timeouts must never replay a write.
    try:
        cluster.apply_image(row["target"])
    except Exception as exc:
        status = exc.status if isinstance(exc, ApiException) else None
        if status in (409, 422, 404):
            state, detail = "stale", "Kubernetes rejected the target or patch. A new review is required."
        elif status in (401, 403):
            state, detail = "failed", "Kubernetes denied the request. Check the executor identity."
        else:
            state, detail = "unverified", "Unknown write outcome. Verify the live state before any further action."
    else:
        state, detail = "verifying", "Kubernetes accepted the image change. Checking the new rollout."
    with db.connect() as conn:
        row = ledger.locked(conn, run_id, change_id)
        if row["state"] != "executing":
            return False
        ledger.transition(conn, row, state, detail)
    return state == "verifying"


def recheck(run_id, change_id):
    _guard()
    with db.connect() as conn:
        row = ledger.locked(conn, run_id, change_id)
        if row["state"] != "unverified" and not (
                row["interrupted"] and row["state"] in ("executing", "verifying")):
            raise ledger.Conflict("This change is not awaiting a recovery check.")
        ledger.transition(conn, row, "verifying", "Requested fresh verification without another write.", LOCAL)


def verify(run_id, change_id):
    """Background task. No write retries or automatic rollback on uncertain recovery."""
    _guard()
    with db.connect() as conn:
        row = ledger.locked(conn, run_id, change_id)
        if row["state"] != "verifying":
            return
    recovered = False
    for attempt in range(12):
        if attempt:
            sleep(3)
        try:
            recovered = cluster.recovery(row["target"])
        except Exception:
            break
        if recovered:
            break
    with db.connect() as conn:
        _lock(conn)
        current = ledger.locked(conn, run_id, change_id)
        if current["state"] != "verifying" or current["updated_at"] != row["updated_at"]:
            return
        if recovered:
            ledger.resolve(conn, row)
            ledger.transition(conn, row, "verified", "Rollout complete. The replacement Pod passed HTTP startup and readiness checks.")
        else:
            ledger.transition(conn, row, "unverified", "Recovery not confirmed. Check the workload and recheck without reapplying.")


def verify_manual(conn, run_id, subject):
    """Record recovery only after independent observation of the exact lab workload."""
    _guard()
    alert = subject["attributes"]
    cluster_id = subject["cluster_id"]
    if (cluster_id != cluster.CLUSTER or subject["source"] != "kubernetes"
            or subject["environment"] != "dev" or subject["title"] != cluster.CONDITION):
        raise ledger.Conflict("Manual verification is limited to the lab checkout Deployment.")
    if not conn.execute("""
        SELECT 1 FROM records r JOIN triage_evidence e USING(record_id)
        WHERE e.run_id=%s AND e.role='subject' AND r.attributes->>'pod_uid'=%s
          AND r.attributes->>'image'=%s AND r.attributes->>'container'=%s
    """, (run_id, alert["pod_uid"], alert["image"], cluster.NAME)).fetchone():
        raise ledger.Conflict("The workload evidence changed. Open the latest investigation.")
    try:
        healthy = cluster.manual_recovery(alert)
    except Exception:
        healthy = False
    if not healthy:
        return "unverified"
    ledger.resolve(conn, dict(run_id=run_id, target=dict(pod_uid=alert["pod_uid"], before=alert["image"])))
    return "verified"
