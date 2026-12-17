import os
import shutil
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event
from unittest.mock import patch

from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient

from app import data, main


class SampleDataTest(unittest.TestCase):
    def setUp(self):
        directory = self.enterContext(TemporaryDirectory(prefix="opspilot-test-"))
        self.directory = Path(directory)
        for source in data.DATA_DIR.iterdir():
            if source.suffix == ".csv" or source.name == "as_of.txt":
                shutil.copy2(source, self.directory)
        self.enterContext(patch.object(data, "DATA_DIR", self.directory))
        self.enterContext(patch.dict(os.environ, {"ANTHROPIC_API_KEY": ""}))
        main._triage_cache.clear()
        self.addCleanup(main._triage_cache.clear)


class TriageCacheTests(SampleDataTest):
    def test_resolving_alerts_refreshes_triage_without_manual_run(self):
        before = main.triage("all")
        self.assertTrue(before["findings"])
        alerts = data.alerts()
        alerts["status"] = "resolved"
        alerts.to_csv(self.directory / "alerts.csv", index=False)

        self.assertEqual(main.overview("all")["kpis"]["firing_alerts"], 0)
        self.assertEqual(main.triage("all")["findings"], [])

    def test_each_triage_input_invalidates_the_cache(self):
        with patch.object(main, "run_triage", return_value={"findings": []}) as run:
            for filename in ("alerts.csv", "incidents.csv", "changes.csv", "as_of.txt"):
                with self.subTest(filename=filename):
                    main._triage_cache.clear()
                    run.reset_mock()
                    main.triage("all")
                    main.triage("all")
                    self.assertEqual(run.call_count, 1)
                    path = self.directory / filename
                    path.write_bytes(path.read_bytes() + b"\n")
                    main.triage("all")
                    self.assertEqual(run.call_count, 2)

    def test_removing_the_sample_clock_invalidates_the_cache(self):
        with patch.object(main, "run_triage", return_value={"findings": []}) as run:
            main.triage("all")
            (self.directory / "as_of.txt").unlink()
            main.triage("all")
            self.assertEqual(run.call_count, 2)

    def test_time_dependent_results_expire_even_without_file_changes(self):
        (self.directory / "as_of.txt").unlink()
        with patch.object(main, "run_triage", return_value={"findings": []}) as run:
            with patch.object(main, "monotonic", return_value=0):
                main.triage("all")
                main.triage("all")
            self.assertEqual(run.call_count, 1)
            with patch.object(main, "monotonic", return_value=main.TRIAGE_CACHE_SECONDS + 1):
                main.triage("all")
            self.assertEqual(run.call_count, 2)

    def test_manual_run_bypasses_cache_and_environments_stay_separate(self):
        with patch.object(main, "run_triage", side_effect=lambda env: {"env": env}) as run:
            self.assertEqual(main.triage("prod"), {"env": "prod"})
            self.assertEqual(main.triage("dev"), {"env": "dev"})
            main.triage("prod")
            self.assertEqual(run.call_count, 2)
            main.triage_run("prod")
            self.assertEqual(run.call_count, 3)

    def test_changes_during_analysis_are_rejected_and_not_cached(self):
        def change_during_run(_env):
            path = self.directory / "alerts.csv"
            path.write_bytes(path.read_bytes() + b"\n")
            return {"findings": []}

        with patch.object(main, "run_triage", side_effect=change_during_run):
            with self.assertRaises(HTTPException) as error:
                main.triage("all")
        self.assertEqual(error.exception.status_code, 409)
        self.assertNotIn("all", main._triage_cache)
        self.assertTrue(main.triage("all")["findings"])

    def test_concurrent_requests_share_one_run_for_the_same_environment(self):
        started, release = Event(), Event()

        def slow_run(_env):
            started.set()
            if not release.wait(timeout=5):
                raise TimeoutError("Test did not release triage")
            return {"findings": []}

        with patch.object(main, "run_triage", side_effect=slow_run) as run:
            with ThreadPoolExecutor(max_workers=2) as executor:
                first = executor.submit(main.triage, "prod")
                try:
                    self.assertTrue(started.wait(timeout=5))
                    second = executor.submit(main.triage, "prod")
                finally:
                    release.set()
                self.assertEqual(first.result(timeout=5), second.result(timeout=5))
            self.assertEqual(run.call_count, 1)


class ApiTests(SampleDataTest):
    def setUp(self):
        super().setUp()
        self.client = self.enterContext(TestClient(main.app))

    def test_dashboard_endpoints_and_alert_counts_for_every_environment(self):
        for env in ("all", *data.ENVS):
            with self.subTest(env=env):
                overview = self.client.get("/api/overview", params={"env": env})
                alerts = self.client.get("/api/alerts", params={"env": env})
                triage = self.client.get("/api/triage", params={"env": env})
                self.assertEqual(overview.status_code, 200)
                self.assertEqual(alerts.status_code, 200)
                self.assertEqual(triage.status_code, 200)
                rows = alerts.json()
                self.assertTrue(all(a["status"] in ("firing", "acknowledged") for a in rows))
                firing = sum(a["status"] == "firing" for a in rows)
                self.assertEqual(overview.json()["kpis"]["firing_alerts"], firing)
                self.assertEqual(triage.json()["alerts_considered"], firing)
                self.assertEqual(triage.json()["engine"], "rules")
                if env != "all":
                    self.assertTrue(all(a["environment"] == env for a in rows))
                    self.assertTrue(all(f["environment"] == env for f in triage.json()["findings"]))
                for endpoint in ("incidents", "changes"):
                    self.assertEqual(self.client.get(f"/api/{endpoint}", params={"env": env}).status_code, 200)

    def test_only_firing_and_acknowledged_alerts_are_active(self):
        alerts = data.alerts()
        for index, status in enumerate(("resolved", "pending", "acknowledged", "firing")):
            alerts.loc[index, "status"] = status
        alerts.to_csv(self.directory / "alerts.csv", index=False)
        rows = self.client.get("/api/alerts").json()
        ids = {row["alert_id"] for row in rows}
        self.assertNotIn(alerts.loc[0, "alert_id"], ids)
        self.assertNotIn(alerts.loc[1, "alert_id"], ids)
        self.assertIn(alerts.loc[2, "alert_id"], ids)
        self.assertIn(alerts.loc[3, "alert_id"], ids)

    def test_invalid_environments_are_rejected_before_triage_runs(self):
        with patch.object(main, "run_triage") as run:
            for endpoint in ("overview", "alerts", "incidents", "changes", "triage"):
                self.assertEqual(self.client.get(f"/api/{endpoint}?env=invalid").status_code, 422)
            self.assertEqual(self.client.post("/api/triage/run?env=invalid").status_code, 422)
            run.assert_not_called()


class FrontendServingTests(unittest.TestCase):
    def setUp(self):
        directory = Path(self.enterContext(TemporaryDirectory(prefix="opspilot-static-test-")))
        self.root = directory / "dist"
        self.root.mkdir()
        (self.root / "index.html").write_text("<html>OpsPilot test</html>")
        (self.root / "logo.svg").write_text("<svg></svg>")
        self.outside = directory / "outside.txt"
        self.outside.write_text("must stay private")
        self.enterContext(patch.object(main, "DIST", self.root))
        app = FastAPI()
        app.add_api_route("/{path:path}", main.spa, methods=["GET"])
        self.client = self.enterContext(TestClient(app))

    def test_assets_and_client_routes_still_work(self):
        for route in ("/", "/triage", "/clusters/ocp-prod01"):
            response = self.client.get(route)
            self.assertEqual(response.status_code, 200)
            self.assertIn("OpsPilot test", response.text)
        self.assertEqual(self.client.get("/logo.svg").text, "<svg></svg>")

    def test_encoded_directory_traversal_cannot_read_outside_dist(self):
        for route in ("/%2e%2e/outside.txt", "/%2e%2e%2foutside.txt", "/nested/%2e%2e/%2e%2e/outside.txt"):
            with self.subTest(route=route):
                response = self.client.get(route)
                self.assertEqual(response.status_code, 404)
                self.assertNotIn("must stay private", response.text)

    def test_absolute_paths_are_rejected(self):
        with self.assertRaises(HTTPException) as error:
            main.spa(str(self.outside))
        self.assertEqual(error.exception.status_code, 404)

    def test_symlinks_cannot_escape_dist_including_the_index_fallback(self):
        (self.root / "linked.txt").symlink_to(self.outside)
        self.assertEqual(self.client.get("/linked.txt").status_code, 404)
        (self.root / "index.html").unlink()
        (self.root / "index.html").symlink_to(self.outside)
        self.assertEqual(self.client.get("/triage").status_code, 404)

    def test_unknown_api_paths_return_404_instead_of_html(self):
        for route in ("/api", "/api/missing"):
            response = self.client.get(route)
            self.assertEqual(response.status_code, 404)
            self.assertEqual(response.json(), {"detail": "Not found"})


if __name__ == "__main__":
    unittest.main()
