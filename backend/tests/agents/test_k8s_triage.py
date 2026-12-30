"""Test the planner with a fake hosted model and no network access."""
import unittest
from unittest.mock import Mock, patch

from app.agents.k8s_triage_agent import investigation as agent


class InvestigationTests(unittest.TestCase):
    def setUp(self):
        self.alert = dict(cluster_id="kind-dev01", environment="dev", namespace="opspilot-lab",
                          alertname="ImagePullBackOff", events=["Failed", "BackOff"],
                          image="registry.invalid/team/checkout:missing", pod_uid="test-uid",
                          summary="Pod checkout reported ImagePullBackOff.", signals=[])
        self.group = dict(alerts=[self.alert], related_changes=[])
        self.provider = Mock(model="test-model")
        self.provider.name = "openrouter"
        self.current = self.enterContext(patch.object(agent.providers, "current", return_value=self.provider))
        self.read = self.enterContext(patch.object(agent.client, "inspect_failure", return_value=[]))
        self.search = self.enterContext(patch.object(agent.rag, "image_passages", return_value=([], "bm25")))

    def test_dns_takes_no_planner_or_registry_call(self):
        self.alert["signals"] = ["no such host"]
        result = agent.investigate(self.group)
        self.current.assert_not_called()
        self.read.assert_not_called()
        self.assertIn("tag remains unverified", result["likely_cause"])
        self.assertFalse(result["needs_review"])
        self.assertIn(("check_image_manifest", "skipped"),
                      [(s["check"], s["status"]) for s in result["investigation_steps"]])

    def test_gpt_can_select_a_check_but_cannot_choose_the_target(self):
        self.provider.generate.return_value = agent.Decision(check="get_pod_events")
        self.read.return_value = ["manifest unknown"]
        result = agent.investigate(self.group)
        self.read.assert_awaited_once_with(self.alert)
        self.assertEqual(result["planner"], "test-model")
        self.assertEqual(result["investigation_steps"][1]["selected_by"], "GPT")
        self.assertIn("requested manifest", result["likely_cause"])
        self.assertIn("manifest unknown", self.search.call_args.args[1])
        self.assertEqual(self.provider.generate.call_count, 1)
        prompt = self.provider.generate.call_args.args[1]
        for field in ("image", "pod_uid", "namespace", "cluster_id"):
            self.assertNotIn(self.alert[field], prompt)
        with self.assertRaises(ValueError):
            agent.Decision.model_validate({"check": "get_pod_events", "namespace": "default"})

    def test_invalid_repeated_check_and_provider_failure_fall_back(self):
        for decision in (agent.Decision(check="get_pod_events"), TimeoutError("sensitive")):
            self.provider.generate.side_effect = [agent.Decision(check="get_pod_events"), decision]
            result = agent.investigate(self.group)
            self.assertTrue(result["needs_review"])
            self.assertNotIn("sensitive", repr(result))
            self.assertEqual(sum(s["check"] == "get_pod_events" for s in result["investigation_steps"]), 1)
            self.assertTrue(any(s["status"] == "fallback" for s in result["investigation_steps"]))

    def test_new_event_evidence_replaces_earlier_general_guidance(self):
        self.provider.generate.side_effect = [
            agent.Decision(check="search_runbooks"), agent.Decision(check="get_pod_events")]
        self.read.return_value = ["no such host"]
        generic = dict(chunk_id=1, document="generic", section="General", excerpt="Check image pulls.")
        dns = dict(chunk_id=2, document="dns", section="Diagnosis", excerpt="Check resolution.")
        self.search.side_effect = [([generic], "bm25"), ([dns], "bm25")]
        result = agent.investigate(self.group)
        self.assertEqual(self.provider.generate.call_count, 2)
        self.assertEqual(result["knowledge"], [dns])
        self.assertNotIn("no such host", self.search.call_args_list[0].args[1])
        self.assertIn("no such host", self.search.call_args_list[1].args[1])
        self.read.assert_awaited_once()

    def test_model_handoff_and_bounded_fallback(self):
        self.provider.generate.return_value = agent.Decision(check="handoff")
        self.assertTrue(agent.investigate(self.group)["needs_review"])
        self.read.assert_not_awaited()
        self.current.return_value = None
        self.read.side_effect = TimeoutError("untrusted")
        result = agent.investigate(self.group)
        self.assertTrue(result["needs_review"])
        self.assertNotIn("untrusted", repr(result))
        self.read.assert_awaited_once()

    def test_changed_identity_and_out_of_scope_stop_investigation(self):
        self.provider.generate.return_value = agent.Decision(check="get_pod_events")
        self.read.return_value = None
        result = agent.investigate(self.group)
        self.assertTrue(result["needs_review"])
        self.assertEqual(result["investigation_steps"][1]["status"], "stopped")
        self.search.assert_not_called()
        self.alert["namespace"] = "default"
        with self.assertRaises(ValueError):
            agent.investigate(self.group)
        self.read.assert_awaited_once()
