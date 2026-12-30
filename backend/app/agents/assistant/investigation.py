"""Build a cited image-pull report. The model supplies prose, never records or event times."""
import re

from app.rag.citations import Citations, Claim, source_kinds
from .schemas import CitedAnswer


def comparison(refs, assessment):
    """Quote the selected resolved case, preserving its original scope and resolution."""
    case = next((n for n, ref in enumerate(refs, 1) if ref.get("type") == "case"
                 and (not assessment or n in assessment.sources)), None)
    if case is None:
        raise ValueError("Missing case citation")
    summary = Claim(text=refs[case - 1]["excerpt"], sources=[case])
    return CitedAnswer(summary=summary, assessment=assessment, steps=[])


def validate(answer, references, mode):
    """Validate references before adding any server-sourced sections."""
    summary_kinds = source_kinds(answer.summary, references)
    cited = set(summary_kinds)
    if answer.assessment:
        cited.update(source_kinds(answer.assessment, references))
    if mode == "investigation" and not answer.assessment:
        raise ValueError("Missing assessment")
    if mode in ("investigation", "recovery") and not answer.steps:
        raise ValueError("Missing next steps")
    if mode == "comparison":
        if summary_kinds != {"knowledge"} or answer.steps or not answer.assessment:
            raise ValueError("Expected a cited historical comparison")
        if re.search(r"\b(?:this|same|current) cluster\b|\b(?:aks|eks|ocp|gke|kind)-(?:prod|test|dev)\d+\b",
                     answer.summary.text + " " + answer.assessment.text, re.I):
            raise ValueError("Historical case does not establish cluster identity")
    if any(r["kind"] == "alert" for r in references) and "alert" not in cited:
        raise ValueError("Missing current observation")
    for step in answer.steps:
        supporting = source_kinds(step, references)
        if "triage" not in supporting and not any(references[n - 1].get("type") == "runbook" for n in step.sources):
            raise ValueError("Unsupported recommendation")
        cited.update(supporting)
    if "knowledge" not in cited:
        raise ValueError("Missing knowledge citation")
    return answer


def local(references, mode, *, purpose=None):
    """Use the same report layout when no hosted answer passes validation."""
    alerts = next((r for r in references if r["kind"] == "alert"), None)
    triage = next((r for r in references if r["kind"] == "triage"), None)
    docs = [r for r in references if r["kind"] == "knowledge"]
    runbooks = [r for r in docs if r["type"] == "runbook"]

    def cite(text, ref):
        return Claim(text=text, sources=[references.index(ref) + 1])

    if alerts:
        symptoms = " ".join(dict.fromkeys(a["summary"] for a in alerts["records"]))
    if mode == "comparison":
        if not docs:
            return None
        current = cite(f"{symptoms}. Verify the cause independently.", alerts) if alerts else None
        return CitedAnswer(summary=cite(docs[0]["excerpt"], docs[0]), assessment=current, steps=[])

    if alerts:
        summary = cite(symptoms, alerts)
    elif docs:
        summary = cite(docs[0]["excerpt"], docs[0])
    else:
        return None

    assessment = None
    steps = []
    if triage and triage.get("investigation_steps") and mode == "investigation":
        assessment = cite(triage["finding"]["likely_cause"], triage)
        steps = [cite(step, triage) for step in triage["finding"]["steps"]]
        if runbooks:
            steps.append(cite(runbooks[0]["excerpt"], runbooks[0]))
    elif runbooks:
        diagnostics = [d for d in runbooks if d.get("section_type") == "diagnosis"]
        recovery = next((d for d in runbooks if d.get("section_type") in ("recovery", "verification")), None)
        if purpose == "verification" and recovery:
            steps.append(cite(recovery["excerpt"], recovery))
        elif len({d.get("category") for d in diagnostics}) > 1:
            # With competing explanations, show both checks before recommending a fix.
            steps.extend(cite(d["excerpt"], d) for d in diagnostics)
        elif diagnostics:
            diagnostic = diagnostics[0]
            first, *checks = re.split(r"(?<=\.)\s+", diagnostic["excerpt"])
            if alerts and mode == "investigation":
                assessment = cite(first, diagnostic)
            steps.extend(cite(sentence, diagnostic) for sentence in checks)
        if recovery and mode == "recovery" and purpose != "verification" and len(diagnostics) <= 1:
            steps.append(cite(recovery["excerpt"], recovery))
        if not steps:
            steps = [cite(d["excerpt"], d) for d in runbooks[:2] if summary.text != d["excerpt"]]
    elif triage:
        assessment = cite(triage["finding"]["likely_cause"], triage)
        steps = [cite(step, triage) for step in triage["finding"]["steps"][:5]]
    return CitedAnswer(summary=summary, assessment=assessment, steps=steps[:5])


def _timeline(refs, cite):
    events = []

    def event(at, text, ref):
        if at:
            events.append({"at": at, "text": text, "source": cite(ref)})

    for ref in refs:
        if ref["kind"] == "alert":
            first = min(ref["records"], key=lambda a: a["fired_at"])
            event(first["fired_at"], f"First reported pull failure · {first['namespace']}", ref)
        elif "incident" in ref:
            row = ref["incident"]
            event(row["opened_at"], f"{ref['label']} · P{row['priority']} incident opened · {row['short_description']}", ref)
        elif "change" in ref:
            row = ref["change"]
            event(row["planned_start"], f"{ref['label']} · Planned start · {row['short_description']}", ref)
            event(row.get("planned_end"), f"{ref['label']} · Planned end", ref)
    return sorted(events, key=lambda e: e["at"])


def present(answer, refs, mode, cluster, environment):
    """Number evidence once, in display order, for both the UI and plain-text history."""
    citations = Citations(refs)
    cite = citations.cite
    block = citations.block
    title = {"investigation": "ImagePullBackOff investigation", "recovery": "Recovery steps",
             "comparison": "Incident comparison", "guide": "ImagePullBackOff guidance"}[mode]
    report = {"kind": mode, "environment": environment, "title": title, "timeline": [], "steps": []}
    alerts = next((r for r in refs if r["kind"] == "alert"), None)
    triage = next((r for r in refs if r["kind"] == "triage"), None)
    if mode == "investigation" and alerts:
        symptoms = [r["summary"] for r in alerts["records"]]
        if all(re.search(r"unauthorized|denied", s, re.I) for s in symptoms):
            report["title"] = "Registry access issue suspected"
        elif all(re.search(r"manifest unknown|image not found", s, re.I) for s in symptoms):
            report["title"] = "Image reference issue suspected"
    if not alerts and cluster:
        report["notice"] = f"No active ImagePullBackOff alert in the snapshot for {cluster}."
    if not any(r["kind"] == "knowledge" for r in refs):
        report["notice"] = (report.get("notice", "") + " " + (
            "No matching resolved case was found in this scope." if mode == "comparison" else
            "No applicable knowledge passage was available. Verify the pod events before diagnosing the failure."
        )).strip()
    if answer:
        report["summary"] = block(answer.summary)
        if answer.assessment:
            report["assessment"] = block(answer.assessment)
    if alerts:
        report["alerts"] = cite(alerts)
    if mode == "investigation":
        report["timeline"] = _timeline(refs, cite)
        if triage:
            report["triage"] = cite(triage)
            if triage.get("needs_review"):
                notice = triage.get("supervisor_summary") or "An engineer needs to review this finding."
                report["notice"] = (report.get("notice", "") + " " + notice).strip()
    if answer:
        report["steps"] = [block(step) for step in answer.steps]
    if mode == "recovery" and alerts:
        namespace = alerts["records"][0]["namespace"]
        if re.fullmatch(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?", namespace):
            report["example"] = f"kubectl get events --namespace {namespace} --sort-by=.metadata.creationTimestamp"
    return {"report": report, "sources": citations.used,
            "answer": _text(report, citations.used, cluster)}


def _text(report, sources, cluster):
    def line(claim):
        return claim["text"] + " " + " ".join(f"[{n}]" for n in claim["sources"])

    lines = [report["title"] + (f" · {cluster}" if cluster else "")]
    if report.get("notice"):
        lines.append(report["notice"])
    if report.get("summary"):
        lines.append(line(report["summary"]))
    if report.get("assessment"):
        lines.append(("Likely cause · " if report["kind"] != "comparison" else "Comparison · ")
                     + line(report["assessment"]))
    if n := report.get("alerts"):
        rows = sources[n - 1]["records"]
        lines.append("Affected namespaces · " + ", ".join(dict.fromkeys(a["namespace"] for a in rows)) + f" [{n}]")
    if n := report.get("triage"):
        ref = sources[n - 1]
        lines.append(("Saved fresh triage run." if ref["triggered_now"] else ref["label"]) + f" [{n}]")
    for event in report["timeline"]:
        lines.append(f"{event['at']} · {event['text']} [{event['source']}]")
    for i, step in enumerate(report["steps"], 1):
        lines.append(f"{i}. {line(step)}")
    if report.get("example"):
        lines.append("Read-only example · " + report["example"])
    for n, source in enumerate(sources, 1):
        if source["kind"] == "knowledge":
            lines.append(f"{source['label']} · {source['section']} [{n}]")
    return "\n\n".join(lines)
