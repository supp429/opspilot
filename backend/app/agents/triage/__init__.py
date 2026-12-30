"""Compatibility entry point for callers using the original triage API."""
from app.agents.k8s_triage_agent import run_triage

__all__ = ["run_triage"]
