import json
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import AsyncMock, patch

from app.tools.kubernetes import client
from app.agents.k8s_monitoring_agent import run_k8s_monitoring_agent
from app.tools.kubernetes.observations import CONDITION, NAMESPACE
from app.llm import providers


def pod(reason=CONDITION):
    return {"metadata": {"namespace": NAMESPACE, "name": "checkout", "uid": "a0-123"},
            "kind": "Pod", "spec": {"containers": [{"name": "app", "env": ["sensitive"],
                                                    "image": "registry.invalid/team/app:dev"}]},
            "status": {"containerStatuses": [{"name": "app", "state": {
                "waiting": {"reason": reason, "message": "sensitive"}}}]}}


def session(pods, events=(), *, failed=False):
    # MCP v0.2 exposes container state only in the YAML content and reasons in the event table.
    tools = SimpleNamespace(tools=[SimpleNamespace(name=n) for n in (client.PODS, client.EVENTS)],
                            nextCursor=None)
    listing = SimpleNamespace(isError=False, structuredContent={"items": [{} for _ in pods]},
                              content=[SimpleNamespace(text=json.dumps(pods))])
    evidence = SimpleNamespace(isError=failed, structuredContent={"items": events})
    return SimpleNamespace(list_tools=AsyncMock(return_value=tools),
                           call_tool=AsyncMock(side_effect=[listing, evidence]))


class KubernetesTests(unittest.IsolatedAsyncioTestCase):
    async def test_scope_identity_and_minimum_evidence(self):
        event = {"Namespace": NAMESPACE, "InvolvedObject": "Pod/checkout",
                 "Reason": "BackOff", "Message": "sensitive"}
        source = session([pod()], [event, event, dict(event, Reason="sensitive")])
        rows, reasons = await client.observe(source)
        self.assertEqual(rows[0].state, CONDITION)
        self.assertEqual(rows[0].image, "registry.invalid/team/app:dev")
        self.assertEqual(reasons, {"a0-123": ["BackOff"]})
        self.assertNotIn("sensitive", repr((rows, reasons)))
        self.assertEqual([c.args for c in source.call_tool.await_args_list], [
            (client.PODS, {"namespace": NAMESPACE}),
            (client.EVENTS, {"namespace": NAMESPACE, "fieldSelector": "involvedObject.uid=a0-123"})])

    async def test_image_and_pull_error_are_sanitized(self):
        sample = pod()
        sample["spec"]["containers"][0]["image"] = "https://username:sensitive@registry.invalid/repo"
        sample["status"]["containerStatuses"][0]["state"]["waiting"]["message"] = (
            "Failed to pull: lookup registry.invalid: no such host. token=sensitive")
        rows, _ = await client.observe(session([sample]))
        self.assertEqual(rows[0].image, "")
        self.assertEqual(rows[0].signals, ("no such host",))
        self.assertNotIn("sensitive", repr(rows))

    async def test_triage_only_uses_revalidated_pod_and_matching_image_events(self):
        image = "registry.invalid/team/app:dev"
        alert = dict(cluster_id="kind-dev01", environment="dev", namespace=NAMESPACE,
                     pod_uid="a0-123", pod="checkout", container="app", image=image)
        event = {"Namespace": NAMESPACE, "InvolvedObject": "Pod/checkout", "Reason": "Failed",
                 "Message": f'Failed to pull image "{image}": no such host. token=sensitive'}
        other = dict(event, Message='Failed to pull image "sidecar:dev": unauthorized')
        source = session([pod()], [event, other, dict(event, Reason="BackOff", Message=f'"{image}" x509:')])
        with patch.object(client, "_session") as connect:
            connect.return_value.__aenter__.return_value = source
            self.assertEqual(await client.inspect_failure(alert), ["no such host"])
            source.call_tool.assert_awaited_with(client.EVENTS, {
                "namespace": NAMESPACE, "fieldSelector": "involvedObject.uid=a0-123"})
            for field in ("pod_uid", "pod", "container", "image"):
                changed = session([pod()])
                connect.return_value.__aenter__.return_value = changed
                self.assertIsNone(await client.inspect_failure({**alert, field: "changed"}))
                changed.call_tool.assert_awaited_once_with(client.PODS, {"namespace": NAMESPACE})

    async def test_missing_manifest_requires_a_matching_pull_failure(self):
        image = "registry.invalid/team/app:dev"
        event = dict(Namespace=NAMESPACE, InvolvedObject="Pod/checkout", Reason="Failed")
        for message, signals in [
            (f'failed to resolve reference "{image}": {image}: not found', ("manifest unknown",)),
            (f'failed to resolve reference "{image}": not found', ("manifest unknown",)),
            ('failed to resolve reference "other:dev": not found', ()),
            ("credential helper not found", ()),
            (f'failed to resolve reference "{image}": credential not found', ()),
        ]:
            failure = dict(event, Message=f'Failed to pull image "{image}": {message}')
            rows, _ = await client.observe(session([pod()], [failure]))
            self.assertEqual(rows[0].signals, signals)
            self.assertNotIn("credential", repr(rows))

    async def test_old_events_cannot_trigger_triage(self):
        for pods in ([], [pod("ContainerCreating")], [pod("ErrImagePull")]):
            source = session(pods)
            observed, events = await client.observe(source)
            self.assertFalse(any(c.state == CONDITION for c in observed))
            self.assertFalse(events)
            source.call_tool.assert_awaited_once()

    async def test_event_error_preserves_current_status(self):
        with self.assertLogs(level="WARNING"):
            rows, reasons = await client.observe(session([pod()], failed=True))
        self.assertEqual(rows[0].state, CONDITION)
        self.assertEqual(reasons, {"a0-123": []})

    async def test_wrong_scope_or_extra_tool_stops_collection(self):
        wrong = pod()
        wrong["metadata"]["namespace"] = "default"
        invalid = pod()
        invalid["metadata"]["uid"] = "abc,type=Warning"
        extra = session([pod()])
        extra.list_tools.return_value.tools.append(SimpleNamespace(name="pods_exec"))
        event = {"Namespace": NAMESPACE, "InvolvedObject": "Pod/other", "Reason": "Failed"}
        for source in (session([wrong]), session([invalid]), session([pod()], [event]), extra):
            with self.assertRaises(ValueError):
                await client.observe(source)
        extra.call_tool.assert_not_awaited()

    def test_reject_admin_or_remote_configuration(self):
        with TemporaryDirectory() as directory:
            path = Path(directory) / "reader.conf"
            reader = {"current-context": client.CONTEXT,
                      "contexts": [{"name": client.CONTEXT, "context": {
                          "cluster": client.CONTEXT, "namespace": NAMESPACE, "user": client.IDENTITY}}],
                      "clusters": [{"name": client.CONTEXT, "cluster": {
                          "server": "https://127.0.0.1:6443", "certificate-authority-data": "test"}}],
                      "users": [{"name": client.IDENTITY, "user": {"token": "test"}}]}
            path.write_text(json.dumps(reader))
            self.assertEqual(client._reader(path), reader)
            for field, replacement in (("current-context", "other"), ("users", [{"name": "admin"}]),
                                       ("contexts", reader["contexts"] * 2),
                                       ("clusters", [{"name": client.CONTEXT, "cluster": {
                                           "server": "https://example.org:6443", "certificate-authority-data": "test"}}])):
                path.write_text(json.dumps({**reader, field: replacement}))
                with self.assertRaises(ValueError):
                    client._reader(path)

    @patch.dict("os.environ", {"OPSPILOT_K8S_LAB": "1", "OPSPILOT_STORAGE": "postgres", "LLM_PROVIDER": ""})
    def test_failure_is_redacted_and_does_not_publish(self):
        self.assertIsNone(providers.current())
        with patch("app.agents.k8s_monitoring_agent.collect", side_effect=TimeoutError("sensitive")), \
                patch("app.storage.k8s.publish") as publish:
            with self.assertRaises(RuntimeError) as error:
                run_k8s_monitoring_agent()
            self.assertNotIn("sensitive", str(error.exception))
            publish.assert_not_called()
