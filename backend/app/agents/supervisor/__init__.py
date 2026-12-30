"""Investigation supervisor entry point shared by all triage callers."""


def run_triage(env: str = "all", *, trigger="dashboard", target=None, review=None) -> dict:
    # Keep the lifecycle policy usable by the persistence layer without loading the graph.
    from .graph import run_triage as run
    return run(env, trigger=trigger, target=target, review=review)
