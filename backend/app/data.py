"""CSV data layer. Swap this module for live MCP / ServiceNow calls in later phases."""
import os
from hashlib import sha256
from datetime import datetime
from pathlib import Path

import pandas as pd

DATA_DIR = Path(os.environ.get("SRE_DATA_DIR", Path(__file__).resolve().parents[2] / "data"))
ENVS = ["prod", "test", "dev"]


def triage_revision() -> str:
    """Fingerprint every file used by triage, including the optional sample clock."""
    digest = sha256()
    for name in ("alerts.csv", "incidents.csv", "changes.csv", "as_of.txt"):
        path = DATA_DIR / name
        content = path.read_bytes() if name != "as_of.txt" or path.exists() else b"live-clock"
        digest.update(name.encode())
        digest.update(sha256(content).digest())
    return digest.hexdigest()


def as_of() -> datetime:
    f = DATA_DIR / "as_of.txt"
    if f.exists():
        return datetime.strptime(f.read_text().strip(), "%Y-%m-%d %H:%M:%S")
    return datetime.now()


def _load(name: str, dates: list[str] | None = None) -> pd.DataFrame:
    df = pd.read_csv(DATA_DIR / name, keep_default_na=False)
    for c in dates or []:
        df[c] = pd.to_datetime(df[c])
    return df


def clusters() -> pd.DataFrame:
    return _load("clusters.csv")


def nodes() -> pd.DataFrame:
    return _load("nodes.csv")


def alerts() -> pd.DataFrame:
    return _load("alerts.csv", ["fired_at"])


def incidents() -> pd.DataFrame:
    return _load("incidents.csv", ["opened_at", "updated_at"])


def changes() -> pd.DataFrame:
    return _load("changes.csv", ["planned_start", "planned_end"])


def vulnerabilities() -> pd.DataFrame:
    """Public CVE snapshot with simulated cluster matches, not confirmed exposure."""
    if not (DATA_DIR / "vulnerabilities.csv").exists():
        # Older/custom datasets can still use the dashboard without CVE examples.
        return pd.DataFrame(columns=["advisory_id", "environment", "cluster_id", "severity"])
    return _load("vulnerabilities.csv", ["updated_at"])


def for_env(df: pd.DataFrame, env: str | None) -> pd.DataFrame:
    if not env or env == "all":
        return df
    return df[df["environment"] == env]


def records(df: pd.DataFrame) -> list[dict]:
    out = df.copy()
    for c in out.columns:
        if str(out[c].dtype).startswith("datetime"):
            out[c] = out[c].dt.strftime("%Y-%m-%dT%H:%M:%S")
    return out.to_dict(orient="records")
