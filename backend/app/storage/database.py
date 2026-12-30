"""Connection and snapshot access for the OpsPilot PostgreSQL store."""
import os
from contextvars import ContextVar

import psycopg
from dotenv import dotenv_values
from psycopg.rows import dict_row

from app.core.config import ROOT
from app.core.exceptions import StoreUnavailable

LAB_SCHEMA = "opspilot_lab"
live_request = ContextVar("live_request", default=False)


def mixed_fleet():
    return (os.environ.get("OPSPILOT_FLEET_LAB") == "1"
            and os.environ.get("OPSPILOT_K8S_LAB") != "1"
            and os.environ.get("OPSPILOT_STORAGE", "postgres") == "postgres")


def lab_enabled():
    return os.environ.get("OPSPILOT_K8S_LAB") == "1" or live_request.get()


def enabled() -> bool:
    mode = os.environ.get("OPSPILOT_STORAGE", "postgres")
    if lab_enabled() and mode != "postgres":
        raise ValueError("The Kubernetes lab requires PostgreSQL.")
    if mode not in ("postgres", "csv"):
        raise ValueError("OPSPILOT_STORAGE must be postgres or csv")
    return mode == "postgres"


def connection_params():
    """Use the same libpq settings for psycopg and the LangChain vector pool."""
    url = os.environ.get("OPSPILOT_DATABASE_URL")
    params = {}
    if not url:
        local = dotenv_values(ROOT / ".env")
        password = os.environ.get("OPSPILOT_DB_PASSWORD") or local.get("OPSPILOT_DB_PASSWORD")
        if not password:
            raise StoreUnavailable("Set OPSPILOT_DB_PASSWORD or OPSPILOT_DATABASE_URL.")
        params = dict(host="127.0.0.1", port=os.environ.get("OPSPILOT_DB_PORT") or
                      local.get("OPSPILOT_DB_PORT", "55432"), dbname="opspilot",
                      user="opspilot", password=password)
    return psycopg.conninfo.conninfo_to_dict(url or "", **params, connect_timeout=4)


def connect():
    params = connection_params()
    if lab_enabled():
        # No public fallback, even before the lab schema has been initialized.
        params["options"] = f"-csearch_path={LAB_SCHEMA}"
    return psycopg.connect(**params, row_factory=dict_row)


def knowledge_connect():
    """Share reviewed runbooks without exposing sample operations to lab triage."""
    if not lab_enabled():
        return connect()
    return psycopg.connect(**connection_params(), row_factory=dict_row)


def state(conn, *, lock=False):
    query = "SELECT revision, sample_time, imported_at FROM operational_state"
    result = conn.execute(query + (" FOR SHARE" if lock else "")).fetchone()
    if not result or result["imported_at"] is None:
        raise StoreUnavailable("Import the operational snapshot first.")
    return result


def read_rows(kind):
    with connect() as conn:
        rows = conn.execute("""
            SELECT r.record_id, r.record_uid::text, r.version AS record_version, r.source_id, r.cluster_id,
                   r.environment, r.title, r.severity, r.status, r.attributes,
                   a.attributes AS advisory, a.title AS advisory_title, a.severity AS advisory_severity
              FROM records r LEFT JOIN records a ON a.record_id = r.advisory_record_id
             WHERE r.record_type = %s AND r.present
             ORDER BY r.position, r.record_id
        """, (kind,)).fetchall()
    return rows
