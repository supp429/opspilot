"""The SDK builds a real request, but the tests never connect to a cluster."""
from contextlib import nullcontext
from dataclasses import replace
from types import SimpleNamespace as NS
import unittest
from unittest.mock import Mock, patch

from kubernetes import client
import yaml

from app.agents.k8s_admin_agent import cluster
from app.tools.kubernetes.observations import CLUSTER, CONDITION, Container, NAMESPACE


class AdminTests(unittest.TestCase):
    def setUp(self):
        fixture = yaml.safe_load((cluster.ROOT / "backend/lab/checkout.yaml").read_text())
        self.dep = client.V1Deployment.from_dict(fixture)
        meta = self.dep.metadata
        meta.uid, meta.generation, meta.resource_version = "deploy-uid", 5, "70"
        self.api = Mock()
        self.api.read_namespaced_deployment.return_value = self.dep
        self.owner = NS(kind="Deployment", controller=True, api_version="apps/v1",
                        name="checkout", uid=meta.uid)
        self.rs = NS(name="checkout-123", namespace=NAMESPACE, uid="old-rs", deletion_timestamp=None,
                     owner_references=[self.owner])
        self.api.read_namespaced_replica_set.return_value = NS(metadata=self.rs)
        self.apps = self.enterContext(patch.object(cluster, "_apps", return_value=nullcontext(self.api)))
        self.pod = Container("pod-id", "checkout-123-abc", "checkout", CONDITION,
                             cluster.BEFORE, ("no such host",), self.rs.name, self.rs.uid)
        self.observe = self.enterContext(patch.object(cluster.mcp, "pod_status", return_value=[self.pod]))
        self.alert = dict(pod=self.pod.pod, pod_uid=self.pod.uid, container="checkout",
                          signals=["no such host"], namespace=NAMESPACE, image=cluster.BEFORE)

    def test_lab_uses_only_one_deployment_and_no_standalone_pods(self):
        lab = cluster.ROOT / "backend/lab"
        workloads = [(path.name, obj["kind"], obj["metadata"]["name"])
                     for path in lab.glob("*.yaml") for obj in yaml.safe_load_all(path.read_text())
                     if obj and obj["kind"] in ("Pod", "Deployment")]
        self.assertEqual(workloads, [("checkout.yaml", "Deployment", "checkout")])
        self.assertEqual(self.dep.metadata.namespace, NAMESPACE)
        self.assertEqual(self.dep.spec.replicas, 1)
        self.assertEqual(self.dep.spec.template.spec.containers[0].image, cluster.BEFORE)

    @patch.dict("os.environ", {"OPSPILOT_K8S_LAB": "1", "OPSPILOT_K8S_ADMIN": "1"})
    def test_sdk_request_is_conditional_and_only_replaces_the_image(self):
        target = cluster.inspect(self.alert)
        self.assertEqual(target["cluster"], CLUSTER)
        with client.ApiClient(client.Configuration(host="https://127.0.0.1:1")) as api:
            self.apps.return_value = nullcontext(client.AppsV1Api(api))
            with patch.object(api, "call_api", side_effect=TimeoutError) as send:
                with self.assertRaises(TimeoutError):
                    cluster.apply_image(target)
                args = send.call_args.args
                self.assertEqual(args[0], "PATCH")
                self.assertTrue(args[1].endswith("/namespaces/opspilot-lab/deployments/checkout"))
                self.assertEqual(args[2]["Content-Type"], "application/json-patch+json")
                patch_body = args[3]
                self.assertEqual([op["op"] for op in patch_body], ["test"] * 4 + ["replace"])
                self.assertEqual([op["value"] for op in patch_body[:4]],
                                 ["deploy-uid", "70", "checkout", cluster.BEFORE])
                self.assertEqual(patch_body[-1], dict(op="replace", path="/spec/template/spec/containers/0/image",
                                                      value=cluster.AFTER))
                for key in ("namespace", "name", "cluster", "after", "before", "container"):
                    with self.assertRaises(cluster.Changed):
                        cluster.apply_image(dict(target, **{key: "different"}))
                send.assert_called_once()

    def test_owner_change_standalone_pod_and_modified_command_are_ineligible(self):
        for pod in [replace(self.pod, owner=""), replace(self.pod, terminating=True),
                    replace(self.pod, owner_uid="other"), replace(self.pod, signals=())]:
            self.observe.return_value = [pod]
            with self.assertRaises(cluster.Changed):
                cluster.inspect(self.alert)
        self.observe.return_value = [self.pod]
        self.owner.uid = "other"
        with self.assertRaises(cluster.Changed):
            cluster.inspect(self.alert)
        self.owner.uid = self.dep.metadata.uid
        self.dep.spec.template.spec.containers[0].command = ["different"]
        with self.assertRaises(cluster.Changed):
            cluster.inspect(self.alert)

    def test_retries_require_the_same_active_failure_and_evidence(self):
        target = cluster.inspect(self.alert)
        self.observe.return_value = [replace(self.pod, state="ErrImagePull")]
        self.assertEqual(cluster.inspect(self.alert), target)
        for changed in (dict(state="ready"), dict(state="unknown"),
                        dict(state="ErrImagePull", signals=("unauthorized",))):
            self.observe.return_value = [replace(self.pod, **changed)]
            with self.assertRaises(cluster.Changed):
                cluster.inspect(self.alert)

    def test_rollout_requires_fresh_replacement_and_both_http_probes(self):
        target = cluster.inspect(self.alert)
        self.dep.metadata.generation = 6
        self.dep.spec.template.spec.containers[0].image = cluster.AFTER
        self.dep.status = client.V1DeploymentStatus(observed_generation=6, replicas=1,
                                                   updated_replicas=1, ready_replicas=1, available_replicas=1)
        self.rs.name, self.rs.uid = "checkout-456", "new-rs"
        fresh = replace(self.pod, uid="new-id", pod="checkout-456-def", state="ready",
                        started=True, owner=self.rs.name, owner_uid=self.rs.uid, image=cluster.AFTER)
        for pods in ([], [fresh, self.pod], [replace(fresh, started=False)],
                     [replace(fresh, state="unknown")], [replace(fresh, image=cluster.BEFORE)]):
            self.observe.return_value = pods
            self.assertFalse(cluster.recovery(target))
        self.observe.return_value = [fresh]
        self.assertTrue(cluster.recovery(target))
        self.dep.status.available_replicas = 0
        self.assertFalse(cluster.recovery(target))
        self.dep.metadata.generation = 7
        with self.assertRaises(cluster.Changed):
            cluster.recovery(target)

    @patch.dict("os.environ", {"OPSPILOT_FLEET_LAB":"1", "OPSPILOT_K8S_ADMIN":"1",
                               "OPSPILOT_K8S_LAB":"0", "OPSPILOT_STORAGE":"postgres"})
    def test_exercise_is_limited_to_correct_healthy_checkout(self):
        with self.assertRaises(cluster.Changed):
            cluster.exercise_target()
        token = cluster.db.live_request.set(True)
        self.addCleanup(cluster.db.live_request.reset, token)
        self.dep.spec.template.spec.containers[0].image = cluster.AFTER
        self.dep.status = client.V1DeploymentStatus(observed_generation=5, replicas=1,
                                                   updated_replicas=1, ready_replicas=1, available_replicas=1)
        self.observe.return_value = [replace(self.pod, state="ready", image=cluster.AFTER, started=True)]
        target = cluster.exercise_target()
        self.assertEqual(target["before"], cluster.AFTER)
        self.assertEqual(target["after"], cluster.BEFORE)
        self.api.patch_namespaced_deployment.assert_not_called()
        with self.assertRaises(cluster.Changed):
            cluster.apply_image(target)
        with self.assertRaises(cluster.Changed):
            cluster.start_exercise(dict(target, after="unapproved"))
        cluster.start_exercise(target)
        self.api.patch_namespaced_deployment.assert_called_once()
        body = self.api.patch_namespaced_deployment.call_args.args[2]
        self.assertEqual([op["value"] for op in body[-2:]], [cluster.AFTER, cluster.BEFORE])
        self.dep.status.updated_replicas = 0
        with self.assertRaises(cluster.Changed):
            cluster.exercise_target()

    def test_missing_manifest_revalidated_for_exact_pod_image_and_evidence(self):
        image = "docker.io/library/python:v1"
        self.dep.spec.template.spec.containers[0].image = image
        self.observe.return_value = [replace(self.pod, image=image, signals=())]
        alert = dict(self.alert, image=image, signals=["manifest unknown"])
        with patch.object(cluster.mcp, "inspect_failure", return_value=["manifest unknown"]) as inspect:
            target = cluster.inspect(alert)
            self.assertEqual((target["before"], target["after"]), (image, cluster.AFTER))
            for result in (None, [], ["unauthorized"], ["manifest unknown", "connection timeout"]):
                inspect.return_value = result
                with self.assertRaises(cluster.Changed):
                    cluster.inspect(alert)
        self.api.patch_namespaced_deployment.assert_not_called()

    def test_manual_verification_requires_both_owner_chains_and_ready_replacement(self):
        alert = dict(self.alert, replica_set=self.rs.name, replica_set_uid=self.rs.uid)
        self.dep.spec.template.spec.containers[0].image = cluster.AFTER
        self.dep.status = client.V1DeploymentStatus(observed_generation=5, replicas=1,
                                                   updated_replicas=1, ready_replicas=1, available_replicas=1)
        fresh = replace(self.pod, uid="new-id", pod="checkout-456-def", state="ready",
                        started=True, owner="checkout-456", owner_uid="new-rs", image=cluster.AFTER)
        self.observe.return_value = [fresh]
        new_rs = NS(**{**vars(self.rs), "name": fresh.owner, "uid": fresh.owner_uid})
        self.api.read_namespaced_replica_set.side_effect = lambda name, *_a, **_kw: NS(
            metadata=self.rs if name == self.rs.name else new_rs)
        self.assertTrue(cluster.manual_recovery(alert))
        self.observe.return_value = [replace(fresh, started=False)]
        self.assertFalse(cluster.manual_recovery(alert))
        with self.assertRaises(cluster.Changed):
            cluster.manual_recovery(dict(alert, replica_set_uid="wrong"))
        self.api.patch_namespaced_deployment.assert_not_called()
