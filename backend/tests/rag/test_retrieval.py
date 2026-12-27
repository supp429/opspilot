import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from langchain_core.documents import Document

from app import rag


class RetrievalTests(unittest.TestCase):
    def test_long_section_overlaps_without_leaking_into_the_next_heading(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            path = root / "runbooks" / "example.md"
            path.parent.mkdir()
            text = " ".join(f"word{i}" for i in range(680))
            path.write_text("# Pulls\nrunbook | aks | all | access | ImagePullBackOff | container_registry\n"
                            f"## [diagnosis] Inspect\n{text}\n## [verification] Confirm\nReady.")
            parts = list(rag.documents(root))
            self.assertTrue(all(isinstance(p, Document) for p in parts))
            self.assertEqual(len({p.id for p in parts}), 4)
            self.assertEqual(parts[0].metadata["excerpt"].split()[-30:],
                             parts[1].metadata["excerpt"].split()[:30])
            for p in parts[:-1]:
                self.assertLessEqual(len(p.metadata["excerpt"].split()), 300)
                self.assertEqual(p.metadata["section_type"], "diagnosis")
                self.assertEqual(p.metadata["platform"], "aks")
                self.assertEqual(p.metadata["alert_name"], "ImagePullBackOff")
            self.assertEqual(parts[-1].metadata["excerpt"], "Ready.")
            self.assertEqual(parts[-1].metadata["section_type"], "verification")

    def test_section_tags_do_not_change_citations_or_search_text(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            path = root / "runbooks" / "example.md"
            path.parent.mkdir()
            path.write_text("# Pulls\nrunbook | aks | all | access\n## Inspect\nCheck events.")
            before = next(rag.documents(root))
            path.write_text("# Pulls\nrunbook | aks | all | access | ImagePullBackOff | container_registry\n"
                            "## [diagnosis] Inspect\nCheck events.")
            after = next(rag.documents(root))
            self.assertEqual((before.id, before.page_content), (after.id, after.page_content))
            self.assertNotEqual(before.metadata, after.metadata)

    def test_reviewed_corpus_has_stable_section_provenance(self):
        passages = list(rag.chunks(rag.CORPUS))
        self.assertEqual(len({r["document"] for r in passages}), 6)
        self.assertEqual(len({r["chunk_id"] for r in passages}), len(passages))
        self.assertEqual(passages, list(rag.chunks(rag.CORPUS)))
        for p in passages:
            self.assertTrue(p["title"] and p["section"] and p["excerpt"])
            self.assertLessEqual(len(p["excerpt"].split()), 300)

    def test_rank_fusion_combines_positions_and_limits_results(self):
        a, b, c, d, e, f = [{"chunk_id": k} for k in "abcdef"]
        self.assertEqual(rag.fuse([a, b, c, d], [e, b, f]), [b, a, e, c, f])

    def test_moving_a_runbook_preserves_citations_and_excludes_drafts(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            original = root / "runbooks" / "kubernetes" / "image-pull.md"
            original.parent.mkdir(parents=True)
            original.write_bytes((rag.CORPUS / original.relative_to(root)).read_bytes())
            before = list(rag.chunks(root))
            self.assertTrue(before)
            moved = original.parent / "registry" / original.name
            moved.parent.mkdir()
            original.rename(moved)
            for folder in ("drafts", "runbooks/drafts", "resolved_incidents/drafts", "other"):
                (root / folder).mkdir(parents=True)
                (root / folder / "draft.md").write_text("Unreviewed material")
            self.assertEqual(list(rag.chunks(root)), before)

    def test_duplicate_knowledge_filenames_are_ambiguous(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            for folder in ("runbooks/kubernetes", "runbooks/openshift"):
                (root / folder).mkdir(parents=True)
                (root / folder / "pull.md").write_text("# Example\nrunbook | all | all | access\n## Check\nExample.")
            with self.assertRaisesRegex(ValueError, "Duplicate knowledge filename"):
                list(rag.chunks(root))
