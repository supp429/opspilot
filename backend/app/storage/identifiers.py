"""Upgrade an existing store without importing data or generating triage runs."""
from uuid import UUID

from app.core.config import SQL_DIR
from . import database as db


def install(conn):
    # Avoid taking DDL locks during normal imports, including concurrent triage.
    if conn.execute("SELECT to_regclass('records_uid') AS name").fetchone()["name"]:
        return
    conn.execute((SQL_DIR / "public_ids.sql").read_text())


def record_key(conn, value):
    if isinstance(value, UUID):
        row = conn.execute("SELECT record_id FROM records WHERE record_uid=%s", (value,)).fetchone()
        return row["record_id"] if row else None
    return value


def run_key(conn, value):
    if isinstance(value, UUID):
        row = conn.execute("SELECT run_id FROM triage_runs WHERE run_uid=%s", (value,)).fetchone()
        return row["run_id"] if row else None
    return value


if __name__ == "__main__":
    with db.connect() as connection:
        install(connection)
