"""Generate findings from scoped runbooks, operational evidence and playbooks."""
import logging

from app import rag
from app.llm import providers
from app.storage import database as db
from .correlation import score, severity
from .investigation import AGENT, investigate
from .playbooks import GENERIC, PLAYBOOKS
from .prompts import triage_prompt
from .schemas import Findings

LOG = logging.getLogger(__name__)


def _rules_reason(g: dict) -> dict:
    names = {a["alertname"] for a in g["alerts"]}
    pb = next((p for p in PLAYBOOKS if p["match_any"] & names), None)
    # Prefer the first matching playbook in catalog order, but let a specific root cause win over operator noise
    specific = [p for p in PLAYBOOKS if p["match_any"] & names and "ClusterOperatorDegraded" not in p["match_any"]]
    pb = specific[0] if specific else pb or GENERIC
    namespaces = sorted({a["namespace"] for a in g["alerts"]})
    impact = f"{len(g['alerts'])} active alerts across {len(namespaces)} namespaces on {g['cluster_id']}."
    if g["related_incidents"]:
        impact += " Linked incident: " + ", ".join(i["incident_number"] for i in g["related_incidents"]) + "."
    title, cause = pb["title"], pb["cause"]
    if "ImagePullBackOff" in names and len(namespaces) == 1:
        title = f"Image pull failure in {namespaces[0]}"
        cause = ("Kubernetes could not pull the container image. Check the image name, registry "
                 "connectivity and pull permissions. The waiting state alone cannot identify the cause.")
        if len(g["alerts"]) == 1:
            impact = g["alerts"][0]["summary"]
    if "ImagePullBackOff" in names and any("unauthorized" in a["summary"].lower() for a in g["alerts"]):
        cause = ("The registry rejected an image pull. Verify the pull identity and repository "
                 "permissions before attributing the failure to a credential rotation.")
    if g["related_changes"]:
        c = g["related_changes"][0]
        cause += f" A recent change may be related: {c['change_id']} ({c['short_description']})."
    steps = [p["excerpt"] for p in g.get("knowledge", [])] or pb["steps"]
    return {"title": title, "likely_cause": cause, "impact": impact, "steps": steps,
            "confidence": "medium" if pb is not GENERIC else "low"}


def _llm_reason(groups: list[dict], provider: providers.Provider) -> list[dict] | None:
    try:
        prompt = triage_prompt(groups)
        res = provider.generate(Findings, prompt, purpose="triage")
        return [f.model_dump() for f in res.findings]
    except Exception:
        LOG.warning("Triage model unavailable or response invalid. Using rules.")
        return None


def _sample_analysis(groups):
    for group in groups:
        if db.enabled() and group["alerts"][0]["alertname"] == "ImagePullBackOff":
            symptoms = " ".join(dict.fromkeys(a["summary"] for a in group["alerts"]))
            passages, mode = rag.image_passages("diagnosis recovery", symptoms, group["cluster_id"],
                                                group["environment"], kind="runbook")
            if passages:
                group["knowledge"] = [{k: p[k] for k in ("chunk_id", "document", "section", "excerpt")}
                                      for p in passages[:2]]
                group["retrieval"] = mode
    provider = providers.current() if groups else None
    llm_out = _llm_reason(groups, provider) if provider else None
    return provider, {f["index"]: f for f in (llm_out or [])}


def _generate(groups):
    lab = db.lab_enabled()
    provider, llm_by_idx = (None, {}) if lab else _sample_analysis(groups)
    findings = []
    for i, g in enumerate(groups):
        r = investigate(g) if lab else llm_by_idx.get(i) or _rules_reason(g)
        findings.append({
            "agent": AGENT,
            "id": f"F-{g['cluster_id']}-{g['alerts'][0]['alert_id']}",
            "engine": provider.engine if i in llm_by_idx else "rules",
            "model": provider.model if i in llm_by_idx else None,
            "knowledge": r.get("knowledge", g.get("knowledge", [])),
            "retrieval": r.get("retrieval", g.get("retrieval")),
            "cluster_id": g["cluster_id"], "environment": g["environment"],
            "severity": severity(g), "score": score(g),
            "title": r["title"], "likely_cause": r["likely_cause"], "impact": r["impact"],
            "steps": r["steps"], "confidence": r["confidence"],
            "alert_ids": [a["alert_id"] for a in g["alerts"]],
            "alert_names": sorted({a["alertname"] for a in g["alerts"]}),
            "incident_numbers": [x["incident_number"] for x in g["related_incidents"]],
            "related_changes": [{"change_id": c["change_id"], "short_description": c["short_description"],
                                 "planned_start": c["planned_start"]} for c in g["related_changes"]],
            "first_fired": g["first_fired"],
            **({k: r[k] for k in ("planner", "needs_review", "investigation_steps", "diagnostic_signals")}
               if lab else {}),
        })
    return findings


def assess(groups: list[dict]) -> list[dict]:
    """Analyze only assigned groups. The supervisor manages identity and persistence."""
    return _generate(groups) if groups else []
