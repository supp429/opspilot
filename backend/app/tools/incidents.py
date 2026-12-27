from app.core.config import Environment
from app.storage import records as data
from app.storage.fields import to_records


def incidents(env: Environment = "all", include_closed: bool = False):
    df = data.for_env(data.incidents(), env)
    if not include_closed:
        df = df[~df["state"].isin(["Resolved", "Closed"])]
    return to_records(df.sort_values(["priority", "opened_at"]))
