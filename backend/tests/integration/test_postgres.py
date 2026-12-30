"""Run with OPSPILOT_TEST_POSTGRES=1 against the local OpsPilot database."""
import json
import os
from types import SimpleNamespace
import unittest
from unittest.mock import patch
from uuid import uuid4

import pandas as pd
from fastapi.testclient import TestClient
from langchain_core.documents import Document
from langchain_postgres import PGVectorStore
from psycopg import sql

from app import main, rag
from app.agents.assistant.schemas import CitedAnswer
from app.agents.k8s_triage_agent import reasoning, run_triage
from app.api import triage as triage_api
from app.llm import providers
from app.rag.citations import Claim
from app.storage import database as db, fields, history, ingest, records as data, sample_data
from app.tools.cluster_health import overview
from tests.support import SampleDataTest


@unittest.skipUnless(os.getenv("OPSPILOT_TEST_POSTGRES") == "1", "PostgreSQL integration tests disabled")
class PostgresTests(SampleDataTest):
    def setUp(self):
        super().setUp()
        self.enterContext(patch.dict(os.environ, {"OPSPILOT_STORAGE": "postgres"}))
        original = db.connect
        name = sql.Identifier("opspilot_test_" + uuid4().hex)
        with original() as conn:
            conn.execute(sql.SQL("CREATE SCHEMA {}").format(name))

        def cleanup():
            with original() as conn:
                conn.execute(sql.SQL("DROP SCHEMA {} CASCADE").format(name))

        def isolated():
            conn = original()
            conn.execute(sql.SQL("SET search_path TO {}").format(name))
            conn.commit()
            return conn

        self.addCleanup(cleanup)
        self.enterContext(patch.object(db, "connect", isolated))
        self.client = self.enterContext(TestClient(main.app))
        self.counts = ingest.import_sample()
        self.alert = history.list_records(source_id="ALR-364742")[0]["record_id"]

    def modify(self, filename, update):
        path = self.directory / filename
        frame = pd.read_csv(path, keep_default_na=False)
        update(frame)
        frame.to_csv(path, index=False)
        ingest.import_sample()

    def ask(self, message, env="dev"):
        response = self.client.post("/api/assistant", json={"message": message, "env": env})
        self.assertEqual(response.status_code, 200, response.text)
        return response.json()

    def test_repeat_import_and_read_without_csv_files(self):
        revision = data.triage_revision()
        self.assertEqual(ingest.import_sample(), self.counts)
        self.assertEqual(data.triage_revision(), revision)
        self.assertEqual(len(history.list_records()), sum(self.counts.values()))
        self.assertEqual(len(history.record_history(self.alert)["versions"]), 1)
        with patch.dict(os.environ, {"OPSPILOT_STORAGE": "csv"}):
            expected = {k: fields.to_records(sample_data.read_csv(k)) for k in fields.FILES}
        with patch.object(sample_data, "DATA_DIR", self.directory / "no-files"):
            for kind in fields.FILES:
                with self.subTest(kind=kind):
                    rows = fields.to_records(data._load(kind))
                    self.assertEqual(len({row["record_uid"] for row in rows}), len(rows))
                    self.assertEqual([{k: v for k, v in row.items()
                                       if k not in ("record_id", "record_uid", "record_version")}
                                      for row in rows], expected[kind])
            self.assertEqual(self.client.get("/api/overview").json()["storage"], "postgres")
            self.assertEqual(len(self.ask("Show ImagePullBackOff alerts on aks-dev01")["sources"]), 4)
            self.assertIn("Likely cause", self.ask("How do we resolve ImagePullBackOff on aks-dev01?")["answer"])

    def test_isolated_cve_assessments_and_preserved_public_metadata(self):
        cve = "CVE-2025-1974"
        rows = history.list_records(source_id=cve)
        public = [r for r in rows if r["record_type"] == "cve"]
        self.assertEqual(len(public), 1)
        assessments = [r for r in rows if r["record_type"] == "cve_assessment"]
        self.assertEqual(len(assessments), 3)
        self.assertTrue(all(r["advisory_record_id"] == public[0]["record_id"] for r in assessments))

        def update(frame):
            frame.loc[(frame.advisory_id == cve) & (frame.cluster_id == "aks-dev01"), "triage_status"] = "Investigating"

        self.modify("vulnerabilities.csv", update)
        for row in rows:
            versions = history.record_history(row["record_id"])["versions"]
            self.assertEqual(len(versions), 2 if row["cluster_id"] == "aks-dev01" else 1)
        self.assertEqual(history.list_records("prod", source_id=cve, cluster="aks-prod01")[0]["status"], "Needs triage")
        (self.directory / "vulnerabilities.csv").unlink()
        ingest.import_sample()
        self.assertEqual(len(history.list_records(kind="cve")), 3)
        self.assertEqual(history.list_records(kind="cve_assessment"), [])
        self.assertEqual(overview()["vulnerabilities"], [])

    def test_public_ids_preserve_history_and_correlated_alerts_share_one_case(self):
        from uuid import UUID
        from app.storage import identifiers

        original = history.list_records(source_id="ALR-364742")[0]
        uid = UUID(original["record_uid"])
        first = self.client.post(f"/api/records/{uid}/triage?env=dev").json()["findings"][0]
        with db.connect() as conn:
            identifiers.install(conn)
        self.assertEqual(self.client.get(f"/api/records/{uid}/history?env=prod").status_code, 404)
        self.assertEqual(self.client.post(f"/api/records/{uuid4()}/triage").status_code, 404)

        def add_alert(frame):
            alert = frame[frame.alert_id == "ALR-364742"].iloc[0].copy()
            alert["alert_id"] = "ALR-999099"
            frame.loc[len(frame)] = alert

        self.modify("alerts.csv", add_alert)
        latest = run_triage("dev", trigger="on_demand", target=self.alert)["findings"][0]
        self.assertEqual(first["investigation_uid"], latest["investigation_uid"])
        self.assertNotEqual(first["run_uid"], latest["run_uid"])
        path = "/api/investigations/" + first["run_uid"]
        self.assertEqual(self.client.get(path + "?env=prod").status_code, 404)
        detail = self.client.get(path + "?env=dev").json()
        self.assertEqual(len(detail["subjects"]), 5)
        self.assertEqual(len({r["record_uid"] for r in detail["subjects"]}), 5)
        self.assertNotIn("ALR-999099", detail["finding"]["alert_ids"])
        self.assertEqual([len(v["alert_ids"]) for v in detail["versions"]], [5, 4])
        saved = self.client.get(f"/api/records/{uid}/history?env=dev").json()
        self.assertEqual(saved["record_id"], self.alert)
        self.assertEqual(saved["record_uid"], str(uid))
        self.assertEqual(len(saved["versions"]), 1)
        self.assertEqual(len(saved["runs"]), 2)

    def test_history_and_reimport_do_not_destroy_evidence(self):
        result = triage_api.triage("dev")
        self.assertEqual(result["findings"][0]["alert_names"], ["ImagePullBackOff"])
        run = history.record_history(self.alert)["runs"][0]
        record = self.client.get("/api/records?source_id=ALR-364742&env=dev&kind=alert").json()[0]
        self.assertEqual(record["latest_run_id"], run["run_id"])
        self.assertEqual(record["triage_status"], "Investigated")
        self.assertEqual({r["source_id"] for r in run["evidence"]},
                         {"ALR-364742", "ALR-520172", "ALR-219629", "ALR-177680", "INC0041169", "CHG004033"})
        for row in run["evidence"]:
            self.assertEqual(history.record_history(row["record_id"])["runs"][0]["run_id"], run["run_id"])
        self.assertEqual(triage_api.triage("all")["engine"], "rules")
        self.assertEqual(len(history.record_history(self.alert)["runs"]), 1)
        result = self.client.post(f"/api/records/{self.alert}/triage?env=dev").json()
        self.assertEqual(len(result["findings"]), 1)
        self.assertEqual(result["findings"][0]["investigation_id"], run["investigation_id"])
        self.assertNotEqual(result["findings"][0]["run_id"], run["run_id"])
        self.assertIn("Likely cause", self.ask("Run fresh triage for ALR-364742")["answer"])
        saved = self.ask("Show triage history for ALR-364742")
        self.assertIn("3 saved triage runs", saved["answer"])
        self.assertEqual(saved["report"]["count"], 3)
        self.assertEqual(saved["report"]["runs"][0]["trigger"], "assistant")
        self.assertIn("scope", self.ask("Run fresh triage for ALR-364742", "prod")["answer"])
        self.assertEqual(self.client.get(f"/api/records/{self.alert}/history?env=prod").status_code, 404)
        self.assertEqual(self.client.post(f"/api/records/{self.alert}/triage?env=prod").status_code, 404)
        self.assertEqual(self.client.get("/api/records?env=prod&source_id=ALR-364742").json(), [])

        def resolve(frame):
            frame.loc[frame.alertname == "ImagePullBackOff", "status"] = "resolved"

        self.modify("alerts.csv", resolve)
        self.assertEqual(history.list_records(source_id="ALR-364742")[0]["triage_status"], "Updated since triage")
        self.assertFalse(triage_api.triage("dev")["findings"])
        saved = self.client.get(f"/api/records/{self.alert}/history?env=dev").json()
        self.assertEqual([v["snapshot"]["status"] for v in saved["versions"]], ["resolved", "firing"])
        self.assertEqual([r["triggered_by"] for r in saved["runs"]], ["assistant", "on_demand", "dashboard"])
        self.assertEqual({r["version"] for r in saved["runs"]}, {1})

    def test_acknowledgment_is_not_a_new_symptom(self):
        def scan():
            return run_triage("dev", trigger="background")["findings"]

        self.assertTrue(scan())
        self.assertEqual(scan(), [])

        def acknowledge(frame):
            frame.loc[frame.alert_id == "ALR-364742", "status"] = "acknowledged"

        self.modify("alerts.csv", acknowledge)
        self.assertEqual(scan(), [])
        image, = run_triage("dev")["findings"]
        self.assertIn("ALR-364742", image["alert_ids"])
        self.assertNotIn("ALR-364742", image["firing_alert_ids"])
        self.assertEqual(len(history.record_history(self.alert)["runs"]), 1)
        self.assertEqual(len(history.record_history(self.alert)["runs"][0]["evidence"]), 6)
        self.assertEqual(len(self.client.get("/api/operations").json()["cases"]), 2)

        def escalate(frame):
            frame.loc[frame.alert_id == "ALR-364742", "severity"] = "critical"

        self.modify("alerts.csv", escalate)
        self.assertEqual(len(scan()), 1)
        self.assertEqual(scan(), [])
        runs = history.record_history(self.alert)["runs"]
        self.assertEqual([r["version"] for r in runs], [3, 1])
        self.assertEqual(runs[0]["finding"]["severity"], "critical")
        self.assertEqual(runs[0]["triggered_by"], "background")

    def test_supervisor_owns_shared_history_and_preserves_handoff(self):
        from app.agents.supervisor import coordination, planner
        from app.agents.supervisor.lifecycle import OWNER

        def handoff(provider, review):
            review.calls += 1
            review.check("timeline", by="deepagents")
            return "HANDOFF"

        provider = providers.Provider("openrouter", "test-only", "openai/test")
        with patch.object(coordination, "_provider", return_value=provider), \
                patch.object(planner, "coordinate", side_effect=handoff) as plan:
            background = run_triage("dev", trigger="background")["findings"]
            self.assertEqual(len(background), 2)
            self.assertEqual(run_triage("dev", trigger="background")["findings"], [])
            image = self.client.get("/api/triage?env=dev").json()["findings"][0]
            plan.assert_called_once()
        self.assertEqual(image["run_uid"], background[0]["run_uid"])
        self.assertEqual(image["supervision"]["outcome"], "review")
        case = next(c for c in self.client.get("/api/operations").json()["cases"]
                    if c["run_uid"] == image["run_uid"])
        self.assertEqual((case["owner"], case["stage"]), (OWNER, "review"))
        reply = self.ask("Run fresh triage for ALR-364742")
        self.assertIn("supervisor_summary", str(reply["trace"]["records"]))
        detail = self.client.get("/api/investigations/" + image["run_uid"]).json()
        self.assertEqual((detail["owner"], detail["stage"]), (OWNER, "review"))
        latest, prior = detail["versions"]
        self.assertEqual(prior["supervision"], image["supervision"])
        self.assertEqual(latest["supervision"]["mode"], "rules")
        self.assertEqual(latest["triggered_by"], "assistant")
        self.assertEqual(latest["supervision"]["checks"][1]["sources"], ["CHG004033", "INC0041169"])
        self.assertEqual(detail["investigation_uid"], image["investigation_uid"])
        focus = dict(env="dev", cluster_id="aks-dev01", focus_id="ALR-364742", focus_run_id=prior["run_id"])
        why = "Why did the supervisor request human review?"
        review = self.client.post("/api/assistant", json=dict(focus, message=why)).json()
        self.assertIn("requested human review", review["answer"])
        self.assertIn("CHG004033", review["answer"])
        self.assertEqual(review["sources"][0]["run_id"], prior["run_id"])
        compared = self.client.post("/api/assistant", json=dict(focus, message="Compare the last two assessments.")).json()
        self.assertIn("no longer requested human review", compared["answer"])
        self.assertEqual([s["run_id"] for s in compared["sources"]], [prior["run_id"], latest["run_id"]])
        focus["focus_run_id"] = latest["run_id"]
        review = self.client.post("/api/assistant", json=dict(focus, message=why)).json()
        self.assertIn("without requesting human review", review["answer"])

    def test_independent_clusters_can_progress_while_same_cluster_reuses_work(self):
        from concurrent.futures import ThreadPoolExecutor
        from threading import Barrier
        from app.storage import operations

        other = history.list_records(source_id="ALR-409445")[0]["record_id"]
        both_running = Barrier(2, timeout=8)
        generate = reasoning._generate

        def observe(groups):
            both_running.wait()
            cases = operations.snapshot()["cases"]
            self.assertEqual({c["cluster_id"] for c in cases}, {"aks-dev01", "ocp-prod01"})
            self.assertTrue(all(c["stage"] == "investigating" for c in cases))
            both_running.wait()
            return generate(groups)

        with patch.object(reasoning, "_generate", side_effect=observe) as analyze, ThreadPoolExecutor(3) as pool:
            jobs = [pool.submit(run_triage, trigger="background", target=target)
                    for target in (self.alert, other, self.alert)]
            results = [job.result()["findings"] for job in jobs]
        self.assertEqual(analyze.call_count, 2)
        self.assertEqual(sorted(map(len, results)), [0, 1, 1])
        self.assertEqual(len(history.record_history(self.alert)["runs"]), 1)
        self.assertEqual(len(operations.snapshot()["cases"]), 2)

    def test_failed_import_and_withdrawn_records(self):
        revision = data.triage_revision()
        path = self.directory / "alerts.csv"
        original = path.read_bytes()
        def duplicate(frame):
            frame.loc[len(frame)] = frame.iloc[0]

        with self.assertRaisesRegex(ValueError, "Duplicate record"):
            self.modify("alerts.csv", duplicate)
        self.assertEqual(data.triage_revision(), revision)
        path.write_bytes(original)
        frame = pd.read_csv(path, keep_default_na=False)
        frame[frame.alert_id != "ALR-364742"].to_csv(path, index=False)
        ingest.import_sample()
        self.assertFalse(history.list_records(source_id="ALR-364742"))
        self.assertFalse(history.record_history(self.alert)["versions"][0]["snapshot"]["present"])
        path.write_bytes(original)
        ingest.import_sample()
        self.assertEqual(history.list_records(source_id="ALR-364742")[0]["record_id"], self.alert)
        self.assertEqual(len(history.record_history(self.alert)["versions"]), 3)

    def test_concurrent_import_during_reasoning_rejects_the_run(self):
        generate = reasoning._generate

        def generate_with_update(groups):
            (self.directory / "as_of.txt").write_text("2026-12-15 23:00:00")
            ingest.import_sample()
            return generate(groups)

        with patch.object(reasoning, "_generate", generate_with_update):
            response = self.client.post("/api/triage/run?env=dev")
        self.assertEqual(response.status_code, 409)
        self.assertFalse(history.record_history(self.alert)["runs"])

    def test_scoped_knowledge_chat_and_explicit_investigation(self):
        self.assertEqual(rag.index(), {"documents": 7, "passages": 13, "embeddings": 0})
        question = "Why is ImagePullBackOff happening on aks-dev01?"
        first = self.ask(question, "all")
        self.assertEqual(first["retrieval"], "bm25")
        trace = first["trace"]
        self.assertEqual(trace["question"], question)
        self.assertIn("unauthorized", trace["search"]["query"])
        self.assertEqual(trace["search"]["categories"], ["access"])
        self.assertEqual(trace["search"]["environment"], "dev")
        self.assertEqual(trace["calls"], [])
        self.assertEqual(len(trace["records"][0]["records"]), 4)
        self.assertTrue(all(r["bm25"]["score"] > 0 and "semantic" not in r for r in trace["search"]["ranking"]))
        self.assertNotIn("CASE-102", str(trace))
        self.assertEqual(first["cluster_id"], "aks-dev01")
        report = first["report"]
        self.assertEqual(report["kind"], "investigation")
        self.assertEqual(report["title"], "Registry access issue suspected")
        self.assertEqual(report["environment"], "dev")
        self.assertEqual([e["at"][11:16] for e in report["timeline"]], ["20:24", "20:54", "21:05", "21:10"])
        self.assertIn("Planned end", report["timeline"][1]["text"])
        self.assertIn("P3", report["timeline"][-1]["text"])
        self.assertTrue(first["sources"][report["triage"] - 1]["finding"]["steps"])
        self.assertEqual([row["namespace"] for row in first["sources"][report["alerts"] - 1]["records"]],
                         ["payments", "search", "orders", "catalog"])
        self.assertTrue(report["steps"])
        self.assertIn("CHG004033", first["answer"])
        self.assertIn("INC0041169", first["answer"])
        self.assertIn("Registry authentication", first["answer"])
        self.assertTrue(all(s["cluster_id"] == "aks-dev01" for s in first["sources"] if s["kind"] != "knowledge"))
        self.assertTrue(all("cluster_id" not in doc for doc in trace["passages"]))
        self.assertTrue(all(f"[{n}]" in first["answer"] for n in range(1, len(first["sources"]) + 1)))
        followup = {"env": "all", "cluster_id": first["cluster_id"],
                    "history": [{"role": "user", "content": question}]}
        for message, match in (("How can we resolve this?", "Recovery after access"),
                               ("Have we seen this before?", "CASE-101")):
            result = self.client.post("/api/assistant", json={**followup, "message": message}).json()
            self.assertIn(match, result["answer"])
            self.assertEqual(result["report"]["timeline"], [])
            if "resolve" in message:
                self.assertEqual(result["report"]["kind"], "recovery")
                self.assertIn("kubectl get events --namespace payments", result["report"]["example"])
            else:
                self.assertEqual(result["report"]["kind"], "comparison")
                self.assertNotIn("example", result["report"])
                case = result["sources"][result["report"]["summary"]["sources"][0] - 1]
                self.assertEqual((case["type"], case["platform"], case["environment"]), ("case", "aks", "dev"))
                self.assertNotIn("cluster_id", case)
            self.assertNotIn("CASE-102", result["answer"])
            self.assertTrue(any(s.get("excerpt") for s in result["sources"]))
        self.assertEqual(len(history.record_history(self.alert)["runs"]), 1)
        response = self.client.post("/api/assistant", json={**followup, "message": "Run fresh triage for ALR-364742"})
        self.assertIn("Saved fresh triage run", response.json()["answer"])
        runs = history.record_history(self.alert)["runs"]
        self.assertEqual(len(runs), 2)
        self.assertEqual(runs[0]["finding"]["knowledge"][0]["document"], "image-pull.md")
        rejected = self.ask(question, "prod")
        self.assertEqual(rejected["sources"], [])
        self.assertEqual(rejected["trace"]["records"], [])
        self.assertNotIn("search", rejected["trace"])
        self.assertEqual(self.ask("Restart the ImagePullBackOff pods")["sources"], [])
        passages, _ = rag.search("ImagePullBackOff unauthorized", "aks", "test", kind="case")
        self.assertTrue(passages)
        self.assertEqual({p["document"] for p in passages}, {"case-tag.md"})
        self.assertEqual(rag.search("registry", "all", "all", kind="case")[0], [])

    def test_other_clusters_followup_skips_triage_and_preserves_the_investigation(self):
        rag.index()
        question = "Why is ImagePullBackOff happening on aks-dev01?"
        first = self.ask(question, "all")
        history_turns = [{"role": "user", "content": question}, {"role": "assistant", "content": first["answer"]}]
        payload = {"env": first["env"], "cluster_id": first["cluster_id"], "history": history_turns,
                   "message": "Is this issue happening in other clusters?"}
        with patch.object(triage_api, "get_triage") as triage, patch.object(rag, "image_passages") as search, \
                patch.object(providers, "current") as provider:
            reply = self.client.post("/api/assistant", json=payload).json()
            triage.assert_not_called()
            search.assert_not_called()
            provider.assert_not_called()
        self.assertEqual(reply["answer"], "I found no active ImagePullBackOff alerts on the 11 other clusters in this snapshot.")
        self.assertIsNone(reply["report"])
        self.assertEqual(reply["sources"], [])
        self.assertEqual(reply["cluster_id"], "aks-dev01")
        self.assertNotIn("aks-dev01", reply["trace"]["checked_clusters"])
        self.assertEqual(len(reply["trace"]["checked_clusters"]), 11)
        self.assertFalse(reply["trace"]["calls"])
        history_turns.extend([{"role": "user", "content": payload["message"]},
                              {"role": "assistant", "content": reply["answer"]}])
        recovery = self.client.post("/api/assistant", json={**payload, "message": "How can we resolve this?"}).json()
        self.assertEqual(recovery["report"]["kind"], "recovery")
        self.assertEqual(recovery["cluster_id"], "aks-dev01")
        self.assertEqual(len(history.record_history(self.alert)["runs"]), 1)

    def test_other_cluster_matches_respect_environment_and_active_status(self):
        def add_peers(frame):
            original = frame[frame.alert_id == "ALR-364742"].iloc[0]
            for number, (cid, status) in enumerate([("eks-dev01", "acknowledged"), ("ocp-dev01", "resolved"),
                                                     ("aks-prod01", "firing")], start=1):
                row = original.copy()
                row["alert_id"], row["cluster_id"] = f"ALR-99900{number}", cid
                row["environment"], row["status"] = cid.split("-")[1][:-2], status
                frame.loc[len(frame)] = row

        self.modify("alerts.csv", add_peers)
        request = {"env": "dev", "cluster_id": "aks-dev01", "message": "Is it happening elsewhere?",
                   "history": [{"role": "user", "content": "Run fresh triage for ALR-364742"}]}
        reply = self.client.post("/api/assistant", json=request).json()
        self.assertEqual([s["cluster_id"] for s in reply["sources"]], ["eks-dev01"])
        self.assertIn("eks-dev01", reply["answer"])
        self.assertNotIn("aks-prod01", str(reply))
        self.assertEqual(len(reply["trace"]["checked_clusters"]), 3)
        fleet = self.client.post("/api/assistant", json={**request, "env": "all"}).json()
        self.assertEqual({s["cluster_id"] for s in fleet["sources"]}, {"eks-dev01", "aks-prod01"})
        self.assertFalse(history.record_history(self.alert)["runs"])

    def test_trace_retention_is_opt_in_and_independent_of_triage(self):
        revision = data.triage_revision()
        self.assertIsNone(self.ask("Cluster health")["trace"]["id"])
        with db.connect() as conn:
            self.assertEqual(conn.execute("SELECT count(*) AS n FROM assistant_traces").fetchone()["n"], 0)
        with patch.dict(os.environ, {"OPSPILOT_SAVE_TRACES": "1"}):
            reply = self.client.post("/api/assistant", json={
                "env": "dev", "message": "Health for aks-dev01",
                "history": [{"role": "user", "content": "Earlier chat text"}],
            }).json()
            with db.connect() as conn:
                row = conn.execute("SELECT * FROM assistant_traces").fetchone()
                self.assertEqual(row["trace_id"], reply["trace"]["id"])
                self.assertNotIn("Earlier chat text", str(row))
                self.assertNotIn("ocp-dev01", str(row))
                conn.execute("DROP TABLE assistant_traces")
            with self.assertLogs("app.observability.tracing", level="WARNING"):
                self.assertIsNone(self.ask("Cluster health")["trace"]["id"])
        self.assertEqual(data.triage_revision(), revision)

    def test_langchain_refresh_reuses_vectors_and_rolls_back_failed_publication(self):
        corpus = self.directory / "knowledge"
        path = corpus / "runbooks" / "example.md"
        path.parent.mkdir(parents=True)
        header = "# Pulls\nrunbook | aks | all | access | ImagePullBackOff | container_registry\n"
        path.write_text(header + "## [diagnosis] Inspect\nCheck events.\n## [recovery] Restore\nVerify access.")
        with patch.dict(os.environ, {"OPENAI_API_KEY": "test-only"}), patch.object(
                providers.Provider, "embed", side_effect=lambda texts: [[1.] * 1536 for _ in texts]) as embed:
            self.assertEqual(rag.index(corpus, keywords_only=True)["embeddings"], 0)
            embed.assert_not_called()
            self.assertEqual(rag.index(corpus)["embeddings"], 2)
            self.assertEqual(len(embed.call_args.args[0]), 2)
            embed.reset_mock()
            path.write_text(path.read_text().replace("[recovery]", "[verification]"))
            self.assertEqual(rag.index(corpus)["embeddings"], 2)
            embed.assert_not_called()
            with db.connect() as conn:
                before = conn.execute("SELECT chunk_id, section_type FROM knowledge_chunks ORDER BY chunk_id").fetchall()
            self.assertEqual({r["section_type"] for r in before}, {"diagnosis", "verification"})
            path.write_text(header + "## [diagnosis] Inspect\nCheck new events.")
            embed.side_effect = TimeoutError()
            with self.assertRaises(TimeoutError):
                rag.index(corpus)
            with db.connect() as conn:
                self.assertEqual(conn.execute("SELECT chunk_id, section_type FROM knowledge_chunks ORDER BY chunk_id").fetchall(), before)
            embed.side_effect = lambda texts: [[1.] * 1536 for _ in texts]
            self.assertEqual(rag.index(corpus), {"documents": 1, "passages": 1, "embeddings": 1})
            self.assertEqual(len(embed.call_args.args[0]), 1)
            path.unlink()
            with self.assertRaisesRegex(ValueError, "empty corpus"):
                rag.index(corpus)
            with db.connect() as conn:
                self.assertEqual(conn.execute("SELECT excerpt FROM knowledge_chunks").fetchone()["excerpt"],
                                 "Check new events.")

    def test_image_signals_and_requested_sections_guide_bm25(self):
        rag.index(keywords_only=True)
        for symptoms, expected in (
            ("pull secret not found", {"access"}), ("FailedToRetrieveImagePullSecret", {"access"}),
            ("manifest unknown", {"manifest"}), ("denied and manifest unknown", {"access", "manifest"}),
            ("not found", {"access", "manifest"}),
        ):
            with self.subTest(symptoms=symptoms):
                trace = {}
                rows, mode = rag.image_passages("Why?", symptoms, "aks-dev01", "dev", kind="runbook", trace=trace)
                self.assertEqual(mode, "bm25")
                self.assertEqual({row["category"] for row in rows}, expected)
                self.assertEqual(rows[0]["section_type"], "diagnosis")
                self.assertEqual(trace["filters"]["alert_name"], ["all", "ImagePullBackOff"])
                self.assertEqual([r["id"] for r in trace["ranking"][:5]],
                                 ["knowledge:" + p["chunk_id"] for p in rows])
        result = self.ask("How do I confirm recovery for ImagePullBackOff on aks-dev01?")
        self.assertEqual(result["trace"]["search"]["preferred_section"], "verification")
        self.assertEqual(result["trace"]["passages"][0]["section_type"], "recovery")
        self.assertIn("become Ready", result["answer"])

    def test_pgvectorstore_and_keyword_scope_match_before_ranking(self):
        corpus = self.directory / "knowledge"
        folder = corpus / "runbooks"
        folder.mkdir(parents=True)
        scopes = ["aks | dev | access | ImagePullBackOff | container_registry",
                  "all | all | access | ImagePullBackOff | container_registry",
                  "aks | dev | access | OtherAlert | container_registry",
                  "aks | dev | access | ImagePullBackOff | other_component",
                  "aks | dev | manifest | ImagePullBackOff | container_registry",
                  "ocp | dev | access | ImagePullBackOff | container_registry"]
        scopes.extend(["aks | test | access | ImagePullBackOff | container_registry"] * 12)
        for i, scope in enumerate(scopes):
            name = "applicable" if i < 2 else "irrelevant"
            (folder / f"{i}.md").write_text(f"# {name}\nrunbook | {scope}\n## [diagnosis] Inspect\n"
                                            "ImagePullBackOff unauthorized.")

        def vectors(texts):
            return [[0., 1.] + [0.] * 1534 if "applicable" in text else [1.] + [0.] * 1535 for text in texts]

        with patch.dict(os.environ, {"OPENAI_API_KEY": "test-only"}), patch.object(
                providers.Provider, "embed", side_effect=vectors):
            rag.index(corpus)
            retriever = rag.HybridRetriever(platform="aks", environment="dev", kind="runbook",
                                            categories=["access"], alert_name="ImagePullBackOff",
                                            component="container_registry")
            trace = {}
            docs = retriever.invoke("ImagePullBackOff unauthorized", trace=trace)
            self.assertTrue(all(isinstance(d, Document) for d in docs))
            self.assertEqual({d.metadata["document"] for d in docs}, {"0.md", "1.md"})
            self.assertEqual(trace["mode"], "hybrid")
            self.assertEqual(len(trace["ranking"]), 2)
            for row in trace["ranking"]:
                self.assertIn("bm25", row)
                self.assertIn("semantic", row)
            with patch.object(PGVectorStore, "similarity_search_with_score", side_effect=TimeoutError()) as call:
                fallback = retriever.invoke("ImagePullBackOff unauthorized", trace=trace)
                call.assert_called_once()
                self.assertEqual(trace["mode"], "bm25")
                self.assertEqual({d.id for d in fallback}, {d.id for d in docs})

    def test_hybrid_search_and_hosted_failure_fallback(self):
        # Exercise PostgreSQL vector distance and BM25 without sending data outside the test.
        def fixture_vectors(texts):
            return [[1., 0.] + [0.] * 1534 if "unauthorized" in text else [0., 1.] + [0.] * 1534
                    for text in texts]

        with patch.dict(os.environ, {"OPENAI_API_KEY": "test-only"}), patch.object(
                providers.Provider, "embed", side_effect=fixture_vectors) as embed:
            self.assertEqual(rag.index()["embeddings"], 13)
            self.assertEqual(rag.index()["embeddings"], 13)
            self.assertEqual(embed.call_count, 1)
            passages, mode = rag.search("unauthorized", "aks", "dev", categories=["access"])
            self.assertEqual(mode, "hybrid")
            self.assertEqual({r["document"] for r in passages[:2]}, {"image-pull.md", "case-registry.md"})
            with patch("app.agents.assistant.guidance._gpt", side_effect=ValueError("invalid response")), patch.object(
                    reasoning, "_llm_reason", return_value=None):
                result = self.ask("Why is ImagePullBackOff happening on aks-dev01?")
                self.assertEqual(result["engine"], "retrieval")
                self.assertEqual(result["retrieval"], "hybrid")
            with patch.dict(os.environ, {"LLM_PROVIDER": "openrouter", "OPENROUTER_API_KEY": "router-test"}):
                embed.reset_mock()
                self.assertEqual(rag.index()["embeddings"], 13)
                embed.assert_not_called()
                with patch.dict(os.environ, {"EMBEDDING_MODEL": "another/model"}):
                    self.assertEqual(rag.search("registry", "aks", "dev")[1], "bm25")
                    embed.assert_not_called()
                    self.assertEqual(rag.index()["embeddings"], 13)
                    self.assertEqual(len(embed.call_args.args[0]), 13)
                    self.assertEqual(rag.search("registry", "aks", "dev")[1], "hybrid")
                rag.index()
            embed.side_effect = TimeoutError()
            rows, mode = rag.search("unauthorized", "aks", "dev")
            self.assertTrue(rows)
            self.assertEqual(mode, "bm25")

    def test_openrouter_investigation_and_history(self):
        def respond(prompt):
            if isinstance(prompt, str):
                from unittest.mock import Mock
                finding = Mock()
                finding.model_dump.return_value = {
                    "index": 0, "title": "Registry issue", "likely_cause": "Check registry permissions.",
                    "impact": "Image pulls failed.", "steps": ["Verify identity."], "confidence": "medium",
                }
                return Mock(findings=[finding])
            return CitedAnswer(
                summary=Claim(text="Pulls were denied.", sources=[1]),
                assessment=Claim(text="Access may be missing.", sources=[5, 1]),
                steps=[Claim(text="Check registry permissions.", sources=[5])])

        with patch.dict(os.environ, {"LLM_PROVIDER": "openrouter", "OPENROUTER_API_KEY": "router-test"}), patch(
                "langchain_openai.ChatOpenAI") as chat, patch("langchain_openai.OpenAIEmbeddings") as embeddings:
            embeddings.return_value.chunk_size = 100
            embeddings.return_value.client.create.side_effect = lambda input, **kw: SimpleNamespace(
                usage=None, data=[SimpleNamespace(index=i, embedding=[1.] + [0.] * 1535) for i in range(len(input))])
            invoke = chat.return_value.with_structured_output.return_value.invoke
            invoke.side_effect = lambda prompt: dict(parsed=respond(prompt), parsing_error=None,
                raw=SimpleNamespace(usage_metadata={"total_tokens": 123}, response_metadata={}))
            rag.index()
            with patch.dict(os.environ, {"OPSPILOT_SAVE_TRACES": "1"}):
                result = self.ask("Run fresh triage for ALR-364742")
            self.assertEqual(result["engine"], "openrouter")
            self.assertEqual(result["model"], "openai/gpt-5.4-mini")
            self.assertEqual(result["retrieval"], "hybrid")
            self.assertEqual([s["kind"] for s in result["sources"]],
                             ["alert", "knowledge", "incident", "change", "triage"])
            report = result["report"]
            self.assertEqual(report["kind"], "investigation")
            self.assertEqual(report["steps"][0]["sources"], [2])
            self.assertEqual(report["assessment"]["sources"], [2, 1])
            self.assertTrue(result["sources"][report["triage"] - 1]["triggered_now"])
            trace = result["trace"]
            self.assertEqual([c["purpose"] for c in trace["calls"]], ["embedding", "triage", "embedding", "answer"])
            self.assertEqual(trace["calls"][-1]["total_tokens"], 123)
            self.assertNotIn("cost_usd", trace["calls"][-1])
            self.assertEqual(trace["citations"], [s["id"] for s in result["sources"]])
            self.assertEqual(trace["passages"][0]["id"], trace["citations"][1])
            self.assertGreater(len(trace["passages"]), 1)
            supplied = json.loads(invoke.call_args.args[0][1][1])["evidence"]
            self.assertEqual(list(supplied.values()), trace["records"] + trace["passages"])
            for r in trace["search"]["ranking"]:
                self.assertAlmostEqual(r["rrf"], 1 / (60 + r["bm25"]["rank"]) + 1 / (60 + r["semantic"]["rank"]))
                self.assertAlmostEqual(r["semantic"]["score"], 1)
            with db.connect() as conn:
                saved_trace = conn.execute("SELECT * FROM assistant_traces WHERE trace_id=%s", (trace["id"],)).fetchone()
            self.assertEqual(saved_trace["trace"], {k: v for k, v in trace.items() if k != "id"})
            self.assertEqual(saved_trace["answer"], result["answer"])
            saved = history.record_history(self.alert)["runs"][0]
            self.assertEqual(saved["engine"], "openrouter")
            self.assertEqual(saved["model"], result["model"])
            self.assertNotIn("router-test", str(saved) + str(result))
            for factory in [chat, embeddings]:
                for call in factory.call_args_list:
                    self.assertEqual(call.kwargs["base_url"], "https://openrouter.ai/api/v1")
                    self.assertEqual(call.kwargs["api_key"], "router-test")

    def test_operations_tracks_real_work_and_counts_investigations_once(self):
        from app.storage import operations
        generate = reasoning._generate

        def observe(groups):
            case, = operations.snapshot()["cases"]
            self.assertEqual(case["stage"], "investigating")
            self.assertEqual(case["alerts"], 4)
            return generate(groups)

        with patch.object(reasoning, "_generate", side_effect=observe):
            for _ in range(2):
                run = run_triage("dev", trigger="on_demand", target=self.alert)["findings"][0]
        result = self.client.get("/api/operations").json()
        self.assertFalse(result["live"])
        case, = result["cases"]
        self.assertEqual((case["stage"], case["run_id"]), ("triaged", run["run_id"]))
        self.assertTrue(case["recent"])
        with patch.object(reasoning, "_generate", side_effect=RuntimeError("test failure")):
            with self.assertRaises(RuntimeError):
                run_triage("dev", trigger="on_demand", target=self.alert)
        self.assertEqual(operations.snapshot()["cases"][0]["stage"], "triaged")
        path = self.directory / "alerts.csv"
        frame = pd.read_csv(path, keep_default_na=False)
        frame[frame.alert_id != "ALR-364742"].to_csv(path, index=False)
        ingest.import_sample()
        self.assertEqual(operations.snapshot()["cases"], [])
        self.assertEqual(len(history.record_history(self.alert)["runs"]), 2)

    def test_monitor_reports_no_change_failures_and_late_completions(self):
        from app.storage import activity
        from app.workers import monitor

        def status():
            return self.client.get("/api/activity").json()["monitor"]

        self.assertEqual(status()["status"], "No scans reported")
        with patch.object(monitor, "run_triage", return_value={"alerts_considered": 9, "findings": []}):
            monitor.scan(once=True)
        good = status()
        self.assertEqual(good["status"], "One-time scan complete")
        self.assertEqual((good["alerts_checked"], good["findings_saved"]), (9, 0))
        previous = activity.start_scan(False)
        current = activity.start_scan(False)
        activity.finish_scan(previous, {"alerts_considered": 3, "findings": []})
        self.assertEqual(status()["status"], "Investigating")
        activity.finish_scan(current)
        self.assertEqual(status()["last_success_at"], good["last_success_at"])
        self.assertEqual(status()["status"], "Scan failed")
        activity.start_scan(False)
        with db.connect() as conn:
            conn.execute("UPDATE monitor_status SET started_at = now() - interval '10 minutes'")
        self.assertEqual(status()["status"], "No recent signal")

    def test_saved_investigation_is_scoped_versioned_and_verifies_only_fresh_resolution(self):
        first = triage_api.triage("dev")["findings"][0]
        second = run_triage("dev", trigger="on_demand", target=self.alert)["findings"][0]
        url = f"/api/investigations/{first['run_id']}"
        self.assertEqual(self.client.get(url + "?env=prod").status_code, 404)
        run = self.client.get(url + "?env=dev").json()
        self.assertEqual(run["status"], "Recommendation ready")
        self.assertEqual([v["run_id"] for v in run["versions"]], [second["run_id"], first["run_id"]])
        subjects = [e["snapshot"] for e in run["evidence"] if e["role"] == "subject"]
        self.assertEqual({r["source_id"] for r in subjects}, set(first["alert_ids"]))
        self.assertEqual(self.client.get("/api/activity").json()["runs"][0]["run_id"], second["run_id"])

        def resolve(frame):
            frame.loc[frame.alert_id.isin(first["alert_ids"]), "status"] = "resolved"

        self.modify("alerts.csv", resolve)
        changed = self.client.get(url).json()
        self.assertEqual(changed["status"], "Review required")
        self.assertTrue(all(e["snapshot"]["status"] == "firing" for e in changed["evidence"] if e["role"] == "subject"))
        (self.directory / "as_of.txt").write_text("2026-12-15 23:30:00")
        ingest.import_sample()
        self.assertEqual(self.client.get(url).json()["status"], "Verified")

    def test_focus_on_a_saved_run_outside_ranked_findings(self):
        alert = history.list_records(source_id="ALR-842411")[0]
        finding = run_triage("dev", trigger="on_demand", target=alert["record_id"])["findings"][0]
        payload = dict(message="Explain triage and next steps for ALR-842411 on aks-dev01",
                       env="dev", cluster_id="aks-dev01", focus_id="ALR-842411", focus_run_id=finding["run_id"])
        result = self.client.post("/api/assistant", json=payload).json()
        self.assertEqual(result["sources"][0]["run_id"], finding["run_id"])
        payload["focus_run_id"] = 999999
        self.assertIn("does not match", self.client.post("/api/assistant", json=payload).json()["answer"])
        payload.update(focus_run_id=finding["run_id"], message="Run fresh triage")
        fresh = self.client.post("/api/assistant", json=payload).json()["sources"][0]
        self.assertTrue(fresh["triggered_now"])
        self.assertGreater(fresh["run_id"], finding["run_id"])
        self.assertEqual(len(history.record_history(self.alert, "dev")["runs"]), 0)

    def test_investigation_chat_targets_only_the_selected_assessment(self):
        case = run_triage("dev", trigger="on_demand", target=self.alert)["findings"][0]
        focus = dict(cluster_id="aks-dev01", env="all", focus_id="ALR-364742", focus_run_id=case["run_id"])

        def ask(message, **overrides):
            response = self.client.post("/api/assistant", json={**focus, "message": message, **overrides})
            self.assertEqual(response.status_code, 200, response.text)
            return response.json()

        compare = "What changed since the previous assessment?"
        self.assertIn("no earlier assessment", ask(compare)["answer"])
        self.assertFalse(ask(compare, focus_id="ALR-842411")["sources"])
        self.assertFalse(ask("Run fresh triage", focus_run_id=999999)["sources"])
        self.assertFalse(ask("Run fresh triage", focus_id="ALR-842411")["sources"])
        self.assertFalse(ask("Run fresh triage for all alerts")["sources"])
        reply = ask("Run fresh triage.", history=[dict(role="user", content="Tell me about ALR-842411")])
        new = next(s for s in reply["sources"] if s.get("triggered_now"))
        self.assertGreater(new["run_id"], case["run_id"])
        self.assertIn("newer assessment", ask("Run fresh triage")["answer"])
        self.assertIn("no earlier assessment", ask(compare)["answer"])
        diff = ask(compare, focus_run_id=new["run_id"])
        self.assertEqual(diff["trace"]["route"], "assessment_comparison")
        self.assertEqual([s["run_id"] for s in diff["sources"]], [case["run_id"], new["run_id"]])
        self.assertIn("No change", diff["answer"])
        self.assertEqual(len(history.record_history(self.alert, "dev")["runs"]), 2)

    def test_cited_guidance_uses_selected_run_until_fresh_triage_is_requested(self):
        rag.index(keywords_only=True)
        triage_api.triage("dev")
        saved = run_triage("dev", trigger="on_demand", target=self.alert)["findings"][0]
        payload = dict(message="Why is ImagePullBackOff happening for ALR-364742 on aks-dev01?",
                       env="dev", cluster_id="aks-dev01", focus_id="ALR-364742", focus_run_id=saved["run_id"])

        def source():
            result = self.client.post("/api/assistant", json=payload).json()
            return next(s for s in result["sources"] if s["kind"] == "triage")

        self.assertEqual(source()["run_id"], saved["run_id"])
        payload["message"] = "How can we resolve this?"
        recovery = self.client.post("/api/assistant", json=payload).json()
        self.assertEqual(recovery["report"]["kind"], "recovery")
        # Recovery may cite only runbooks. Inspect the evidence actually selected.
        runs = [r["run_id"] for r in recovery["trace"]["records"] if r["kind"] == "triage"]
        self.assertEqual(runs, [saved["run_id"]])
        payload["message"] = "Run fresh triage for ALR-364742"
        new = source()
        self.assertTrue(new["triggered_now"])
        self.assertGreater(new["run_id"], saved["run_id"])

    def test_knowledge_only_reports_matching_reviewed_index_entries(self):
        rag.index(keywords_only=True)
        library = self.client.get("/api/knowledge").json()
        self.assertTrue(library["passages"])
        self.assertTrue(all(p["indexed"] and not p["embedded"] for p in library["passages"]))
        with db.connect() as conn:
            conn.execute("UPDATE knowledge_chunks SET component = 'obsolete'")
        self.assertFalse(any(p["indexed"] for p in self.client.get("/api/knowledge").json()["passages"]))

    def test_local_sample_review_delegates_to_scoped_supervisor(self):
        finding, = run_triage("dev", target=self.alert, trigger="on_demand")["findings"]
        origin = "http://127.0.0.1:8000"
        local = self.enterContext(TestClient(main.app, base_url=origin, client=("127.0.0.1", 4000)))
        headers = {"Origin": origin, "X-OpsPilot-Review": "local"}
        url = "/api/investigations/" + finding["run_uid"]
        self.assertNotIn("manual", local.get(url).json()["review_options"])
        data = dict(action="recheck", choice="timeline", previous=0)
        response = local.post(url + "/review", headers=headers, json=data)
        self.assertEqual(response.status_code, 200, response.text)
        latest = local.get("/api/investigations/" + response.json()["run_uid"]).json()
        self.assertEqual(latest["investigation_uid"], finding["investigation_uid"])
        step = latest["finding"]["supervision"]["checks"][0]
        self.assertEqual((step["check"], step["selected_by"]), ("timeline", "Local operator"))
        self.assertEqual(local.post(url + "/review", headers=headers, json=data).status_code, 409)
