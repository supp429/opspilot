"""Scoped ImagePullBackOff investigations and cited, read-only guidance."""
import logging
import re

from app import rag
from app.agents.supervisor import run_triage
from app.llm import providers
from . import investigation
from .prompts import guidance_prompt
from .schemas import CaseComparison, CitedAnswer

IMAGE = re.compile(r"image\s*pull\s*back\s*off|errimagepull|image pull|pull(?:ing)? images|registry (?:access|credentials?)", re.I)
FOLLOWUP = re.compile(r"\b(why|cause|causing|before|similar|again|earlier|fix|resolve|resolution|recover|recovery|next|runbook|verify|confirm|triage|this failure|this issue)\b", re.I)
FRESH = re.compile(r"^(?:(?:can|could) you )?(?:please )?"
                   r"(?:run (?:a )?(?:fresh )?triage|retriage|re-run triage|investigate (?:this|it) again)\b", re.I)
ALERT = re.compile(r"\bALR-\d+\b", re.I)
ELSEWHERE = re.compile(
    r"\b(?:(?:other|another)\s+(?:(?:prod(?:uction)?|test|dev(?:elopment)?)\s+)?clusters?"
    r"|anywhere else|elsewhere|rest of (?:the |our )?fleet)\b", re.I)
LOG = logging.getLogger(__name__)


def select(request, snapshot, env, cluster, ids):
    """Resolve references from the latest user topic. Never replay a past instruction."""
    question = request.message
    if any(not ALERT.fullmatch(i) for i in ids) or len(ids) > 1:
        return None
    if (re.search(r"\b(history|cve|health|incidents?|changes?)\b", question, re.I)
            and not IMAGE.search(question) and not re.search(r"similar incidents?", question, re.I)):
        return None
    if re.search(r"^(list|show|which|how many)\b", question, re.I) and not FOLLOWUP.search(question):
        return None
    scoped = [a for a in snapshot["alerts"] if (env == "all" or a["environment"] == env)
              and (not cluster or a["cluster_id"] == cluster)]
    candidates = [a for a in scoped if a["alertname"] == "ImagePullBackOff"]
    fresh = bool(FRESH.search(question))
    explicit = bool(IMAGE.search(question))
    focus = ids[0] if ids else None
    if not explicit and not focus and (FOLLOWUP.search(question) or fresh):
        for turn in reversed(request.history):
            if turn.role != "user":
                continue
            found = ALERT.search(turn.content)
            if found or IMAGE.search(turn.content):
                focus = found[0].upper() if found else None
                explicit = True
                break
            if not (FOLLOWUP.search(turn.content) or ELSEWHERE.search(turn.content)):
                break
        if cluster and candidates and request.history and re.search(r"this (failure|issue)|resolve (it|this)", question, re.I):
            previous = next((t for t in reversed(request.history) if t.role == "user"), None)
            if previous and re.search(r"what(?:'s| is) happening", previous.content, re.I):
                explicit = True
    if not explicit and not focus and cluster and candidates and re.search(r"what(?:'s| is) happening", question, re.I):
        explicit = True
    if focus:
        matches = [a for a in candidates if a["alert_id"] == focus]
        if not matches or not (explicit or fresh or FOLLOWUP.search(question)):
            return None
        cluster = matches[0]["cluster_id"]
        candidates = [a for a in candidates if a["cluster_id"] == cluster]
    elif not explicit:
        return None
    general = not focus and not fresh and not cluster and re.search(r"what (is|does) image|runbook|explain", question, re.I)
    if general:
        candidates = []
    clusters = {a["cluster_id"] for a in candidates}
    if len(clusters) > 1 or (fresh and not candidates):
        return {"stop": True, "env": env, "cluster_id": cluster, "sources": [],
                "answer": "Choose a cluster with an active ImagePullBackOff alert or specify its alert ID."}
    if candidates:
        cluster = candidates[0]["cluster_id"]
    target = next((a for a in candidates if a["alert_id"] == focus), None)
    if not target and candidates:
        target = next((a for a in candidates if a["status"] == "firing"), candidates[0])
    finding = None
    if target:
        triage = (run_triage(target["environment"], trigger="assistant", target=target["record_id"])
                  if fresh else snapshot.get("triage") or snapshot["get_triage"]())
        finding = next((f for f in triage["findings"] if target["alert_id"] in f["alert_ids"]), None)
        if finding:
            candidates = [a for a in candidates if a["alert_id"] in finding["alert_ids"]]
        else:
            candidates = [target]
    return {"stop": False, "env": env, "cluster_id": cluster, "topic": "guidance",
            "records": candidates, "finding": finding, "focus": target, "fresh": fresh}


def _operational(state):
    finding = state.get("finding")
    cluster = state["cluster_id"]
    evidence = []

    def lookup(collection, key, label):
        return next((r for r in state["snapshot"][collection]
                     if r["cluster_id"] == cluster and r[key] == label), None)

    if state["records"]:
        evidence.append({"kind": "alert", "label": "ImagePullBackOff", "records": [
            {k: a[k] for k in ("alert_id", "namespace", "summary", "status", "severity", "fired_at")}
            for a in sorted(state["records"], key=lambda a: (a["fired_at"], a["alert_id"]))]})
    if finding:
        for number in finding["incident_numbers"]:
            row = lookup("incidents", "incident_number", number)
            if row:
                evidence.append({"kind": "incident", "label": number, "incident": {
                    k: row[k] for k in ("priority", "short_description", "state", "opened_at")}})
        for change in finding["related_changes"]:
            row = lookup("changes", "change_id", change["change_id"])
            details = {k: row[k] for k in ("change_id", "short_description", "planned_start", "planned_end", "state")} if row else change
            evidence.append({"kind": "change", "label": change["change_id"], "change": details})
        if finding.get("run_id"):
            evidence.append({"kind": "triage", "label": "Triage assessment", "run_id": finding["run_id"],
                             "triggered_now": state["fresh"], "confidence": finding["confidence"],
                             "investigation_steps": finding.get("investigation_steps", []),
                             "supervisor_summary": finding.get("supervision", {}).get("summary"),
                             "needs_review": bool(finding.get("needs_review")),
                             "finding": {k: finding[k] for k in ("likely_cause", "impact", "steps")}})
    return [dict(e, cluster_id=cluster, id=f"{e['kind']}:{e.get('run_id', e['label'])}:{cluster}") for e in evidence]


def _gpt(question, references, provider, mode):
    prompt = guidance_prompt(question, references, mode)
    if mode == "comparison":
        result = provider.generate(CaseComparison, prompt)
        output = investigation.comparison(references, result.assessment)
    else:
        output = provider.generate(CitedAnswer, prompt)
    return investigation.validate(output, references, mode)


def answer(state):
    question = state["request"].message
    cluster = state["cluster_id"]
    environment = next((c["environment"] for c in state["snapshot"]["clusters"]
                        if c["cluster_id"] == cluster), state["env"])
    symptoms = " ".join(dict.fromkeys(a["summary"] for a in state["records"]))
    past = re.search(r"before|similar|past|previous|earlier|historical", question, re.I)
    query = question
    finding = state.get("finding") or {}
    for signal in finding.get("diagnostic_signals", []):
        if signal not in symptoms:
            symptoms += " " + signal
    if past:
        query += " resolved incident resolution"
    verify = re.search(r"\b(?:verify|verification|confirm (?:recovery|the fix))\b", question, re.I)
    recovery = verify or re.search(r"resolve|fix|recover|next", question, re.I)
    if recovery:
        query += " recovery successful pull"
    mode = ("investigation" if state["fresh"] else "comparison" if past else "recovery" if recovery else
            "investigation" if state["records"] else "guide")
    kind = {"comparison": "case", "guide": "runbook", "recovery": "runbook"}.get(mode)
    search = {}
    purpose = {"comparison": "case", "investigation": "diagnosis",
               "guide": "overview", "recovery": "verification" if verify else "recovery"}[mode]
    passages, retrieval = rag.image_passages(query, symptoms, cluster, environment, kind=kind,
                                            purpose=purpose, trace=search)
    operational = _operational(state)
    if mode == "comparison":
        operational = [ref for ref in operational if ref["kind"] == "alert"]
    documents = [{"kind": "knowledge", "type": p["kind"], "label": p["title"], "section": p["section"],
                  "id": "knowledge:" + p["chunk_id"], "document": p["document"],
                  "excerpt": p["excerpt"], "platform": p["platform"], "environment": p["environment"],
                  "category": p["category"], "section_type": p["section_type"],
                  "alert_name": p["alert_name"], "component": p["component"]}
                 for p in passages]
    references = operational + documents
    trace = {"route": "guidance", "records": operational, "passages": documents,
             "search": {**search, "mode": retrieval}}
    engine = "retrieval" if documents else "rules"
    provider = providers.current()
    model = None
    output = None
    if provider and provider.name != "anthropic" and documents and (mode != "comparison" or operational):
        try:
            output = _gpt(question, references, provider, mode)
            engine, model = provider.engine, provider.model
        except Exception:
            LOG.warning("GPT response unavailable or citations invalid. Using retrieved passages.")
            trace["fallback"] = True
    if output is None:
        output = investigation.local(references, mode, purpose=purpose)
    result = investigation.present(output, references, mode, cluster, environment)
    suggestions = []
    if mode != "recovery":
        suggestions.append("How can we resolve this?")
    if mode != "comparison":
        suggestions.append("Have we seen this before?")
    if state.get("focus"):
        suggestions.append("Run fresh triage for " + state["focus"]["alert_id"])
    return {**result, "engine": engine, "model": model, "retrieval": retrieval,
            "suggestions": suggestions, "trace": trace}
