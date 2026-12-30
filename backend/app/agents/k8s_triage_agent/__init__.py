"""Keep the public API for callers that previously invoked the specialist directly."""
from app.agents.supervisor import run_triage

__all__ = ["run_triage"]
