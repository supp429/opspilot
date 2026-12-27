from app.core.config import Environment
from app.storage import records as data
from app.storage.fields import to_records


def changes(env: Environment = "all"):
    return to_records(data.for_env(data.changes(), env).head(30))
