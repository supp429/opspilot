"""Structured specialist output for sample triage."""
from pydantic import BaseModel, Field


class Finding(BaseModel):
    index: int = Field(description="Index of the alert group this finding is about")
    title: str
    likely_cause: str
    impact: str
    steps: list[str] = Field(description="3 to 5 concrete, read-only diagnostic or remediation steps")
    confidence: str = Field(description="low, medium or high")


class Findings(BaseModel):
    findings: list[Finding]
