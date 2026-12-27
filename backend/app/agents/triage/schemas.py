"""LangGraph state and structured model output for triage."""
from typing import TypedDict

from pydantic import BaseModel, Field


class State(TypedDict, total=False):
    env: str
    revision: str
    trigger: str
    as_of: str
    target: int | None
    alerts: list[dict]
    incidents: list[dict]
    changes: list[dict]
    groups: list[dict]
    findings: list[dict]
    noise: dict
    engine: str


class Finding(BaseModel):
    index: int = Field(description="Index of the alert group this finding is about")
    title: str
    likely_cause: str
    impact: str
    steps: list[str] = Field(description="3 to 5 concrete, read-only diagnostic or remediation steps")
    confidence: str = Field(description="low, medium or high")


class Findings(BaseModel):
    findings: list[Finding]
