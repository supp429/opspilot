import unittest
from unittest.mock import patch

from app.agents.assistant import guidance, investigation
from app.agents.assistant.schemas import CaseComparison, CitedAnswer
from app.llm import providers
from app.rag.citations import Claim


class InvestigationTests(unittest.TestCase):
    def test_gpt_citations_are_checked_and_renumbered(self):
        refs = [{"kind": "alert", "records": [{"namespace": "orders"}]}, {"kind": "change"},
                {"kind": "knowledge", "label": "Registry", "section": "Access"}]
        with patch.object(providers.Provider, "generate") as invoke:
            provider = providers.Provider("openai", "test-only", "gpt-5.4-mini")
            for numbers in [[3, 1, 3], [0, 3], [4, 1], [3], [1]]:
                invoke.return_value = CitedAnswer(
                    summary=Claim(text="Check access.", sources=numbers),
                    assessment=None, steps=[])
                if numbers == [3, 1, 3]:
                    answer = guidance._gpt("Why?", refs, provider, "guide")
                    result = investigation.present(answer, refs, "guide", "aks-dev01", "dev")
                    self.assertEqual(result["sources"], [refs[2], refs[0]])
                    self.assertIn("Check access. [1] [2]", result["answer"])
                    self.assertEqual(result["report"]["summary"]["sources"], [1, 2])
                else:
                    with self.assertRaises(ValueError):
                        guidance._gpt("Why?", refs, provider, "guide")

    def test_unsupported_steps_and_missing_assessments_are_rejected(self):
        refs = [{"kind": "alert"}, {"kind": "change"}, {"kind": "knowledge"}]
        summary = Claim(text="Pull denied.", sources=[1, 3])
        step = Claim(text="Check the identity.", sources=[2])
        with self.assertRaisesRegex(ValueError, "assessment"):
            investigation.validate(CitedAnswer(summary=summary, assessment=None, steps=[step]),
                                   refs, "investigation")
        with self.assertRaisesRegex(ValueError, "Unsupported"):
            investigation.validate(CitedAnswer(summary=summary, assessment=summary, steps=[step]),
                                   refs, "investigation")

    def test_past_case_cannot_borrow_the_investigated_cluster(self):
        refs = [{"kind": "alert", "cluster_id": "aks-dev01"}, {"kind": "knowledge", "type": "case"}]
        for location in ("aks-dev01", "this cluster", "the same cluster"):
            output = CitedAnswer(
                summary=Claim(text=f"Previously on {location} access was denied.", sources=[2]),
                assessment=Claim(text="Compare the current alert.", sources=[1, 2]), steps=[])
            with self.assertRaisesRegex(ValueError, "cluster identity"):
                investigation.validate(output, refs, "comparison")

    def test_comparison_quotes_only_the_cited_case_and_requires_current_evidence(self):
        refs = [{"kind": "alert"}, {"kind": "knowledge", "type": "case", "excerpt": "Case A"},
                {"kind": "knowledge", "type": "case", "excerpt": "Case B"}]
        provider = providers.Provider("openai", "test-only", "gpt-5.4-mini")
        with patch.object(providers.Provider, "generate") as generate:
            for numbers in ([1, 3], [1], [3], [1, 3, 4]):
                generate.return_value = CaseComparison(
                    assessment=Claim(text="Check which identity was denied.", sources=numbers))
                if numbers == [1, 3]:
                    answer = guidance._gpt("Seen before?", refs, provider, "comparison")
                    self.assertEqual(answer.summary.text, "Case B")
                    self.assertEqual(answer.summary.sources, [3])
                else:
                    with self.assertRaises(ValueError):
                        guidance._gpt("Seen before?", refs, provider, "comparison")
