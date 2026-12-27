"""Build the model request from the correlated evidence."""
import json


def triage_prompt(groups):
    slim = [
        {"index": i, "cluster": g["cluster_id"], "env": g["environment"],
         "runbook_passages": g.get("knowledge", []),
         "alerts": [{k: a[k] for k in ("alertname", "severity", "namespace", "summary", "fired_at")} for a in g["alerts"]],
         "incidents": [{k: x[k] for k in ("incident_number", "priority", "short_description")} for x in g["related_incidents"]],
         "changes": [{k: x[k] for k in ("change_id", "short_description", "planned_start")} for x in g["related_changes"]]}
        for i, g in enumerate(groups)
    ]
    return (
        "You are a platform SRE for enterprise OpenShift and Kubernetes. For each alert group below, "
        "name the most likely shared root cause, the business impact, and next steps. "
        "Use only the evidence given; say low confidence when unsure. Do not invent metrics.\n\n"
        + json.dumps(slim, indent=1)
    )
