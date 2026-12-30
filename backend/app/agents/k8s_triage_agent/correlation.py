"""Group related alerts and attach scoped operational evidence."""
from datetime import datetime, timedelta

from app.agents.supervisor.schemas import State
from .playbooks import PLAYBOOKS

SEV_WEIGHT = {"critical": 10, "warning": 3, "info": 0.5}
ENV_WEIGHT = {"prod": 3.0, "test": 1.5, "dev": 1.0}
GROUP_GAP = timedelta(minutes=30)
CHANGE_LOOKBACK = timedelta(hours=6)


def correlate(state: State) -> State:
    """Chain alerts on the same cluster that fire within GROUP_GAP of each other."""
    def t(s):
        return datetime.fromisoformat(s)

    by_cluster = {}
    for a in state["alerts"]:
        # A coincident memory or rollout warning is not an image-pull symptom.
        # Distinct live containers can fail for unrelated reasons during the same scan.
        key = (a["cluster_id"], a["environment"], a["alertname"] == "ImagePullBackOff", a.get("pod_uid"), a.get("container"))
        by_cluster.setdefault(key, []).append(a)

    groups, noise = [], {}
    for (cid, _, _, pod_uid, _), items in by_cluster.items():
        items.sort(key=lambda x: x["fired_at"])
        chains, cur = [], [items[0]]
        for a in items[1:]:
            if t(a["fired_at"]) - t(cur[-1]["fired_at"]) <= GROUP_GAP:
                cur.append(a)
            else:
                chains.append(cur)
                cur = [a]
        chains.append(cur)
        for ch in chains:
            target = state.get("target")
            if target and not any(a["record_id"] == target for a in ch):
                continue
            background = state.get("trigger") == "background"
            visible = ch if target or background else [a for a in ch if a["status"] == "firing"]
            if not visible:
                continue
            has_crit = any(a["severity"] == "critical" for a in visible)
            names = {a["alertname"] for a in visible}
            known = any(p["match_any"] & names for p in PLAYBOOKS)
            if target or pod_uid or background or len(visible) >= 4 or has_crit or (known and len(visible) >= 2):
                groups.append({"cluster_id": cid, "environment": ch[0]["environment"], "alerts": ch})
            else:
                noise[cid] = noise.get(cid, 0) + len(visible)
    return {"groups": groups, "noise": noise}


def attach_context(g: dict, state: State) -> dict:
    first = min(datetime.fromisoformat(a["fired_at"]) for a in g["alerts"])
    g["first_fired"] = first.isoformat(timespec="seconds")
    g["related_incidents"] = [i for i in state["incidents"] if i["cluster_id"] == g["cluster_id"]
                              and i["environment"] == g["environment"]]
    g["related_changes"] = [
        c for c in state["changes"]
        if c["cluster_id"] == g["cluster_id"]
        and c["environment"] == g["environment"]
        and timedelta(0) <= first - datetime.fromisoformat(c["planned_start"]) <= CHANGE_LOOKBACK
    ]
    return g


def score(g: dict) -> float:
    base = sum(SEV_WEIGHT[a["severity"]] for a in g["alerts"])
    inc_bonus = sum(max(0, 5 - int(i["priority"])) * 2 for i in g["related_incidents"])
    return round((base + inc_bonus) * ENV_WEIGHT[g["environment"]], 1)


def severity(g: dict) -> str:
    sevs = {a["severity"] for a in g["alerts"]}
    return "critical" if "critical" in sevs else "warning" if "warning" in sevs else "info"
