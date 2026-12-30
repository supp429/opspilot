"""Questions about the saved assessment selected in the investigation workspace."""
from datetime import UTC
import re

from app.storage import activity, remediation


def intent(question):
    text = re.sub(r"^(?:(?:can|could) you )?(?:please )?", "", question).rstrip("?.! ")
    if re.fullmatch(r"compare (?:the )?(?:last|latest|most recent) (?:two|2) (?:triage )?(?:assessments|runs|findings)", text):
        return "latest"
    if re.fullmatch(r"what(?:'s| has)? changed since (?:the )?(?:previous|last) (?:triage )?(?:assessment|run|triage|finding)", text):
        return "previous"
    if re.fullmatch(r"(?:why (?:did|has) (?:the )?(?:investigation )?supervisor (?:request|requested|ask for|require) (?:a )?human review"
                    r"|why (?:is|was) human review (?:needed|required|requested)"
                    r"|what did (?:the )?supervisor do)", text):
        return "supervisor"


def selected(request, env, cluster):
    if not request.focus_run_id or not cluster or cluster != request.cluster_id:
        return None
    run = activity.investigation(request.focus_run_id, env)
    if (run and run["finding"]["cluster_id"] == cluster
            and request.focus_id in run["finding"]["alert_ids"]):
        return run


def fresh_blocker(run, alert_id, qualifier):
    if not run:
        return "The selected assessment does not match this record and cluster."
    if not re.fullmatch(r"(?: (?:for|on) (?:it|this|(?:this|the current|the selected) (?:investigation|case|alert|issue)))?"
                        r"(?:,? please)?[.!? ]*", qualifier):
        return "Say “Run fresh triage” for this investigation or specify one active alert ID."
    if run["versions"][0]["run_id"] != run["run_id"]:
        return "A newer assessment is available. Open the latest assessment before running fresh triage."
    if run["live"]:
        change = remediation.describe(run["run_id"])
        if change and change["state"] in ("pending", "executing", "verifying", "unverified", "verified"):
            return "This assessment already has a pending or applied change. Check its status in the investigation."
    if not any(e["role"] == "subject" and e["snapshot"]["source_id"] == alert_id
               and e["present"] and e["current_status"] in ("firing", "acknowledged") for e in run["evidence"]):
        return "The selected alert is no longer active. Check the latest records before running triage."


def _supervision(finding):
    review = finding.get("supervision")
    if not review:
        return "This assessment has no saved supervisor decision."
    lines = ["The supervisor requested human review." if review["outcome"] == "review"
             else "The supervisor completed triage without requesting human review."]
    if review.get("reason"):
        lines.append(f"Reason for additional checks · {review['reason']}.")
    lines.extend(step["detail"] for step in review["checks"] if step.get("detail"))
    if review.get("reason") == "Specialist requested human review":
        lines.append(finding["likely_cause"])
    if review.get("summary"):
        lines.append(review["summary"])
    return " ".join(lines)


def _compare(older, newer):
    before, after = older["finding"], newer["finding"]
    lines = []
    if before["likely_cause"] != after["likely_cause"]:
        lines.extend([f"Earlier assessment · {before['likely_cause']}", f"Later assessment · {after['likely_cause']}"])
    for field in ("severity", "confidence"):
        if before[field] != after[field]:
            lines.append(f"{field.capitalize()} changed from {before[field]} to {after[field]}.")
    if bool(before.get("needs_review")) != bool(after.get("needs_review")):
        lines.append("The later assessment requested human review." if after.get("needs_review")
                     else "The later assessment no longer requested human review.")
    if before["steps"] != after["steps"]:
        lines.append("The recommended next steps changed.")

    def evidence(run):
        return {e["snapshot"]["source_id"]: (e["role"], e["version"]) for e in run["evidence"]}

    old, new = evidence(older), evidence(newer)
    for label, ids in (("Added", new.keys() - old.keys()), ("Removed", old.keys() - new.keys()),
                       ("Updated", {key for key in old.keys() & new.keys() if old[key] != new[key]})):
        if ids:
            lines.append(f"{label} evidence · " + ", ".join(sorted(ids)) + ".")
    if not lines:
        return "No change in the finding, severity, confidence, review decision, recommended steps or linked record versions."
    if before["likely_cause"] == after["likely_cause"]:
        lines.insert(0, "The likely cause stayed the same.")
    return "\n".join(lines)


def answer(run, mode, env, cluster):
    """Compare the selected revision with its predecessor, or the newest pair if explicitly requested."""
    result = dict(stop=True, env=env, cluster_id=cluster, sources=[], suggestions=[])
    if not run:
        return dict(result, answer="Open the matching investigation and select an assessment to ask about its history.")
    if mode == "supervisor":
        route = "supervisor_review"
        runs = [("Assessment", run)]
        text = _supervision(run["finding"])
    else:
        route = "assessment_comparison"
        versions = run["versions"]
        index = 0 if mode == "latest" else next(i for i, v in enumerate(versions) if v["run_id"] == run["run_id"])
        if index + 1 == len(versions):
            return dict(result, answer="There is no earlier assessment to compare with this one.")
        runs = []
        for label, version in zip(("Earlier", "Later"), (versions[index + 1], versions[index]), strict=True):
            item = run if version["run_id"] == run["run_id"] else activity.investigation(version["run_id"], env)
            if not item or item["investigation_id"] != run["investigation_id"] or item["finding"]["cluster_id"] != cluster:
                return dict(result, answer="I could not verify both assessments in this investigation.")
            runs.append((label, item))
        text = _compare(runs[0][1], runs[1][1])

    records = []
    for label, item in runs:
        when = item["recorded_at"].astimezone(UTC).strftime("%d %b %Y %H:%M:%S UTC")
        source = dict(kind="triage", id=f"triage:{item['run_id']}:{cluster}", label=f"{label} · {when}",
                      run_id=item["run_id"], cluster_id=cluster)
        result["sources"].append(source)
        finding = item["finding"]
        records.append(dict(source, details={key: finding.get(key) for key in
                            ("likely_cause", "severity", "confidence", "needs_review", "steps", "supervision")},
                            evidence=[(e["snapshot"]["source_id"], e["role"], e["version"]) for e in item["evidence"]]))
    return dict(result, answer=text, trace=dict(route=route, records=records))
