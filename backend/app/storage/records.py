"""Read the same operational record shapes from PostgreSQL or CSV fixtures."""
from datetime import datetime, UTC

import pandas as pd

from . import database as db, sample_data
from .fields import COLUMNS, IDS, STATUSES, TITLES, parse_dates


def triage_revision() -> str:
    if db.enabled():
        with db.connect() as conn:
            return str(db.state(conn)["revision"])
    return sample_data.fingerprint(("alerts.csv", "incidents.csv", "changes.csv", "as_of.txt"))


def as_of() -> datetime:
    if db.enabled():
        with db.connect() as conn:
            snapshot = db.state(conn)
            if db.lab_enabled():
                return snapshot["imported_at"].astimezone(UTC).replace(tzinfo=None)
            return snapshot["sample_time"] or datetime.now()
    return sample_data.sample_clock() or datetime.now()


def _unpack(kind, row):
    item = row["attributes"]
    item.update(record_id=row["record_id"], record_uid=row["record_uid"], record_version=row["record_version"],
                cluster_id=row["cluster_id"])
    item[IDS[kind]] = row["source_id"]
    if kind != "node":
        item["environment"] = row["environment"]
    if kind in TITLES:
        item[TITLES[kind]] = row["title"]
    if kind in STATUSES:
        item[STATUSES[kind]] = row["status"]
    if row["severity"] is not None:
        item["severity"] = row["severity"]
    if kind == "cve_assessment":
        item.update(row["advisory"], title=row["advisory_title"], severity=row["advisory_severity"])
    return item


def _load(kind):
    if not db.enabled():
        return sample_data.read_csv(kind)
    rows = [_unpack(kind, row) for row in db.read_rows(kind)]
    frame = pd.DataFrame(rows) if rows else pd.DataFrame(columns=COLUMNS[kind].split())
    return parse_dates(frame, kind)


def clusters():
    return _load("cluster")


def nodes():
    return _load("node")


def alerts():
    return _load("alert")


def incidents():
    return _load("incident")


def changes():
    return _load("change")


def vulnerabilities():
    return _load("cve_assessment")


def for_env(df: pd.DataFrame, env: str | None) -> pd.DataFrame:
    if not env or env == "all":
        return df
    return df[df["environment"] == env]
