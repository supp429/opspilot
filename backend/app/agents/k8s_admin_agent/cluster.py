"""The executor has exactly one operation on one development Deployment."""
import asyncio
from contextlib import contextmanager
import os
from pathlib import Path
from tempfile import TemporaryDirectory

from kubernetes import client, config
import yaml

from app.core.config import ROOT
from app.storage import database as db, remediation as ledger
from app.tools.kubernetes import client as mcp
from app.tools.kubernetes.observations import CLUSTER, CONDITION, NAMESPACE, Container, image_reference

NAME = "checkout"
BEFORE = "registry.invalid/opspilot/checkout:missing"
AFTER = "docker.io/library/python@sha256:3ed2b2d6f92e4b4fce1ae0ea0e6759f05799626387ec288962e947565ab7d3dc"
EXECUTOR = Path.home() / ".local/share/opspilot-lab/executor.conf"
TIMEOUT = (3, 6)


class Changed(Exception):
    """The approved test fixture, alert or workload is no longer current."""


def require(condition):
    if not condition:
        raise Changed()


@contextmanager
def _apps():
    require(db.lab_enabled())
    cfg = mcp._reader(EXECUTOR, "opspilot-executor")
    reader = mcp._reader(mcp.READER)
    require(cfg["clusters"] == reader["clusters"] and cfg["users"][0]["user"] != reader["users"][0]["user"])
    # Never use the ambient kubeconfig, a default client, a proxy or automatic patch retries.
    with TemporaryDirectory(prefix="opspilot-sdk-") as tmp:
        settings = client.Configuration()
        config.load_kube_config_from_dict(cfg, client_configuration=settings,
                                         persist_config=False, temp_file_path=tmp)
        settings.proxy = None
        settings.retries = 0
        require(settings.verify_ssl and settings.host == cfg["clusters"][0]["cluster"]["server"])
        with client.ApiClient(settings) as api:
            yield client.AppsV1Api(api)


def _deployment(api, image):
    dep = api.read_namespaced_deployment(NAME, NAMESPACE, _request_timeout=TIMEOUT)
    meta = dep.metadata
    require(meta.name == NAME and meta.namespace == NAMESPACE and meta.uid and meta.resource_version
            and not meta.deletion_timestamp and dep.spec.replicas == 1 and not dep.spec.paused)
    spec = dep.spec.template.spec
    require(len(spec.containers) == 1 and not spec.init_containers and not spec.volumes
            and spec.automount_service_account_token is False and not spec.host_network
            and not spec.host_pid and not spec.host_ipc and not spec.image_pull_secrets)
    c = spec.containers[0]
    # The lab's tiny HTTP application is part of the trusted fixture. Never substitute
    # a valid runtime into an unknown command, volume mount or environment.
    fixture = yaml.safe_load((ROOT / "backend/lab/checkout.yaml").read_text())
    template = fixture["spec"]["template"]["spec"]["containers"][0]
    require(c.name == NAME and c.image == image and c.command == template["command"]
            and c.args == template["args"] and not c.env and not c.env_from and not c.lifecycle
            and not c.volume_mounts and not c.security_context.privileged
            and c.security_context.allow_privilege_escalation is False)
    for probe, path in ((c.startup_probe, "/healthz"), (c.readiness_probe, "/ready")):
        require(probe and probe.http_get and probe.http_get.path == path and probe.http_get.port == 8080
                and not probe.http_get.host)
    return dep


def _owned(api, pod, uid):
    if not pod.owner.startswith(NAME + "-") or not pod.owner_uid or pod.terminating:
        return False
    rs = api.read_namespaced_replica_set(pod.owner, NAMESPACE, _request_timeout=TIMEOUT)
    return (rs.metadata.namespace == NAMESPACE and rs.metadata.name == pod.owner
            and rs.metadata.uid == pod.owner_uid and not rs.metadata.deletion_timestamp
            and any(o.controller and o.kind == "Deployment" and o.api_version == "apps/v1"
                    and o.name == NAME and o.uid == uid for o in rs.metadata.owner_references or []))


def supported_failure(image, signals):
    if image == BEFORE:
        return signals == ["no such host"]
    return bool(image_reference(image) and image != AFTER and signals == ["manifest unknown"])


def inspect(alert):
    """Rebuild the whole proposal using the alert, current MCP evidence and live owner chain."""
    before = alert["image"]
    require(alert["container"] == NAME and alert["namespace"] == NAMESPACE
            and supported_failure(before, alert["signals"]))
    pods = asyncio.run(mcp.pod_status())
    found = [p for p in pods if p.uid == alert["pod_uid"] and p.pod == alert["pod"] and p.name == NAME]
    require(len(found) == 1)
    pod = found[0]
    # Only ImagePullBackOff opens an alert. The kubelet briefly reports ErrImagePull
    # between retries of the same pull. Preserve all identity and symptom checks.
    require(pod.state in (CONDITION, "ErrImagePull") and pod.image == before)
    if before == BEFORE:
        require(list(pod.signals) == alert["signals"])
    else:
        # A missing tag can be reported only in the event stream. Re-read the
        # exact pod and image before both proposal and dispatch.
        require(asyncio.run(mcp.inspect_failure(dict(alert, cluster_id=CLUSTER, environment="dev"))) == alert["signals"])
    with _apps() as api:
        dep = _deployment(api, before)
        require(_owned(api, pod, dep.metadata.uid))
        return dict(cluster=CLUSTER, namespace=NAMESPACE, kind="Deployment", name=NAME,
                    container=NAME, before=before, after=AFTER, uid=dep.metadata.uid,
                    version=dep.metadata.resource_version, generation=dep.metadata.generation,
                    pod_uid=pod.uid, pod=pod.pod, replica_set_uid=pod.owner_uid)


def exercise_target():
    """Only a fully recovered checkout can start a new live exercise."""
    require(db.mixed_fleet() and db.live_request.get())
    with _apps() as api:
        dep = _deployment(api, AFTER)
        meta, status = dep.metadata, dep.status
        require(status.observed_generation == meta.generation and
                (status.updated_replicas, status.ready_replicas, status.available_replicas, status.replicas)
                == (1, 1, 1, 1))
        pods = [p for p in asyncio.run(mcp.pod_status()) if p.name == NAME and p.image == AFTER
                and p.state == "ready" and p.started and _owned(api, p, meta.uid)]
        require(len(pods) == 1)
        pod = pods[0]
        return dict(cluster=CLUSTER, namespace=NAMESPACE, kind="Deployment", name=NAME, container=NAME,
                    uid=meta.uid, version=meta.resource_version, generation=meta.generation,
                    before=AFTER, after=BEFORE, pod=pod.pod, pod_uid=pod.uid, replica_set_uid=pod.owner_uid)


def apply_image(target):
    _patch_image(target, exercise=False)


def start_exercise(target):
    _patch_image(target, exercise=True)


def _patch_image(target, *, exercise):
    """Kubernetes tests and replaces atomically. No caller-supplied patch or image."""
    require(db.lab_enabled() and os.environ.get("OPSPILOT_K8S_ADMIN") == "1")
    if exercise:
        require(db.mixed_fleet() and db.live_request.get())
    before, after = (AFTER, BEFORE) if exercise else (BEFORE, AFTER)
    if not exercise and target.get("verified_change"):
        with db.connect() as conn:
            ledger.require_restore_claim(conn, target)
        before = target["before"]
        require(before != BEFORE and supported_failure(before, ["manifest unknown"]))
    require((target["cluster"], target["namespace"], target["kind"], target["name"],
             target["container"], target["before"], target["after"]) ==
            (CLUSTER, NAMESPACE, "Deployment", NAME, NAME, before, after))
    container = "/spec/template/spec/containers/0"
    patch = [
        {"op": "test", "path": "/metadata/uid", "value": target["uid"]},
        {"op": "test", "path": "/metadata/resourceVersion", "value": target["version"]},
        {"op": "test", "path": container + "/name", "value": NAME},
        {"op": "test", "path": container + "/image", "value": before},
        {"op": "replace", "path": container + "/image", "value": after},
    ]
    with _apps() as api:
        api.patch_namespaced_deployment(NAME, NAMESPACE, patch, _content_type="application/json-patch+json",
                                        _request_timeout=TIMEOUT)


def recovery(target):
    """Require a completed rollout and fresh evidence from a different, owned Pod."""
    with _apps() as api:
        dep = _deployment(api, AFTER)
        meta, status = dep.metadata, dep.status
        require(meta.uid == target["uid"] and meta.generation == target["generation"] + 1)
        return _healthy(api, dep, target["pod_uid"], target["replica_set_uid"])


def manual_recovery(alert):
    """Read only. Prove both the original ReplicaSet and a healthy replacement."""
    require(alert["namespace"] == NAMESPACE and alert["container"] == NAME
            and alert["image"] != AFTER and alert.get("replica_set_uid"))
    original = Container(alert["pod_uid"], alert["pod"], NAME, CONDITION,
                         owner=alert["replica_set"], owner_uid=alert["replica_set_uid"])
    with _apps() as api:
        dep = _deployment(api, AFTER)
        require(_owned(api, original, dep.metadata.uid))
        return _healthy(api, dep, original.uid, original.owner_uid)


def _healthy(api, dep, previous_uid, previous_owner):
    meta, status = dep.metadata, dep.status
    if (status.observed_generation != meta.generation or
            (status.updated_replicas, status.ready_replicas, status.available_replicas, status.replicas)
            != (1, 1, 1, 1)):
        return False
    pods = asyncio.run(mcp.pod_status())
    if any(p.uid == previous_uid for p in pods):
        return False
    # started confirms the configured HTTP startup probe succeeded.
    return any(p.name == NAME and p.image == AFTER and p.state == "ready" and p.started
               and p.owner_uid != previous_owner and _owned(api, p, meta.uid) for p in pods)
