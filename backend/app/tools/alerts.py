from app.core.config import Environment
from app.storage import records as data
from app.storage.fields import to_records


def alerts(env: Environment = "all", cluster: str | None = None, severity: str | None = None):
    df = data.for_env(data.alerts(), env)
    df = df[df["status"].isin(["firing", "acknowledged"])]
    if cluster:
        df = df[df["cluster_id"] == cluster]
    if severity:
        df = df[df["severity"] == severity]
    return to_records(df.sort_values("fired_at", ascending=False))
