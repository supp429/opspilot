"""Read a consistent snapshot of the local CSV and advisory fixtures."""
import json
from datetime import datetime
from hashlib import sha256

import pandas as pd

from app.core.config import DATA_DIR
from app.core.exceptions import SnapshotChanged
from .fields import COLUMNS, FILES, parse_dates, to_records


def fingerprint(names) -> str:
    digest = sha256()
    for name in names:
        path = DATA_DIR / name
        digest.update(name.encode())
        digest.update(sha256(path.read_bytes()).digest() if path.exists() else b"missing")
    return digest.hexdigest()


def sample_clock():
    path = DATA_DIR / "as_of.txt"
    if path.exists():
        return datetime.strptime(path.read_text().strip(), "%Y-%m-%d %H:%M:%S")
    return None


def read_csv(kind):
    path = DATA_DIR / FILES[kind][0]
    if kind == "cve_assessment" and not path.exists():
        return pd.DataFrame(columns=COLUMNS[kind].split())
    return parse_dates(pd.read_csv(path, keep_default_na=False), kind)


def read_sample():
    names = [name for name, _ in FILES.values()] + ["as_of.txt", "cve_feed_snapshot.json"]
    before = fingerprint(names)
    snapshot = {}
    for kind in FILES:
        frame = read_csv(kind)
        missing = set(COLUMNS[kind].split()) - set(frame.columns)
        if missing:
            raise ValueError(f"Missing columns in {kind}: {sorted(missing)}")
        snapshot[kind] = to_records(frame)
    # The saved feed can include advisories with no cluster assignment.
    feed_path = DATA_DIR / "cve_feed_snapshot.json"
    if feed_path.exists():
        feed = json.loads(feed_path.read_text())
        provenance = {key: feed[key] for key in ("source", "feed_url", "feed_updated_at")}
        snapshot["cve"] = [{**item, **provenance} for item in feed["items"]]
    clock = sample_clock()
    if before != fingerprint(names):
        raise SnapshotChanged("CSV files changed during import. Retry with a complete snapshot.")
    return snapshot, clock
