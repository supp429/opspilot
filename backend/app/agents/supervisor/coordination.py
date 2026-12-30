"""Assign the specialist, then coordinate additional checks for complex evidence."""
from dataclasses import dataclass, field
import logging
import os
from time import monotonic

from app.agents.k8s_triage_agent import reasoning
from app.agents.k8s_triage_agent.investigation import AGENT
from app.llm import providers
from app.storage import database as db, remediation
from app.tools.kubernetes.observations import CONDITION
from . import checks
from .lifecycle import OWNER

LOG = logging.getLogger(__name__)
PLANNING_SECONDS = 20
MAX_HOSTED_CASES = 2


def _reason(group, finding):
    if len(checks.signals(group, finding)) > 1:
        return "Conflicting pull errors"
    if finding.get("needs_review"):
        return "Specialist requested human review"
    if len({a["namespace"] for a in group["alerts"]}) > 1:
        if CONDITION in finding["alert_names"]:
            return "Image pulls failing across namespaces"
        if any(int(i["priority"]) == 1 for i in group["related_incidents"]):
            return "Multiple namespaces with a P1 incident"
    return None


@dataclass
class Review:
    group: dict
    finding: dict
    reason: str
    deadline: float
    calls: int = 0
    steps: list = field(default_factory=list)

    @property
    def remaining(self):
        done = {step["check"] for step in self.steps}
        return [name for name in checks.available(self.group, self.finding) if name not in done]

    def check(self, name, *, by):
        if name not in self.remaining or len(self.steps) >= checks.MAX_CHECKS:
            raise ValueError("Unavailable investigation check")
        label, evaluate = checks.CHECKS[name]
        result = evaluate(self.group, self.finding)
        self.steps.append(dict(check=name, objective=label, selected_by=by,
                               detail=result.detail, sources=result.sources))
        return result.facts

    def coordinate(self, provider, *, within_budget=True):
        mode, decision, fallback = "rules", "REPORT", None
        if provider and within_budget and monotonic() < self.deadline:
            try:
                from . import planner
                decision = planner.coordinate(provider, self)
                mode = "deepagents"
            except Exception:
                LOG.warning("Supervisor unavailable or invalid delegation. Using scoped checks.")
                fallback = "Planner unavailable or invalid response"
        elif provider:
            fallback = "Planning budget reached"
        if mode == "rules":
            for name in self.remaining:
                if len(self.steps) >= checks.MAX_CHECKS:
                    break
                self.check(name, by="rules")
        conflicting = len(checks.signals(self.group, self.finding)) > 1
        if decision == "HANDOFF" or conflicting:
            self.finding["needs_review"] = True
        if conflicting:
            self.finding["confidence"] = "low"
            summary = "Pull errors conflict. Check each workload before attributing a shared cause."
        elif self.finding.get("needs_review"):
            summary = "An engineer needs to check the evidence before proceeding."
        elif CONDITION in self.finding["alert_names"]:
            summary = "Compare the registry and pull identity across namespaces. A shared cause is unverified."
        else:
            summary = "Check which affected workloads belong to the P1 incident before grouping the failures."
        return dict(mode=mode, reason=self.reason, checks=self.steps, calls=self.calls,
                    model=provider.model if provider and self.calls else None, fallback=fallback,
                    summary=summary)


def _provider():
    # Live planning is already bounded inside the specialist. Never send lab
    # evidence through the sample provider or consume another lab decision.
    if db.lab_enabled() or not db.enabled() or os.getenv("OPSPILOT_SUPERVISOR", "auto") != "auto":
        return None
    provider = providers.current()
    return provider if provider and provider.name in ("openrouter", "openai") else None


def investigate(groups):
    """One supervisor assignment per pending case, with batched specialist analysis."""
    findings = reasoning.assess(groups)
    deadline = monotonic() + PLANNING_SECONDS
    hosted_cases = 0
    for group, finding in zip(groups, findings, strict=True):
        reason = _reason(group, finding)
        record = dict(owner=OWNER, assigned_to=AGENT, mode="routine", calls=0, checks=[])
        requested = group.get("operator_check")
        if requested and not db.lab_enabled():
            review = Review(group, finding, reason or "Operator requested a check", deadline)
            if requested not in review.remaining:
                raise remediation.Conflict("The requested evidence is unavailable")
            review.check(requested, by="Local operator")
            record.update(review.coordinate(None))
        elif reason:
            review = Review(group, finding, reason, deadline)
            record.update(review.coordinate(_provider(), within_budget=hosted_cases < MAX_HOSTED_CASES))
            if review.calls:
                hosted_cases += 1
        if group.get("operator_diagnosis") and finding.get("needs_review"):
            record["summary"] = "The latest pod evidence did not confirm the operator’s diagnosis. Review the pull events."
        record["outcome"] = "review" if finding.get("needs_review") else "triaged"
        finding["supervision"] = record
    return findings
