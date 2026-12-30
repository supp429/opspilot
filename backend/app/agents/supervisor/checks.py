"""Read-only specialist checks bound to one investigation's exact evidence."""
from dataclasses import dataclass
from datetime import datetime

from app.tools.kubernetes.observations import CONDITION, PULL_SIGNALS, pull_signals

MAX_CHECKS = 2


@dataclass(frozen=True)
class Result:
    # Only these categorical facts and counts go to the planner.
    facts: dict
    detail: str
    sources: list[str]


def signals(group, finding):
    if "diagnostic_signals" in finding:
        return sorted(set(finding["diagnostic_signals"]) & PULL_SIGNALS.keys())
    return sorted({signal for alert in group["alerts"] if alert["alertname"] == CONDITION
                   for signal in pull_signals(alert["summary"])})


def symptoms(group, finding):
    alerts = group["alerts"]
    names = {a["alertname"] for a in alerts}
    namespaces = {a["namespace"] for a in alerts}
    codes = signals(group, finding)
    facts = dict(alerts=len(alerts), namespaces=len(namespaces), symptoms=len(names), signals=codes)
    detail = ("One alert in one namespace." if len(alerts) == 1 else
              f"{len(alerts)} alerts across {len(namespaces)} namespaces.")
    if len(codes) > 1:
        detail += " Pull errors differ. Verify each failure separately."
    elif codes:
        detail += f" Observed pull error: {codes[0]}."
    if len(namespaces) > 1:
        detail += " A shared dependency is unconfirmed."
    return Result(facts, detail, [a["alert_id"] for a in alerts])


def _minutes(value, origin):
    return round((datetime.fromisoformat(value) - origin).total_seconds() / 60)


def _relative(minutes):
    if minutes == 0:
        return "at the time of the first alert"
    relation = "before" if minutes < 0 else "after"
    return f"{abs(minutes)} min {relation} the first alert"


def timeline(group, finding):
    origin = datetime.fromisoformat(group["first_fired"])
    changes = group["related_changes"]
    incidents = group["related_incidents"]
    facts = dict(changes=len(changes), incidents=len(incidents))
    details, sources = [], []
    if changes:
        change = min(changes, key=lambda c: abs(_minutes(c["planned_end"], origin)))
        delta = _minutes(change["planned_end"], origin)
        facts["nearest_planned_end_minutes"] = delta
        details.append(f"The planned window for {change['change_id']} ended {_relative(delta)}. "
                       "The record does not confirm when the change ran.")
        sources.append(change["change_id"])
    if incidents:
        incident = min(incidents, key=lambda i: abs(_minutes(i["opened_at"], origin)))
        delta = _minutes(incident["opened_at"], origin)
        facts["nearest_incident_minutes"] = delta
        details.append(f"{incident['incident_number']} opened {_relative(delta)}.")
        sources.append(incident["incident_number"])
    return Result(facts, " ".join(details), sources)


def guidance(group, finding):
    passages = finding["knowledge"]
    documents = {p["document"] for p in passages}
    return Result(dict(runbooks=len(documents), passages=len(passages)),
                  f"Found {len(passages)} applicable runbook sections. Confirm the diagnosis "
                  "against current evidence before following recovery guidance.",
                  [p["chunk_id"] for p in passages])


CHECKS = {
    "symptoms": ("Compare alert signals and affected namespaces", symptoms),
    "timeline": ("Compare the nearest change window and incident with the first alert", timeline),
    "guidance": ("Check the specialist's retrieved runbook coverage", guidance),
}


def available(group, finding):
    names = ["symptoms"]
    if group["related_changes"] or group["related_incidents"]:
        names.append("timeline")
    if finding.get("knowledge"):
        names.append("guidance")
    return names
