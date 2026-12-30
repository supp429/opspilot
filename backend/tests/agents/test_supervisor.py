"""Exercise real graph dispatch, Deep Agents and provider serialization without network access."""
import json
import os
from time import monotonic
from unittest import TestCase
from unittest.mock import patch

import httpx2

from app.agents.supervisor import coordination, planner, run_triage
from app.agents.supervisor.lifecycle import OWNER, stage
from app.llm.providers import Provider
from app.observability.usage import capture_calls
from tests.support import SampleDataTest


class SupervisorTests(SampleDataTest):
    def test_no_planning_for_routine_cases_and_no_extra_calls_in_csv(self):
        with patch.object(planner, "coordinate") as plan:
            report = run_triage("dev", trigger="background")
        plan.assert_not_called()
        self.assertEqual(report["owner"], OWNER)
        self.assertEqual([f["score"] for f in report["findings"]],
                         sorted((f["score"] for f in report["findings"]), reverse=True))
        image, node = report["findings"]
        self.assertEqual(node["supervision"]["mode"], "routine")
        review = image["supervision"]
        self.assertEqual(review["mode"], "rules")
        self.assertEqual(review["calls"], 0)
        self.assertEqual(review["assigned_to"], "k8s-triage-agent")
        self.assertEqual(review["checks"][1]["sources"], ["CHG004033", "INC0041169"])
        self.assertIn("11 min before", review["checks"][1]["detail"])
        self.assertIn("5 min after", review["checks"][1]["detail"])

    def test_only_the_executor_can_supply_verified_recovery(self):
        for state, expected in (("pending", "approval"), ("executing", "applying"),
                                ("verifying", "verifying"), ("verified", "resolved"),
                                ("unverified", "review"), ("rejected", "review"), ("expired", "review")):
            self.assertEqual(stage(current=True, needs_review=False, change={"state": state}), expected)
        for change in ({"state": "pending"}, {"state": "verifying", "interrupted": True}):
            self.assertEqual(stage(current=False, needs_review=False, change=change), "review")

    def test_live_planner_never_inherits_sample_credentials(self):
        with patch.dict(os.environ, {"OPSPILOT_SUPERVISOR": "auto", "OPSPILOT_K8S_LAB": "1"}), \
                patch.object(coordination.providers, "current") as provider:
            self.assertIsNone(coordination._provider())
            provider.assert_not_called()


class DelegationTests(TestCase):
    def setUp(self):
        self.provider = Provider("openrouter", "test-only", "openai/gpt-5.4-mini")
        self.group = dict(first_fired="2026-12-15T21:05:00",
                          alerts=[dict(alert_id="ALR-1", namespace="test-private", alertname="ImagePullBackOff",
                                       summary="unauthorized raw-private")],
                          related_changes=[dict(change_id="CHG-1", planned_end="2026-12-15T20:54:00")],
                          related_incidents=[])
        self.finding = {"alert_names": ["ImagePullBackOff"]}
        self.review = coordination.Review(self.group, self.finding, "Conflicting pull errors", monotonic() + 20)
        self.requests = []

    def respond(self, *turns):
        replies = iter(turns)

        def send(client, request, **kwargs):
            self.requests.append(json.loads(request.content))
            reply = next(replies)
            if isinstance(reply, Exception):
                raise reply
            message = {"role": "assistant", "content": None}
            if isinstance(reply, list):
                message["tool_calls"] = [
                    {"id": f"call-{len(self.requests)}-{i}", "type": "function", "function": {
                        "name": name, "arguments": json.dumps({"description": "review", "subagent_type": key})}}
                    for i, (name, key) in enumerate(reply)]
            else:
                message["content"] = reply
            body = {"id": "test", "model": self.provider.model, "object": "chat.completion", "created": 1,
                    "usage": {"prompt_tokens": 12, "completion_tokens": 1, "total_tokens": 13},
                    "choices": [{"index": 0, "message": message,
                                 "finish_reason": "tool_calls" if isinstance(reply, list) else "stop"}]}
            return httpx2.Response(200, json=body, request=request)

        self.enterContext(patch.object(httpx2.Client, "send", autospec=True, side_effect=send))

    def test_scoped_delegation_and_usage(self):
        self.respond([("task", "timeline")], [("task", "symptoms")], "REPORT")
        with capture_calls() as calls:
            decision = planner.coordinate(self.provider, self.review)
        self.assertEqual(decision, "REPORT")
        self.assertEqual([s["check"] for s in self.review.steps], ["timeline", "symptoms"])
        self.assertEqual([c["purpose"] for c in calls], ["supervisor"] * 3)
        self.assertEqual([c["total_tokens"] for c in calls], [13] * 3)
        self.assertEqual([[tool["function"]["name"] for tool in r.get("tools", [])]
                          for r in self.requests], [["task"], ["task"], []])
        self.assertIn("nearest_planned_end_minutes", str(self.requests[1]["messages"]))
        for field in ("raw-private", "test-private", "CHG-1", "ALR-1", "test-only", "general-purpose"):
            self.assertNotIn(field, str(self.requests))

    def test_automatic_coordination_is_selective_and_bounded_per_batch(self):
        complex_case = dict(self.group, alerts=[
            *self.group["alerts"], dict(self.group["alerts"][0], namespace="payments", alert_id="ALR-2")])
        groups = [self.group, complex_case, complex_case, complex_case]
        self.respond([("task", "symptoms")], "REPORT", [("task", "timeline")], "HANDOFF")
        with patch.dict(os.environ, {"OPSPILOT_STORAGE": "postgres", "OPSPILOT_SUPERVISOR": "auto",
                                     "OPSPILOT_K8S_LAB": "0"}), \
                patch.object(coordination.providers, "current", return_value=self.provider), \
                patch.object(coordination.reasoning, "assess", return_value=[self.finding.copy() for g in groups]):
            routine, first, second, last = coordination.investigate(groups)
        self.assertEqual(routine["supervision"]["calls"], 0)
        self.assertEqual(first["supervision"]["mode"], "deepagents")
        self.assertEqual(first["supervision"]["outcome"], "triaged")
        self.assertTrue(second["needs_review"])
        self.assertEqual(last["supervision"]["fallback"], "Planning budget reached")
        self.assertEqual(last["supervision"]["calls"], 0)
        self.assertEqual(len(self.requests), 4)

    def test_exhausted_deadline_uses_only_local_checks(self):
        self.review.deadline = monotonic() - 1
        with patch.object(self.provider.__class__, "chat") as model:
            result = self.review.coordinate(self.provider)
        model.assert_not_called()
        self.assertEqual(result["mode"], "rules")
        self.assertEqual(result["calls"], 0)
        self.assertEqual(len(result["checks"]), 2)

    def test_default_subagent_cannot_be_dispatched(self):
        self.respond([("task", "general-purpose")])
        with self.assertRaises(ValueError):
            planner.coordinate(self.provider, self.review)
        self.assertEqual(self.review.steps, [])
        self.assertEqual(len(self.requests), 1)

    def test_builtin_tools_are_blocked_before_execution(self):
        self.respond([("write_file", "timeline")])
        with self.assertRaises(ValueError):
            planner.coordinate(self.provider, self.review)
        self.assertFalse(self.review.steps)

    def test_parallel_calls_are_blocked(self):
        self.respond([("task", "symptoms"), ("task", "timeline")])
        with self.assertRaises(ValueError):
            planner.coordinate(self.provider, self.review)
        self.assertFalse(self.review.steps)

    def test_repeated_delegation_is_blocked(self):
        self.respond([("task", "timeline")], [("task", "timeline")])
        with self.assertRaises(ValueError):
            planner.coordinate(self.provider, self.review)
        self.assertEqual(len(self.review.steps), 1)

    def test_failure_resumes_with_rules_without_repeating_a_check(self):
        self.respond([("task", "timeline")], TimeoutError("private-data"))
        with self.assertLogs(coordination.LOG, "WARNING") as log:
            result = self.review.coordinate(self.provider)
        self.assertEqual(result["mode"], "rules")
        self.assertEqual(result["calls"], 2)
        self.assertEqual([s["selected_by"] for s in result["checks"]], ["deepagents", "rules"])
        self.assertNotIn("private-data", str(result) + str(log.output))

    def test_human_handoff(self):
        self.respond("HANDOFF")
        self.review.coordinate(self.provider)
        self.assertTrue(self.finding["needs_review"])

    def test_conflicts_cannot_be_overruled(self):
        self.finding.update(needs_review=False, diagnostic_signals=["no such host", "unauthorized"])
        self.review.coordinate(None)
        self.assertTrue(self.finding["needs_review"])
