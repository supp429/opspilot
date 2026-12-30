"""Collect read-only lab observations before the existing triage workflow."""
import asyncio
from datetime import UTC, datetime

from app.storage import database as db, k8s
from app.tools.kubernetes.client import collect
from app.tools.kubernetes.observations import CLUSTER, CONDITION, NAMESPACE

AGENT = "k8s-monitoring-agent"


def run_k8s_monitoring_agent():
    if not db.lab_enabled() or not db.enabled():
        raise ValueError("Kubernetes lab monitoring is disabled")
    started = datetime.now(UTC)
    try:
        observed, evidence = asyncio.run(collect())
    except Exception:
        # Exceptions from the transport and YAML parser may include raw Kubernetes data.
        raise RuntimeError("Lab MCP read failed. Check the server and lab reader token.") from None
    k8s.publish(CLUSTER, NAMESPACE, CONDITION, observed, evidence, started)
