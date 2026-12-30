import json
from unittest.mock import patch

from app.agents.k8s_triage_agent import run_triage
from app.agents.k8s_triage_agent.schemas import Finding, Findings
from app.llm import providers
from tests.support import SampleDataTest


class TriageTests(SampleDataTest):
    def setUp(self):
        super().setUp()
        provider = providers.Provider("openrouter", "test-only", "test-model")
        self.enterContext(patch.object(providers, "current", return_value=provider))
        self.generate = self.enterContext(patch.object(providers.Provider, "generate"))

    def test_model_findings_stay_with_their_alert_groups_after_ranking(self):
        groups = []

        def generate(schema, prompt, *, purpose):
            groups.extend(json.loads(prompt.split("\n\n", 1)[1]))
            return schema(findings=[
                Finding(index=g["index"], title=g["cluster"], likely_cause="Needs investigation",
                        impact="Sample impact", steps=["Inspect events"], confidence="low")
                for g in reversed(groups)
            ])

        self.generate.side_effect = generate
        result = run_triage("prod")
        self.generate.assert_called_once()
        self.assertIs(self.generate.call_args.args[0], Findings)
        self.assertEqual(self.generate.call_args.kwargs["purpose"], "triage")
        self.assertGreater(len({g["cluster"] for g in groups}), 1)
        self.assertEqual({g["env"] for g in groups}, {"prod"})
        self.assertEqual(result["engine"], "openrouter")
        self.assertEqual(len(result["findings"]), len(groups))
        for finding in result["findings"]:
            self.assertEqual(finding["title"], finding["cluster_id"])
            self.assertEqual(finding["model"], "test-model")

    def test_model_failure_keeps_read_only_playbook_findings(self):
        self.generate.side_effect = ValueError("Invalid model output")
        with self.assertLogs("app.agents.k8s_triage_agent.reasoning", level="WARNING"):
            result = run_triage("dev")
        self.assertEqual(result["engine"], "rules")
        image = next(f for f in result["findings"] if "ImagePullBackOff" in f["alert_names"])
        self.assertTrue(image["steps"])
        self.assertIsNone(image["model"])
