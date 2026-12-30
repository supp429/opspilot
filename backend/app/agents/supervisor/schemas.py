"""The supervisor carries a single scoped snapshot between graph nodes."""
from typing import TypedDict


class State(TypedDict, total=False):
    env: str
    revision: str
    trigger: str
    as_of: str
    target: int | None
    review: dict | None
    alerts: list[dict]
    incidents: list[dict]
    changes: list[dict]
    groups: list[dict]
    findings: list[dict]
    noise: dict
    engine: str
