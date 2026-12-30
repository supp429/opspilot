"""Project only lab pod and container identity, state and known event reasons."""
from dataclasses import dataclass
import re

NAMESPACE = "opspilot-lab"
CLUSTER = "kind-dev01"
CONDITION = "ImagePullBackOff"
EVENT_REASONS = {"Failed", "BackOff", "FailedToRetrieveImagePullSecret", "InspectFailed"}
PULL_SIGNALS = {
    "no such host": ("no such host",),
    "unauthorized": ("unauthorized", "authentication required", "pull access denied", "403 forbidden"),
    "manifest unknown": ("manifest unknown", "manifest not found"),
    "connection timeout": ("i/o timeout", "connection timed out", "tls handshake timeout"),
    "certificate error": ("x509:",),
    "rate limit": ("too many requests", "429 too many"),
}


def pull_signals(message, image=""):
    """Expose only diagnostic codes, never untrusted message text."""
    text = (message or "").lower()
    signals = {code for code, patterns in PULL_SIGNALS.items() if any(p in text for p in patterns)}
    # containerd reports a missing tag as a resolution failure. A missing
    # credential, file or unrelated image must never satisfy this test.
    if image and re.search(r'(?i:failed to resolve reference) "' + re.escape(image)
                           + r'": (?:' + re.escape(image) + r': )?(?i:not found)(?:$|[.\s])', message or ""):
        signals.add("manifest unknown")
    return tuple(sorted(signals))


def image_reference(value):
    # Only an image name with an optional tag or digest. Reject URLs, auth and query strings.
    if isinstance(value, str) and len(value) <= 512 and re.fullmatch(
            r"(?:[a-z0-9.-]+(?::[0-9]+)?/)?(?:[a-z0-9._-]+/)*[a-z0-9._-]+"
            r"(?::[A-Za-z0-9_][A-Za-z0-9_.-]{0,127})?(?:@sha256:[0-9a-f]{64})?", value):
        return value
    return ""


@dataclass(frozen=True)
class Container:
    uid: str
    pod: str
    name: str
    state: str
    image: str = ""
    signals: tuple[str, ...] = ()
    owner: str = ""
    owner_uid: str = ""
    started: bool = False
    terminating: bool = False


def _identifier(value):
    if not isinstance(value, str) or not re.fullmatch(r"[a-z0-9][a-z0-9.-]{0,252}", value):
        raise ValueError("Invalid Kubernetes identifier")
    return value


def containers(pods):
    """Only a current waiting reason starts triage. Require positive readiness to clear it."""
    result = []
    for pod in pods:
        meta = pod["metadata"]
        if pod["kind"] != "Pod" or meta["namespace"] != NAMESPACE:
            raise ValueError("Pod outside the lab")
        uid, name = _identifier(meta["uid"]), _identifier(meta["name"])
        owners = [o for o in meta.get("ownerReferences", []) if o.get("controller")
                  and o.get("kind") == "ReplicaSet" and o.get("apiVersion") == "apps/v1"]
        owner = owners[0] if len(owners) == 1 else {}
        status = pod.get("status", {})
        for key, spec in (("containerStatuses", "containers"), ("initContainerStatuses", "initContainers")):
            images = {c["name"]: image_reference(c.get("image")) for c in pod.get("spec", {}).get(spec, [])}
            for entry in status.get(key, []):
                state = entry.get("state", {})
                reason = state.get("waiting", {}).get("reason")
                if reason in (CONDITION, "ErrImagePull"):
                    observed = reason
                elif ("running" in state and entry.get("ready") is True or
                      key == "initContainerStatuses" and state.get("terminated", {}).get("exitCode") == 0):
                    observed = "ready"
                else:
                    observed = "unknown"
                container = _identifier(entry["name"])
                result.append(Container(uid, name, container, observed, images.get(container, ""),
                                        pull_signals(state.get("waiting", {}).get("message"), images.get(container)),
                                        _identifier(owner["name"]) if owner else "",
                                        _identifier(owner["uid"]) if owner else "",
                                        entry.get("started") is True, bool(meta.get("deletionTimestamp"))))
    return result


def event_reasons(pod, rows):
    # MCP v0.2 omits UID from its event table. The request is already filtered by UID.
    reasons = set()
    for row in rows:
        if row["Namespace"] != NAMESPACE or row["InvolvedObject"] != f"Pod/{pod}":
            raise ValueError("Event outside the requested pod")
        if row["Reason"] in EVENT_REASONS:
            reasons.add(row["Reason"])
    return sorted(reasons)
