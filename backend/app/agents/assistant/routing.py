"""Scope questions and follow-ups to operational records and investigations."""
import re

from app.agents.supervisor import run_triage
from app.storage import database as db, history
from . import assessments, guidance
from .schemas import State

TOPICS = {
    "cve": r"cve|vulnerab|security|advisory",
    "incident": r"incident|ticket|\binc\d",
    "change": r"change|rollout|\bchg\d",
    "triage": r"triage|cause|why|attention|investigat|next step|recommend",
    "alert": r"alert|firing|acknowledged|\balr-\d",
    "cluster": r"health|cluster|node|status|overview|summary",
}
COLLECTIONS = {"cluster": "clusters", "incident": "incidents", "alert": "alerts", "change": "changes", "cve": "vulnerabilities"}
ID_KEYS = {"cluster": "cluster_id", "incident": "incident_number", "alert": "alert_id", "change": "change_id", "triage": "id", "cve": "advisory_id"}
CLUSTER_NAME = re.compile(r"\b(?:aks|eks|gke|ocp|kind)-(?:dev|test|prod)\d+\b")


def detect_topic(message):
    if "imagepullbackoff" in message.lower():
        return "triage" if re.search(r"why|cause|triage|resolv|fix|recover|investigat", message, re.I) else "alert"
    return next((kind for kind, pattern in TOPICS.items() if re.search(pattern, message, re.I)), None)


def _history_reply(env, cluster, ids):
    result = {"env": env, "cluster_id": cluster, "stop": True, "sources": []}
    if len(ids) != 1:
        return {**result, "answer": "Specify one alert, incident, change or CVE ID for triage history."}
    records = history.list_records(env, source_id=ids[0], cluster=cluster, include_removed=True)
    records = [r for r in records if r["record_type"] != "cve"]
    if len(records) != 1:
        return {**result, "answer": "Choose one matching record and cluster in this scope."}
    record = records[0]
    runs = history.record_history(record["record_id"], env)["runs"]
    label = record["source_id"]
    kind = "cve" if record["record_type"] == "cve_assessment" else record["record_type"]
    source = {"id": f"{kind}:{record['record_id']}", "label": label,
              "kind": kind, "cluster_id": record["cluster_id"]}
    lines = [f"{label} on {record['cluster_id']} appears in {len(runs)} saved triage runs."]
    for run in runs[:5]:
        lines.append(f"{run['finding']['title']} · {run['recorded_at'].isoformat(timespec='seconds')} · "
                     f"{run['triggered_by']} · {run['role']} · version {run['version']}\n"
                     f"{run['finding']['likely_cause']}")
    return {**result, "cluster_id": record["cluster_id"], "answer": "\n\n".join(lines), "sources": [source],
            "report": {"kind": "history", "label": label, "count": len(runs), "runs": [
                {"id": r["run_id"], "title": r["finding"]["title"], "at": r["recorded_at"].isoformat(timespec="seconds"),
                 "trigger": r["triggered_by"], "role": r["role"], "version": r["version"],
                 "assessment": r["finding"]["likely_cause"]} for r in runs[:5]]},
            "trace": {"route": "history", "records": [source], "runs": [r["run_id"] for r in runs[:5]]}}


def _compare_clusters(request, snapshot, env, cluster):
    """Check current alerts on peers without moving the conversation to a different cluster."""
    alerts = snapshot["alerts"]
    origin = cluster
    names = {a["alertname"].lower(): a["alertname"] for a in alerts}
    known_clusters = {c["cluster_id"] for c in snapshot["clusters"]}
    topic = None
    # Resolve the most recent unambiguous alert from user turns. Prior answers are not evidence.
    turns = [request.message, *(t.content for t in reversed(request.history) if t.role == "user")]
    for text in turns:
        mentioned = set(CLUSTER_NAME.findall(text.lower()))
        if mentioned:
            if len(mentioned) != 1 or not mentioned <= known_clusters or (origin and origin not in mentioned):
                break
            origin = next(iter(mentioned))
        ids = guidance.ALERT.findall(text.upper())
        if ids:
            row = next((a for a in alerts if a["alert_id"] == ids[0]), None)
            if len(ids) == 1 and row and (not origin or origin == row["cluster_id"]):
                topic, origin = row["alertname"], row["cluster_id"]
            break
        matches = {names[word] for word in re.findall(r"\w+", text.lower()) if word in names}
        if guidance.IMAGE.search(text):
            matches.add("ImagePullBackOff")
        if matches:
            if len(matches) == 1:
                topic = matches.pop()
            break
        if not (guidance.FOLLOWUP.search(text) or guidance.ELSEWHERE.search(text)):
            break

    result = {"stop": True, "env": request.env, "cluster_id": origin, "sources": [], "suggestions": []}
    if not topic or not origin:
        return {**result, "answer": "Which alert should I compare? Give me its alert ID or its name and cluster."}

    peers = {c["cluster_id"] for c in snapshot["clusters"]
             if c["cluster_id"] != origin and (env == "all" or c["environment"] == env)}
    matches = [a for a in alerts if a["cluster_id"] in peers and a["alertname"] == topic
               and a["status"] in ("firing", "acknowledged")]
    sources = [{"kind": "alert", "id": f"alert:{a['alert_id']}:{a['cluster_id']}",
                "label": a["alert_id"], "cluster_id": a["cluster_id"]} for a in matches]
    scope = "" if env == "all" else f" {env.upper()}"
    if not peers:
        answer = f"There are no other{scope} clusters to check in this snapshot."
    elif matches:
        affected = ", ".join(sorted({a["cluster_id"] for a in matches}))
        answer = f"Yes. Active {topic} alerts also appear on {affected}. A shared cause is unconfirmed."
    else:
        count = "the other" if len(peers) == 1 else f"the {len(peers)} other"
        noun = "cluster" if len(peers) == 1 else "clusters"
        answer = f"I found no active {topic} alerts on {count}{scope} {noun} in this snapshot."
    trace = {"route": "cluster_comparison", "alertname": topic, "checked_clusters": sorted(peers),
             "environment": env, "records": [dict(s, details=a) for s, a in zip(sources, matches, strict=True)]}
    return {**result, "answer": answer, "sources": sources, "trace": trace}


def select_context(state: State) -> dict:
    request, snapshot = state["request"], state["snapshot"]
    question = request.message.lower()
    cluster = request.cluster_id
    # Explicit requests to perform operations cannot be executed by this assistant.
    if re.search(r"^(please\s+)?(can you\s+|could you\s+)?(delete|restart|patch|apply|deploy|drain|scale|resolve|close|upgrade|execute|run kubectl)\b", question):
        return {"stop": True, "answer": "I am read-only and have not changed anything. I can review cluster health, related incidents, CVEs and triage recommendations before an operator takes action.", "sources": [], "cluster_id": cluster}
    requested_envs = re.findall(r"\b(prod|production|test|dev|development)\b", question)
    aliases = {"production": "prod", "development": "dev"}
    requested_envs = {aliases.get(e, e) for e in requested_envs}
    if request.env != "all" and any(e != request.env for e in requested_envs):
        return {"stop": True, "answer": f"This conversation is scoped to {request.env}. Start a new conversation or choose a cluster to query another environment.", "sources": [], "cluster_id": cluster}
    env = request.env
    if env == "all" and requested_envs:
        if len(requested_envs) > 1:
            return {"stop": True, "answer": "Ask about one environment, or all environments together.", "sources": [], "cluster_id": cluster}
        env = next(iter(requested_envs))
    mentioned = CLUSTER_NAME.findall(question)
    if mentioned:
        if len(set(mentioned)) > 1:
            return {"stop": True, "answer": "Choose one cluster, or ask about all clusters in the selected environment.", "sources": [], "cluster_id": cluster}
        cluster = mentioned[0]
    elif re.search(r"all clusters|entire environment|whole environment", question):
        cluster = None
    comparison = guidance.ELSEWHERE.search(question) and not re.search(r"\b(health|healthy|unhealthy|incidents?|changes?|cves?)\b", question)
    if cluster and cluster not in {c["cluster_id"] for c in snapshot["clusters"] if comparison or env == "all" or c["environment"] == env}:
        return {"stop": True, "answer": f"{cluster} is not in the selected environment. Switch environments or select an available cluster.", "sources": [], "cluster_id": request.cluster_id}
    if comparison:
        return _compare_clusters(request, snapshot, env, cluster)

    record_ids = re.findall(r"\b(?:ALR-\d+|INC\d+|CHG\d+|CVE-\d{4}-\d+)\b", request.message.upper())
    fresh = guidance.FRESH.search(question)
    if db.enabled():
        intent = assessments.intent(question)
        if intent:
            return assessments.answer(assessments.selected(request, env, cluster), intent, env, cluster)
        if fresh and request.focus_run_id and (not record_ids or record_ids == [request.focus_id]):
            selected = assessments.selected(request, env, cluster)
            qualifier = "" if record_ids else question[fresh.end():]
            blocker = assessments.fresh_blocker(selected, request.focus_id, qualifier)
            if blocker:
                return {"stop": True, "env": env, "cluster_id": cluster, "sources": [], "answer": blocker}
            record_ids = [request.focus_id]
    # Short follow-ups may refer to a pinned record. Recheck its identity against
    # today's scoped snapshot. Never use a saved answer as operational evidence.
    focus_topic = None
    if (not record_ids and request.focus_id and cluster and cluster == request.cluster_id
            and re.search(r"\b(this|it|that|these|its|why|resolve|fix|recover|next steps?)\b", question)
            and not re.search(r"\b(all|other|related|across)\b", question)):
        for kind in ("alert", "incident", "change", "cve"):
            if any(row[ID_KEYS[kind]] == request.focus_id and row["cluster_id"] == cluster
                   and (env == "all" or row["environment"] == env) for row in snapshot[COLLECTIONS[kind]]):
                focus_topic = kind
                break
        if not focus_topic:
            return {"stop": True, "answer": "The selected record is no longer in this snapshot.",
                    "sources": [], "cluster_id": cluster, "env": env}
        if detect_topic(question) in (None, focus_topic, "triage") or "its status" in question:
            record_ids = [request.focus_id]
        else:
            focus_topic = None
    if db.enabled() and "history" in question and (record_ids or "triage" in question):
        return _history_reply(env, cluster, record_ids)
    if db.enabled():
        # Both cited guidance and general triage must use the chosen run, even
        # when a later dashboard scan has produced a different recommendation.
        if (request.focus_run_id and cluster and cluster == request.cluster_id and not fresh
                and record_ids == [request.focus_id] and request.focus_id.startswith("ALR-")
                and (detect_topic(question) == "triage" or guidance.FOLLOWUP.search(question))):
            saved = assessments.selected(request, env, cluster)
            if not saved:
                return {"stop": True, "answer": "The selected run does not match this record and cluster.",
                        "sources": [], "cluster_id": cluster, "env": env}
            if saved["status"] != "Recommendation ready":
                return {"stop": True, "answer": "Evidence changed after this investigation. Check the current alert before relying on its recommendations.",
                        "sources": [], "cluster_id": cluster, "env": env}
            snapshot["triage"] = {"engine": saved["engine"], "findings": [
                dict(saved["finding"], run_id=saved["run_id"])]}
        investigation = guidance.select(request, snapshot, env, cluster, record_ids)
        if investigation is not None:
            return investigation
    topic = "triage" if fresh else detect_topic(question)
    if focus_topic == "alert" and request.focus_run_id and topic is None and guidance.FOLLOWUP.search(question):
        topic = "triage"
    if focus_topic and not (focus_topic == "alert" and topic == "triage"):
        topic = focus_topic
    if not topic:
        topic = next((detect_topic(m.content) for m in reversed(request.history) if m.role == "user" and detect_topic(m.content)), "cluster")
    if topic == "triage":
        if fresh and db.enabled():
            targets = [a for a in snapshot["alerts"] if a["alert_id"] in record_ids
                       and (env == "all" or a["environment"] == env) and (not cluster or a["cluster_id"] == cluster)]
            if len(record_ids) != 1 or len(targets) != 1:
                return {"stop": True, "env": env, "cluster_id": cluster, "sources": [],
                        "answer": "Specify one active alert ID in this scope to run fresh triage."}
            snapshot["triage"] = run_triage(env, trigger="assistant", target=targets[0]["record_id"])
        elif "triage" not in snapshot:
            snapshot["triage"] = snapshot["get_triage"]()
        rows = snapshot["triage"]["findings"]
    else:
        rows = snapshot[COLLECTIONS[topic]]
    rows = [r for r in rows if (env == "all" or r["environment"] == env) and (not cluster or r["cluster_id"] == cluster)]
    if "imagepullbackoff" in question:
        rows = [r for r in rows if r.get("alertname") == "ImagePullBackOff" or
                "ImagePullBackOff" in r.get("alert_names", [])]
    if record_ids:
        if topic == "triage":
            rows = [r for r in rows if set(r["alert_ids"]).intersection(record_ids)]
        else:
            rows = [r for r in rows if str(r[ID_KEYS[topic]]).upper() in record_ids]
        matches = {r["cluster_id"] for r in rows}
        if not cluster and len(matches) == 1:
            cluster = next(iter(matches))
    if topic == "incident":
        if not re.search(r"resolved|closed|all incidents", question):
            rows = [r for r in rows if r["state"] not in ("Resolved", "Closed")]
        rows = sorted(rows, key=lambda r: (r["priority"], r["opened_at"]))
    if topic == "alert":
        status = "acknowledged" if "acknowledged" in question else "firing" if "firing" in question else None
        if status:
            rows = [r for r in rows if r["status"] == status]
    severity = re.search(r"\b(critical|warning|info|high|medium|low)\b", question)
    if severity and topic in ("alert", "cve", "triage"):
        rows = [r for r in rows if r["severity"] == severity[1]]
    sources = [{"id": f"{topic}:{r[ID_KEYS[topic]]}:{r['cluster_id']}", "kind": topic,
                "label": r[ID_KEYS[topic]], "cluster_id": r["cluster_id"],
                **({"run_id": r["run_id"], "triggered_now": bool(fresh)} if topic == "triage" and r.get("run_id") else {}),
                **({"url": r["source_url"]} if topic == "cve" else {})} for r in rows[:12]]
    return {"env": env, "topic": topic, "cluster_id": cluster, "records": rows, "sources": sources, "stop": False}
