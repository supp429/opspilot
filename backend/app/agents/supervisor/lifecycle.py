"""One lifecycle for the queue, saved assessments and the approval ledger."""

OWNER = "investigation-supervisor"


def assessment_status(evidence, run, sample_time):
    subjects = [e for e in evidence if e["role"] == "subject"]
    if (subjects and sample_time and sample_time > run["as_of"] and
            all(e["present"] and e["current_status"] == "resolved" and
                e["current_version"] > e["version"] and e["updated_at"] > run["recorded_at"]
                for e in subjects)):
        # Source alerts cleared. Only a separate verification can establish recovery.
        return "Verified"
    if run["finding"].get("needs_review") or any(
            not e["present"] or e["version"] != e["current_version"] for e in evidence):
        return "Review required"
    return "Recommendation ready"


def stage(*, current, needs_review, change=None):
    """A proposal, decision or applied patch alone can never close an investigation."""
    if change:
        state = change["state"]
        if state == "verified":
            return "resolved"
        if state in ("executing", "verifying"):
            if change.get("interrupted"):
                return "review"
            return "applying" if state == "executing" else "verifying"
        if state == "pending" and current and not needs_review:
            return "approval"
        return "review"
    return "triaged" if current and not needs_review else "review"
