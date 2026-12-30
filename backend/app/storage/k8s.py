"""Publish a complete lab scan atomically, preserving earlier alert occurrences."""
from datetime import UTC

from psycopg import sql
from psycopg.types.json import Jsonb

from app.core.config import SQL_DIR
from . import database as db, identifiers


def initialize():
    if not db.lab_enabled():
        raise ValueError("Lab storage is disabled")
    with db.connect() as conn:
        conn.execute("SELECT pg_advisory_xact_lock(721004)")
        conn.execute(sql.SQL("CREATE SCHEMA IF NOT EXISTS {}").format(sql.Identifier(db.LAB_SCHEMA)))
        if not conn.execute("SELECT to_regclass('records') AS name").fetchone()["name"]:
            conn.execute((SQL_DIR / "schema.sql").read_text())
            conn.execute((SQL_DIR / "assistant_traces.sql").read_text())
            conn.execute("CREATE SEQUENCE lab_alert_id START 3000000")
        identifiers.install(conn)
        if not conn.execute("SELECT to_regclass('lab_changes') AS name").fetchone()["name"]:
            conn.execute((SQL_DIR / "lab_changes.sql").read_text())
        if not conn.execute("SELECT to_regclass('lab_exercises') AS name").fetchone()["name"]:
            conn.execute((SQL_DIR / "lab_exercises.sql").read_text())


def publish(cluster, namespace, condition, observed, evidence, started):
    if not db.lab_enabled():
        raise ValueError("Lab storage is disabled")
    current = {(c.uid, c.name): c for c in observed}
    if len(current) != len(observed):
        raise ValueError("Duplicate container in snapshot")
    with db.connect() as conn:
        last = conn.execute("SELECT imported_at FROM operational_state FOR UPDATE").fetchone()
        if last["imported_at"] and last["imported_at"] >= started:
            raise ValueError("Superseded lab scan")
        conn.execute("""
            INSERT INTO records (source, record_type, source_id, cluster_id, environment, title, attributes, position)
            VALUES ('kubernetes', 'cluster', %s, %s, 'dev', %s, %s, 0) ON CONFLICT DO NOTHING
        """, (cluster, cluster, cluster, Jsonb(dict(platform="Kubernetes", region=namespace,
                  nodes_not_ready=None, node_count=None, degraded_operators=None))))
        existing = conn.execute("""
            SELECT record_id, attributes, present FROM records WHERE source = 'kubernetes'
            AND record_type = 'alert' AND cluster_id = %s AND title = %s
            AND status IN ('firing','acknowledged') FOR UPDATE
        """, (cluster, condition)).fetchall()
        for row in existing:
            attrs = row["attributes"]
            item = current.pop((attrs["pod_uid"], attrs["container"]), None)
            if item and item.state == "ready":
                conn.execute("UPDATE records SET status = 'resolved', present = true WHERE record_id = %s",
                             (row["record_id"],))
                continue
            # Losing sight of a pod means evidence is unavailable, never verified recovery.
            present = bool(item and item.state in (condition, "ErrImagePull"))
            if present and (item.uid in evidence or item.image != attrs.get("image", "")
                            or item.signals and list(item.signals) != attrs.get("signals")):
                # Event expiry and repeated counts are not changes in the underlying symptom.
                reasons = sorted(set(attrs["events"]) | set(evidence.get(item.uid, [])))
                attrs = _alert(item, condition, namespace, reasons, attrs["fired_at"])
            if row["present"] != present or row["attributes"] != attrs:
                conn.execute("UPDATE records SET present = %s, attributes = %s WHERE record_id = %s",
                             (present, Jsonb(attrs), row["record_id"]))
        for item in current.values():
            if item.state != condition:
                continue
            fired_at = started.astimezone(UTC).replace(tzinfo=None).isoformat(timespec="seconds")
            attrs = _alert(item, condition, namespace, evidence[item.uid], fired_at)
            conn.execute("""
                INSERT INTO records (source, record_type, source_id, cluster_id, environment, title,
                                     severity, status, attributes, position)
                VALUES ('kubernetes', 'alert', 'ALR-' || nextval('lab_alert_id'), %s, 'dev', %s,
                        'warning', 'firing', %s, 0)
            """, (cluster, condition, Jsonb(attrs)))
        conn.execute("UPDATE operational_state SET imported_at = %s", (started,))


def _alert(item, condition, namespace, reasons, fired_at):
    summary = f"Pod {item.pod}, container {item.name} reported {condition}."
    if item.image:
        summary += f" Requested image: {item.image}."
    if item.signals:
        summary += " Pull error: " + ", ".join(item.signals) + "."
    if reasons:
        summary += " Pod event reasons: " + ", ".join(reasons) + "."
    return dict(namespace=namespace, pod_uid=item.uid, pod=item.pod, container=item.name,
                replica_set=item.owner, replica_set_uid=item.owner_uid,
                events=reasons, image=item.image, signals=list(item.signals),
                component="container_registry", summary=summary, fired_at=fired_at)
