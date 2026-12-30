"""Import all sample CSVs into PostgreSQL. Run with python -m app.ingest."""

from psycopg.types.json import Jsonb

from app.core.config import ENVS, SQL_DIR
from . import database as db, fields, identifiers, sample_data

SCHEMA = SQL_DIR / "schema.sql"

UPSERT = """
    INSERT INTO records AS r
        (source, record_type, source_id, cluster_id, environment, title, severity, status,
         attributes, position, advisory_record_id)
    VALUES ('sample', %(kind)s, %(source_id)s, %(cluster_id)s, %(environment)s, %(title)s,
            %(severity)s, %(status)s, %(attributes)s, %(position)s, %(advisory_record_id)s)
    ON CONFLICT (source, record_type, source_id, cluster_id) DO UPDATE SET
        (environment, title, severity, status, attributes, position, advisory_record_id, present) =
        (excluded.environment, excluded.title, excluded.severity, excluded.status, excluded.attributes,
         excluded.position, excluded.advisory_record_id, true)
    WHERE (r.environment, r.title, r.severity, r.status, r.attributes, r.position,
           r.advisory_record_id, r.present) IS DISTINCT FROM
          (excluded.environment, excluded.title, excluded.severity, excluded.status, excluded.attributes,
           excluded.position, excluded.advisory_record_id, true)
"""


def _record(kind, row, position, environments):
    attrs = row.copy()
    source_id = attrs.pop(fields.IDS[kind])
    cluster_id = attrs.pop("cluster_id", source_id if kind == "cluster" else None)
    environment = attrs.pop("environment", environments.get(cluster_id))
    if not source_id or (kind != "cve" and (
            not cluster_id or environment not in ENVS or environments.get(cluster_id) != environment)):
        raise ValueError(f"Invalid identity or cluster scope for {kind} {source_id}")
    title = attrs.pop(fields.TITLES[kind]) if kind in fields.TITLES else source_id
    status = attrs.pop(fields.STATUSES[kind]) if kind in fields.STATUSES else None
    return dict(kind=kind, source_id=source_id, cluster_id=cluster_id, environment=environment,
                title=title, status=status, severity=attrs.pop("severity", None),
                attributes=Jsonb(attrs), position=position, advisory_record_id=None)


def _prepare(snapshot):
    environments = {c["cluster_id"]: c["environment"] for c in snapshot["cluster"]}
    if not environments:
        raise ValueError("An import needs at least one cluster")
    advisories = {}
    for row in snapshot.get("cve", []):
        key = row["advisory_id"]
        if key in advisories:
            raise ValueError(f"Duplicate advisory {key}")
        advisories[key] = {field: row[field] for field in fields.ADVISORY_FIELDS}
    for row in snapshot["cve_assessment"]:
        public = {field: row.pop(field) for field in fields.ADVISORY_FIELDS}
        key = row["advisory_id"]
        if advisories.setdefault(key, public) != public:
            raise ValueError(f"Conflicting advisory metadata for {key}")
    snapshot["cve"] = [dict(advisory_id=key, **info) for key, info in advisories.items()]
    result = {}
    for kind, rows in snapshot.items():
        for position, row in enumerate(rows):
            item = _record(kind, row, position, environments)
            key = (kind, item["source_id"], item["cluster_id"])
            if key in result:
                raise ValueError(f"Duplicate record {key}")
            result[key] = item
    return result


def import_sample():
    """Serialize imports, preserve removed records and reject partial input changes."""
    if db.lab_enabled():
        raise ValueError("Unset OPSPILOT_K8S_LAB before importing sample records.")
    with db.connect() as conn:
        conn.execute("SELECT pg_advisory_xact_lock(721002)")
        if conn.execute("SELECT to_regclass('operational_state') AS table_name").fetchone()["table_name"] is None:
            conn.execute(SCHEMA.read_text())
        identifiers.install(conn)
        conn.execute(SCHEMA.with_name("assistant_traces.sql").read_text())
        snapshot, clock = sample_data.read_sample()
        items = _prepare(snapshot)
        conn.execute("SELECT revision FROM operational_state FOR UPDATE")
        existing = conn.execute("""
            SELECT record_id, record_type, source_id, cluster_id FROM records
             WHERE source = 'sample' AND present
        """).fetchall()
        missing = [r["record_id"] for r in existing
                   if (r["record_type"], r["source_id"], r["cluster_id"]) not in items]
        if missing:
            conn.execute("UPDATE records SET present = false WHERE record_id = ANY(%s)", (missing,))
        with conn.cursor() as cursor:
            cursor.executemany(UPSERT, [r for r in items.values() if r["kind"] != "cve_assessment"])
            advisory_ids = {r["source_id"]: r["record_id"] for r in conn.execute("""
                SELECT source_id, record_id FROM records
                 WHERE record_type = 'cve' AND source = 'sample' AND present
            """)}
            assessments = [r for r in items.values() if r["kind"] == "cve_assessment"]
            for item in assessments:
                item["advisory_record_id"] = advisory_ids[item["source_id"]]
            cursor.executemany(UPSERT, assessments)
        conn.execute("""
            UPDATE operational_state SET imported_at = now(), sample_time = %s,
                revision = revision + (sample_time IS DISTINCT FROM %s::timestamp)::int
        """, (clock, clock))
        return {kind: len(rows) for kind, rows in snapshot.items()}


def main():
    counts = import_sample()
    print(f"Imported {sum(counts.values())} records. " + ", ".join(f"{k}={v}" for k, v in counts.items()))


if __name__ == "__main__":
    main()
