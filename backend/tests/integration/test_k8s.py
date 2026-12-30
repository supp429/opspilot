"""Exercise the worker and dashboard without any live Kubernetes or model calls."""
from dataclasses import replace
import os
import unittest
from unittest.mock import patch
from uuid import uuid4

from fastapi.testclient import TestClient
from psycopg import sql

from app import main
from app.tools.kubernetes.observations import CLUSTER, CONDITION, Container
from app.api import triage
from app.storage import activity, database as db, history, ingest, records
from app.workers import monitor


@unittest.skipUnless(os.getenv("OPSPILOT_TEST_POSTGRES") == "1", "PostgreSQL integration tests disabled")
class LabTests(unittest.TestCase):
    def setUp(self):
        name = "opspilot_test_" + uuid4().hex
        self.enterContext(patch.object(db, "LAB_SCHEMA", name))
        self.enterContext(patch.dict(os.environ, {"OPSPILOT_STORAGE": "postgres",
                                                  "OPSPILOT_K8S_LAB": "1", "LLM_PROVIDER": "",
                                                  "OPSPILOT_TRIAGE_PLANNER": ""}))
        def cleanup():
            with db.connect() as conn:
                conn.execute(sql.SQL("DROP SCHEMA IF EXISTS {} CASCADE").format(sql.Identifier(name)))
        self.addCleanup(cleanup)
        triage._triage_cache.clear()
        self.addCleanup(triage._triage_cache.clear)
        self.client = self.enterContext(TestClient(main.app))
        self.collect = self.enterContext(patch("app.agents.k8s_monitoring_agent.collect"))
        self.item = Container("abc-123", "checkout", "app", CONDITION)
        self.collect.return_value = ([self.item], {self.item.uid: ["BackOff", "Failed"]})

    def test_single_warning_retries_acknowledgment_and_recurrence(self):
        with self.assertRaises(ValueError):
            ingest.import_sample()
        monitor.scan(True)
        revision = records.triage_revision()
        monitor.scan(True)
        self.assertEqual(records.triage_revision(), revision)
        rows = history.list_records(kind="alert")
        self.assertEqual(len(rows), 1)
        aid = rows[0]["record_id"]
        self.assertEqual(rows[0]["source"], "kubernetes")
        self.assertEqual(len(history.record_history(aid)["runs"]), 1)
        self.assertEqual(len(self.client.get("/api/triage").json()["findings"]), 1)
        self.assertEqual(self.client.get("/api/overview?env=prod").json()["clusters"], [])
        self.assertEqual(self.client.get("/api/overview").json()["kpis"]["clusters"], 1)
        message = {"message": f"Show ImagePullBackOff alerts on {CLUSTER}", "env": "all"}
        self.assertIn("checkout", self.client.post("/api/assistant", json=message).json()["answer"])
        with db.connect() as conn:
            conn.execute("UPDATE records SET status = 'acknowledged' WHERE record_id = %s", (aid,))
        self.collect.return_value = ([replace(self.item, state="ErrImagePull")], {})
        monitor.scan(True)
        self.assertEqual(history.list_records(kind="alert")[0]["status"], "acknowledged")
        self.assertEqual(len(history.record_history(aid)["runs"]), 1)
        self.collect.return_value = ([self.item], {self.item.uid: ["FailedToRetrieveImagePullSecret"]})
        monitor.scan(True)
        self.assertEqual(len(history.record_history(aid)["runs"]), 2)
        self.collect.return_value = ([replace(self.item, state="ready")], {})
        monitor.scan(True)
        self.assertEqual(history.list_records(kind="alert")[0]["status"], "resolved")
        self.assertEqual(self.client.get("/api/overview").json()["clusters"][0]["status"], "unknown")
        self.collect.return_value = ([self.item], {self.item.uid: []})
        monitor.scan(True)
        self.assertEqual([r["status"] for r in history.list_records(kind="alert")], ["resolved", "firing"])

    def test_lost_contact_or_removed_pod_never_verifies_recovery(self):
        monitor.scan(True)
        run = activity.activity()["runs"][0]
        self.assertIn("opspilot-lab", run["title"])
        self.collect.side_effect = TimeoutError()
        with self.assertRaises(RuntimeError):
            monitor.scan(True)
        self.assertTrue(self.client.get("/api/overview").json()["lab"]["stale"])
        self.assertEqual(len(history.list_records(kind="alert")), 1)
        self.collect.side_effect = None
        self.collect.return_value = ([], {})
        monitor.scan(True)
        self.assertEqual(activity.investigation(run["run_id"], "dev")["status"], "Review required")
        self.assertEqual(history.list_records(kind="alert", include_removed=True)[0]["status"], "firing")

    def test_new_pull_signature_records_steps_once_and_preserves_history(self):
        monitor.scan(True)
        self.collect.return_value = ([replace(self.item, image="registry.invalid/app:missing",
                                              signals=("no such host",))], {self.item.uid: ["Failed"]})
        with patch("app.agents.k8s_triage_agent.investigation.client.inspect_failure") as check:
            monitor.scan(True)
            monitor.scan(True)
            check.assert_not_called()
        record = history.list_records(kind="alert")[0]
        runs = history.record_history(record["record_id"])["runs"]
        self.assertEqual(len(runs), 2)
        self.assertEqual(runs[0]["investigation_id"], runs[1]["investigation_id"])
        finding = runs[0]["finding"]
        self.assertEqual(finding["supervision"]["owner"], "investigation-supervisor")
        self.assertEqual(finding["supervision"]["mode"], "routine")
        self.assertEqual(finding["supervision"]["calls"], 0)
        self.assertEqual(runs[1]["finding"]["supervision"]["outcome"], "review")
        self.assertEqual(finding["agent"], "k8s-triage-agent")
        self.assertEqual(finding["diagnostic_signals"], ["no such host"])
        self.assertIn("tag remains unverified", finding["likely_cause"])
        self.assertEqual(finding["investigation_steps"][0]["selected_by"], "k8s-monitoring-agent")
        self.assertEqual(finding["investigation_steps"][-2]["status"], "skipped")
        self.assertTrue(runs[1]["finding"]["needs_review"])
        reply = self.client.post("/api/assistant", json=dict(
            cluster_id=CLUSTER, env="dev", focus_run_id=runs[0]["run_id"],
            focus_id=record["source_id"], message="What changed since the previous assessment?")).json()
        self.assertIn("tag remains unverified", reply["answer"])
        self.assertIn(record["source_id"], reply["answer"])
        self.assertEqual([s["run_id"] for s in reply["sources"]], [r["run_id"] for r in reversed(runs)])

    def test_pinned_triage_preserves_the_pending_change(self):
        self.prepare_change()
        detail = self.local.get(self.url).json()
        reply = self.local.post("/api/assistant", json=dict(
            cluster_id=CLUSTER, env="all", focus_run_id=detail["run_id"],
            focus_id=detail["finding"]["alert_ids"][0], message="Run fresh triage")).json()
        self.assertIn("pending", reply["answer"])
        self.assertEqual(self.local.get(self.url).json()["stage"], "approval")
        self.assertEqual(len(self.local.get(self.url).json()["versions"]), 1)
        self.apply.assert_not_called()

    def prepare_change(self):
        from app.agents.k8s_admin_agent import cluster
        self.enterContext(patch.dict(os.environ, {"OPSPILOT_K8S_ADMIN": "1"}))
        self.apply = self.enterContext(patch.object(cluster, "apply_image"))
        self.check = self.enterContext(patch.object(cluster, "recovery", return_value=True))
        self.inspect = self.enterContext(patch.object(cluster, "inspect", return_value=dict(
            uid="deployment-1", version="2", pod_uid=self.item.uid, before=cluster.BEFORE, after=cluster.AFTER)))
        self.collect.return_value = ([replace(self.item, name="checkout", pod="checkout-test",
                                              image=cluster.BEFORE, signals=("no such host",))], {self.item.uid: ["Failed"]})
        monitor.scan(True)
        run = activity.activity()["runs"][0]["run_id"]
        self.url = f"/api/investigations/{run}"
        origin = "http://127.0.0.1:8001"
        self.headers = {"Origin": origin, "X-OpsPilot-Review": "local"}
        self.local = self.enterContext(TestClient(main.app, base_url=origin, client=("127.0.0.1", 4000)))
        self.assertTrue(self.local.get(self.url).json()["remediation"]["eligible"])
        response = self.local.post(self.url + "/change", headers=self.headers, json={"action": "prepare"})
        self.assertEqual(response.status_code, 200, response.text)
        self.change = response.json()["change_id"]
        self.apply.assert_not_called()

    def decision(self, action, **extra):
        return self.local.post(self.url + "/change", headers=self.headers,
                               json=dict(action=action, change_id=self.change, **extra))

    def test_approval_once_recovery_audit_and_replay(self):
        self.prepare_change()
        self.assertEqual(self.decision("approve").json()["state"], "verifying")
        self.assertEqual(self.decision("approve").status_code, 409)
        self.apply.assert_called_once_with(self.inspect.return_value)
        self.check.assert_called_once()
        saved = self.local.get(self.url).json()
        self.assertEqual(saved["status"], "Recovery verified")
        public = self.local.get("/api/investigations/" + saved["run_uid"]).json()
        self.assertEqual(public["investigation_uid"], saved["investigation_uid"])
        self.assertEqual(public["remediation"]["change"]["change_id"], self.change)
        events = public["changes"]
        self.assertEqual([e["event"] for e in events], ["pending", "approved", "executing", "verifying", "verified"])
        self.assertEqual(events[1]["actor"], "Local operator")
        self.assertEqual(events[0]["change_id"], self.change)
        self.assertEqual([e["event"] for e in saved["remediation"]["change"]["events"]],
                         ["pending", "approved", "executing", "verifying", "verified"])
        self.assertEqual(history.list_records(kind="alert")[0]["status"], "resolved")

    def test_reject_remote_foreign_forwarded_modified_and_disabled_requests(self):
        self.prepare_change()
        body = dict(action="approve", change_id=self.change)
        url = self.url + "/change"
        for headers in ({}, {"Origin": "https://example.org"}, {**self.headers, "X-Forwarded-For": "127.0.0.1"},
                        {**self.headers, "Origin": "http://localhost:8001"},
                        {**self.headers, "Sec-Fetch-Site": "cross-site"}):
            self.assertEqual(self.local.post(url, headers=headers, json=body).status_code, 403)
        self.assertEqual(self.client.post(url, headers={**self.headers, "host": "127.0.0.1:8001"},
                                          json=body).status_code, 403)
        self.assertEqual(self.decision("approve", image="arbitrary").status_code, 422)
        self.assertEqual(self.decision("delete").status_code, 422)
        for flag in ("OPSPILOT_K8S_ADMIN", "OPSPILOT_K8S_LAB"):
            with patch.dict(os.environ, {flag: "0"}):
                self.assertEqual(self.decision("approve").status_code, 403)
        self.assertEqual(self.decision("reject").json()["state"], "rejected")
        self.assertEqual(self.decision("approve").status_code, 409)
        self.apply.assert_not_called()

    def test_target_drift_requires_new_review(self):
        self.prepare_change()
        self.inspect.return_value = dict(self.inspect.return_value, version="3")
        self.assertEqual(self.decision("approve").json()["state"], "stale")
        self.apply.assert_not_called()

    def test_changed_evidence_blocks_execution(self):
        self.prepare_change()
        with db.connect() as conn:
            conn.execute("UPDATE records SET severity='critical' WHERE record_type='alert'")
        self.assertEqual(self.decision("approve").json()["state"], "stale")
        self.apply.assert_not_called()

    def test_expiry_and_revision_request(self):
        self.prepare_change()
        with db.connect() as conn:
            conn.execute("UPDATE lab_changes SET expires_at=now() - interval '5 seconds'")
        self.assertEqual(self.decision("approve").json()["state"], "expired")
        response = self.local.post(self.url + "/change", headers=self.headers, json={"action": "prepare"})
        self.assertNotEqual(self.change, response.json()["change_id"])
        self.change = response.json()["change_id"]
        self.assertEqual(self.decision("revise").json()["state"], "revision_requested")
        self.assertEqual(self.decision("approve").status_code, 409)
        self.apply.assert_not_called()

    def test_uncertain_result_rechecks_without_repeating_the_patch(self):
        self.prepare_change()
        self.apply.side_effect = TimeoutError("private provider response")
        result = self.decision("approve")
        self.assertEqual(result.json()["state"], "unverified")
        self.assertNotIn("private", result.text)
        self.assertEqual(self.decision("approve").status_code, 409)
        self.check.side_effect = [TimeoutError(), True]
        self.assertEqual(self.decision("verify").status_code, 200)
        self.assertEqual(self.local.get(self.url).json()["remediation"]["change"]["state"], "unverified")
        self.assertEqual(history.list_records(kind="alert")[0]["status"], "firing")
        self.assertEqual(self.decision("verify").status_code, 200)
        self.assertEqual(self.local.get(self.url).json()["status"], "Recovery verified")
        self.apply.assert_called_once()

    def combined(self):
        self.enterContext(patch.dict(os.environ, {"OPSPILOT_K8S_LAB": "0", "OPSPILOT_FLEET_LAB": "1",
                                                  "OPSPILOT_K8S_ADMIN": "1"}))
        origin = "http://127.0.0.1:8000"
        self.headers = {"Origin": origin, "X-OpsPilot-Review": "local"}
        self.local = self.enterContext(TestClient(main.app, base_url=origin, client=("127.0.0.1", 4200)))

    def test_fleet_scopes_saved_runs_chat_and_verified_repairs(self):
        self.prepare_change()
        self.combined()
        self.assertFalse(db.lab_enabled())
        response = self.local.get("/live/api/fleet")
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.json()["overview"]["clusters"][0]["cluster_id"], CLUSTER)
        self.assertEqual(response.json()["triage"]["findings"][0]["cluster_id"], CLUSTER)
        self.assertTrue(self.local.get("/live" + self.url).json()["remediation"]["local"])
        before = self.local.get("/live/api/operations").json()
        self.assertTrue(before["live"])
        self.assertEqual(before["cases"][0]["stage"], "approval")
        self.assertNotIn("target", before["changes"][0])
        message = dict(cluster_id=CLUSTER, env="all", message="Show ImagePullBackOff alerts on kind-dev01")
        chat = self.local.post("/live/api/assistant", headers=self.headers, json=message)
        self.assertIn("checkout-test", chat.json()["answer"])
        self.assertFalse(db.lab_enabled())
        self.assertEqual(self.decision("approve").status_code, 403)
        self.apply.assert_not_called()
        self.url = "/live" + self.url
        self.assertEqual(self.decision("approve").status_code, 200)
        self.assertEqual(self.local.get(self.url).json()["status"], "Recovery verified")
        done = self.local.get("/live/api/operations").json()
        self.assertEqual(done["cases"][0]["stage"], "resolved")
        self.assertTrue(done["cases"][0]["recent_recovery"])
        self.apply.assert_called_once()
        self.assertFalse(db.lab_enabled())

    def setup_exercise(self):
        from app.agents.k8s_admin_agent import cluster
        self.collect.return_value = ([], {})
        monitor.scan(True)
        with db.connect() as conn:
            conn.execute("UPDATE monitor_status SET once=false")
        self.combined()
        self.start = self.enterContext(patch.object(cluster, "start_exercise"))
        self.inspect = self.enterContext(patch.object(cluster, "exercise_target", return_value={
            "uid": "deployment-id", "version": "3", "before": cluster.AFTER, "after": cluster.BEFORE}))
        result = self.exercise("prepare")
        self.assertEqual(result.status_code, 200, result.text)
        self.assertEqual(result.json()["state"], "pending")
        self.start.assert_not_called()
        return result.json()["exercise_id"]

    def exercise(self, action, eid=None, **extra):
        return self.local.post("/live/api/exercise", headers=self.headers,
                               json=dict(action=action, exercise_id=eid, **extra))

    def test_exercise_local_confirmation_and_one_use(self):
        eid = self.setup_exercise()
        self.assertEqual(self.client.get("/live/api/fleet").status_code, 403)
        self.assertEqual(self.local.get("/live/api/fleet", headers={"X-Forwarded-For":"127.0.0.1"}).status_code, 403)
        self.assertEqual(self.exercise("confirm", eid, after="untrusted").status_code, 422)
        self.assertEqual(self.exercise("confirm", str(uuid4())).status_code, 409)
        with patch.dict(self.headers, {"Origin":"http://localhost:8000"}):
            self.assertEqual(self.exercise("confirm", eid).status_code, 403)
        with patch.dict(os.environ, {"OPSPILOT_K8S_ADMIN":"0"}):
            self.assertEqual(self.exercise("confirm", eid).status_code, 403)
        self.start.assert_not_called()
        self.assertEqual(self.exercise("confirm", eid).json()["state"], "started")
        self.assertEqual(self.exercise("confirm", eid).status_code, 409)
        self.start.assert_called_once_with(self.inspect.return_value)

    def test_exercise_stale_cancel_and_expiry(self):
        eid = self.setup_exercise()
        self.inspect.return_value["version"] = "4"
        self.assertEqual(self.exercise("confirm", eid).json()["state"], "stale")
        next_id = self.exercise("prepare").json()["exercise_id"]
        self.assertEqual(self.exercise("cancel", next_id).json()["state"], "cancelled")
        self.assertEqual(self.exercise("confirm", next_id).status_code, 409)
        final_id = self.exercise("prepare").json()["exercise_id"]
        with patch.dict(os.environ, {"OPSPILOT_K8S_LAB":"1"}), db.connect() as conn:
            conn.execute("UPDATE lab_exercises SET expires_at=now() WHERE state='pending'")
        self.assertEqual(self.exercise("confirm", final_id).status_code, 409)
        self.start.assert_not_called()

    def test_fleet_exercise_needs_independent_repair_and_fresh_recovery(self):
        from app.agents.k8s_admin_agent import cluster
        eid = self.setup_exercise()
        self.assertEqual(self.exercise("confirm", eid).json()["state"], "started")
        self.start.assert_called_once()
        self.collect.return_value = ([replace(self.item, name="checkout", pod="checkout-test",
                                              image=cluster.BEFORE, signals=("no such host",))],
                                     {self.item.uid: ["Failed"]})
        with patch.dict(os.environ, {"OPSPILOT_K8S_LAB": "1"}):
            monitor.scan(True)
            with db.connect() as conn:
                conn.execute("UPDATE monitor_status SET once=false")
        live = self.local.get("/live/api/fleet").json()
        alert, = live["alerts"]
        finding, = live["triage"]["findings"]
        self.assertIn(alert["alert_id"], finding["alert_ids"])
        self.assertEqual(alert["container"], "checkout")
        self.assertFalse(live["exercise"]["recovered"])
        self.assertEqual(self.exercise("prepare").status_code, 409)
        self.url = "/live/api/investigations/" + str(finding["run_id"])
        self.assertTrue(self.local.get(self.url).json()["remediation"]["eligible"])
        target = dict(uid="deployment-id", version="4", pod_uid=self.item.uid,
                      before=cluster.BEFORE, after=cluster.AFTER)
        with patch.object(cluster, "inspect", return_value=target), patch.object(cluster, "apply_image") as apply, \
                patch.object(cluster, "recovery", return_value=True) as recovery:
            change = self.local.post(self.url + "/change", headers=self.headers, json={"action": "prepare"})
            self.change = eid
            self.assertEqual(self.decision("approve").status_code, 409)
            apply.assert_not_called()
            self.change = change.json()["change_id"]
            self.assertEqual(self.decision("approve").json()["state"], "verifying")
            apply.assert_called_once_with(target)
            recovery.assert_called_once_with(target)
        self.assertEqual(self.local.get(self.url).json()["status"], "Recovery verified")
        done = self.local.get("/live/api/fleet").json()
        self.assertTrue(done["exercise"]["recovered"])
        self.assertFalse(done["alerts"])
        self.assertFalse(done["triage"]["findings"])

    def review_fixture(self):
        from app.agents.k8s_admin_agent import cluster
        self.enterContext(patch.dict(os.environ, {"OPSPILOT_K8S_ADMIN": "1"}))
        self.apply = self.enterContext(patch.object(cluster, "apply_image"))
        self.events = self.enterContext(patch.object(cluster.mcp, "inspect_failure", return_value=[]))
        self.item = replace(self.item, name="checkout", pod="checkout-test", image="docker.io/library/python:v1")
        self.collect.return_value = ([self.item], {self.item.uid: ["Failed"]})
        monitor.scan(True)
        origin = "http://127.0.0.1:8001"
        self.headers = {"Origin": origin, "X-OpsPilot-Review": "local"}
        self.local = self.enterContext(TestClient(main.app, base_url=origin, client=("127.0.0.1", 4000)))
        self.url = "/api/investigations/" + activity.activity()["runs"][0]["run_uid"]
        return self.local.get(self.url).json()

    def review(self, action, choice, previous=0):
        return self.local.post(self.url + "/review", headers=self.headers,
                               json=dict(action=action, choice=choice, previous=previous))

    def test_review_local_resumes_selected_checks_without_granting_approval(self):
        first = self.review_fixture()
        self.assertEqual(first["stage"], "review")
        self.assertEqual(set(first["review_options"]), {"context", "recheck", "confirm", "dismiss", "manual", "escalate"})
        body = dict(action="context", choice="image", previous=0)
        self.assertEqual(self.client.post(self.url + "/review", headers=self.headers, json=body).status_code, 403)
        self.assertEqual(self.local.post(self.url + "/review", headers=self.headers,
                                         json=dict(body, command="anything")).status_code, 422)
        self.assertEqual(self.review("recheck", "unknown").status_code, 409)
        for action, choice, check in [("context", "image", "get_pod_events"),
                                      ("recheck", "search_runbooks", "search_runbooks"),
                                      ("confirm", "manifest unknown", "get_pod_events")]:
            result = self.review(action, choice)
            self.assertEqual(result.status_code, 200, result.text)
            self.assertEqual(self.review(action, choice).status_code, 409)
            self.url = "/api/investigations/" + result.json()["run_uid"]
            run = self.local.get(self.url).json()
            self.assertEqual(run["investigation_uid"], first["investigation_uid"])
            self.assertEqual(run["stage"], "review")
            self.assertNotIn("remediation", run)
            self.assertEqual(run["reviews"][-1]["action"], action)
            steps = run["finding"]["investigation_steps"]
            self.assertEqual((steps[1]["check"], steps[1]["selected_by"]), (check, "Local operator"))
        self.assertEqual(len(run["versions"]), 4)
        self.apply.assert_not_called()

    def test_escalation_dismissal_and_duplicate_decision(self):
        self.review_fixture()
        self.assertEqual(self.review("escalate", "platform").status_code, 200)
        case = self.local.get("/api/operations").json()["cases"][0]
        self.assertEqual((case["stage"], case["assignee"]), ("review", "Platform SRE"))
        self.assertEqual(self.review("dismiss", "artifact").status_code, 409)
        previous = self.local.get(self.url).json()["reviews"][-1]["id"]
        self.assertEqual(self.review("dismiss", "artifact", previous).status_code, 200)
        self.assertEqual(self.local.get(self.url).json()["stage"], "dismissed")
        self.assertEqual(self.local.get("/api/operations").json()["cases"][0]["stage"], "dismissed")
        monitor.scan(True)
        self.assertEqual(len(activity.activity()["runs"]), 1)
        self.assertEqual(history.list_records(kind="alert")[0]["status"], "firing")
        self.apply.assert_not_called()

    def test_manual_resolution_requires_independent_verification(self):
        self.review_fixture()
        with patch("app.agents.k8s_admin_agent.cluster.manual_recovery", side_effect=[TimeoutError(), True]):
            self.assertEqual(self.review("manual", "restored").status_code, 200)
            current = self.local.get(self.url).json()
            self.assertEqual(current["stage"], "review")
            self.assertEqual(current["reviews"][-1]["outcome"], "unverified")
            self.assertEqual(self.review("manual", "restored", current["reviews"][-1]["id"]).status_code, 200)
        self.assertEqual(self.local.get(self.url).json()["stage"], "resolved")
        self.assertEqual(self.local.get("/api/operations").json()["cases"][0]["stage"], "resolved")
        self.assertEqual(history.list_records(kind="alert")[0]["status"], "resolved")
        self.apply.assert_not_called()

    def test_missing_manifest_requires_a_verified_restore_for_this_deployment_and_new_approval(self):
        from app.agents.k8s_admin_agent import cluster
        from psycopg.types.json import Jsonb
        self.prepare_change()
        self.decision("approve")
        self.apply.reset_mock()
        image = "docker.io/library/python:v1"
        item = replace(self.item, uid="abc-456", name="checkout", pod="checkout-new",
                       image=image, signals=("manifest unknown",))
        self.collect.return_value = ([item], {item.uid: ["Failed"]})
        monitor.scan(True)
        self.url = "/api/investigations/" + str(activity.activity()["runs"][0]["run_id"])
        target = dict(cluster=CLUSTER, namespace="opspilot-lab", kind="Deployment", name="checkout",
                      container="checkout", uid="deployment-1", version="3", generation=3, pod_uid=item.uid,
                      before=image, after=cluster.AFTER)
        self.inspect.return_value = target
        def prepare():
            return self.local.post(self.url + "/change", headers=self.headers, json={"action": "prepare"})
        for uid, generation in [("different", 1), ("deployment-1", 4), ("deployment-1", 1)]:
            previous = dict(target, uid=uid, generation=generation, before=cluster.BEFORE, pod_uid=self.item.uid)
            with db.connect() as conn:
                conn.execute("UPDATE lab_changes SET target=%s WHERE state='verified'", (Jsonb(previous),))
            response = prepare()
            if generation != 1 or uid != target["uid"]:
                self.assertEqual(response.status_code, 409)
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.json()["target"]["verified_change"], self.change)
        self.apply.assert_not_called()
        self.change = response.json()["change_id"]
        from app.storage import remediation as ledger
        def check_claim(target):
            with db.connect() as conn:
                ledger.require_restore_claim(conn, target)
        with self.assertRaises(ledger.Conflict):
            check_claim(response.json()["target"])
        self.apply.side_effect = check_claim
        self.assertEqual(self.decision("approve").json()["state"], "verifying")
        self.apply.assert_called_once_with(response.json()["target"])
        with self.assertRaises(ledger.Conflict):
            check_claim(response.json()["target"])
        self.assertEqual(self.decision("approve").status_code, 409)

    def test_operator_diagnosis_must_match_fresh_signals(self):
        self.review_fixture()
        self.events.return_value = ["unauthorized"]
        result = self.review("confirm", "manifest unknown")
        self.url = "/api/investigations/" + result.json()["run_uid"]
        detail = self.local.get(self.url).json()
        self.assertEqual(detail["stage"], "review")
        self.assertEqual(detail["finding"]["diagnostic_signals"], ["unauthorized"])
        self.assertNotIn("remediation", detail)
        self.events.return_value = ["manifest unknown"]
        result = self.review("confirm", "manifest unknown")
        self.url = "/api/investigations/" + result.json()["run_uid"]
        detail = self.local.get(self.url).json()
        self.assertEqual(detail["stage"], "triaged")
        self.assertFalse(detail["changes"])
        self.apply.assert_not_called()
