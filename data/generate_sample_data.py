"""Generate realistic sample CSVs for dev / test / prod.

Files written to data/: clusters.csv, nodes.csv, alerts.csv, incidents.csv, changes.csv
Replace these with real exports later; keep the column names (see backend/app/schema.py).
"""
import csv
import random
from datetime import datetime, timedelta
from pathlib import Path

random.seed(42)
OUT = Path(__file__).parent
NOW = datetime(2026, 12, 15, 22, 0, 0)

CLUSTERS = [
    # id, env, platform, version, region, nodes, gpu_nodes
    ("ocp-dev-01", "dev", "OpenShift on-prem", "4.16.12", "chi-dc1", 8, 0),
    ("aro-dev-01", "dev", "ARO", "4.15.30", "centralus", 6, 0),
    ("ocp-test-01", "test", "OpenShift on-prem", "4.16.12", "chi-dc1", 12, 2),
    ("aro-test-01", "test", "ARO", "4.15.30", "centralus", 8, 0),
    ("ocp-prod-01", "prod", "OpenShift on-prem", "4.16.10", "chi-dc1", 24, 4),
    ("ocp-prod-02", "prod", "OpenShift on-prem", "4.16.10", "chi-dc2", 24, 4),
    ("aro-prod-01", "prod", "ARO", "4.15.28", "centralus", 16, 0),
    ("tanzu-prod-01", "prod", "VMware Tanzu", "1.28.9", "chi-dc1", 10, 0),
]

ALERT_CATALOG = [
    # name, severity, component, namespace, summary, weight
    ("KubeNodeNotReady", "critical", "node", "kube-system", "Node has been NotReady for more than 5 minutes", 3),
    ("KubePodCrashLooping", "warning", "workload", "payments", "Pod is restarting repeatedly (CrashLoopBackOff)", 8),
    ("KubeletDown", "critical", "node", "kube-system", "Kubelet target disappeared from Prometheus", 1),
    ("EtcdHighCommitDurations", "warning", "control-plane", "openshift-etcd", "etcd disk commit latency above 100ms", 3),
    ("EtcdMembersDown", "critical", "control-plane", "openshift-etcd", "etcd cluster has fewer healthy members than expected", 1),
    ("KubeAPIErrorBudgetBurn", "critical", "control-plane", "openshift-kube-apiserver", "API server error budget burning fast", 2),
    ("NodeFilesystemSpaceFillingUp", "warning", "node", "openshift-monitoring", "Filesystem predicted to fill within 24h", 6),
    ("NodeMemoryHighUtilization", "warning", "node", "openshift-monitoring", "Node memory above 90% for 15 minutes", 6),
    ("KubePersistentVolumeFillingUp", "warning", "storage", "claims", "PVC usage above 85%", 5),
    ("KubeDeploymentReplicasMismatch", "warning", "workload", "claims", "Deployment has not matched expected replicas", 6),
    ("ImagePullBackOff", "warning", "workload", "member-portal", "Pods cannot pull image from registry", 5),
    ("ClusterOperatorDegraded", "critical", "operator", "openshift-cluster-version", "A cluster operator is reporting Degraded", 2),
    ("ClusterOperatorDown", "critical", "operator", "openshift-cluster-version", "A cluster operator is unavailable", 1),
    ("CertificateExpiringSoon", "warning", "security", "openshift-ingress", "Certificate expires within 14 days", 4),
    ("IngressControllerDegraded", "critical", "network", "openshift-ingress", "Ingress controller has unavailable replicas", 2),
    ("GPUNodeXidError", "critical", "gpu", "nvidia-gpu-operator", "NVIDIA XID error reported by GPU driver", 2),
    ("GPUUtilizationLow", "info", "gpu", "redhat-ods-applications", "Allocated GPU idle for over 2 hours", 3),
    ("RayClusterPodPending", "warning", "gpu", "ray-system", "Ray worker pods pending, insufficient GPUs", 3),
    ("ArgoCDAppOutOfSync", "info", "gitops", "openshift-gitops", "Application has been OutOfSync for over 30 minutes", 7),
    ("ArgoCDAppHealthDegraded", "warning", "gitops", "openshift-gitops", "Application health is Degraded", 4),
    ("PrometheusRuleFailures", "info", "monitoring", "openshift-monitoring", "Rule evaluations are failing", 2),
    ("CPUThrottlingHigh", "info", "workload", "provider-search", "Container CPU throttled above 25%", 6),
]
APPS = ["payments", "claims", "member-portal", "provider-search", "eligibility", "data-science", "ray-system"]
OWNERS = ["Platform SRE", "Platform SRE", "Network Ops", "Storage Ops", "App Support", "Security Ops"]

# Only low-signal alerts appear as random background noise; real problems come from the stories below.
BACKGROUND = {"KubePodCrashLooping", "NodeFilesystemSpaceFillingUp", "NodeMemoryHighUtilization", "KubePersistentVolumeFillingUp",
              "KubeDeploymentReplicasMismatch", "CertificateExpiringSoon", "GPUUtilizationLow", "ArgoCDAppOutOfSync",
              "ArgoCDAppHealthDegraded", "PrometheusRuleFailures", "CPUThrottlingHigh"}

# Per-cluster "story" injected so the triage agent has something real to find.
STORIES = {
    "ocp-prod-01": "etcd_disk",      # etcd latency + API burn + several workload alerts
    "aro-prod-01": "node_pool",      # nodes NotReady + replicas mismatch
    "ocp-test-01": "gpu_issue",      # GPU XID + Ray pending
    "ocp-dev-01": "registry",        # ImagePullBackOff storm after change
    "ocp-prod-02": "single_node",    # one worker NotReady, incident on hold
}


def ts(dt):
    return dt.strftime("%Y-%m-%d %H:%M:%S")


def gen_clusters_nodes():
    clusters, nodes = [], []
    for cid, env, plat, ver, region, n, gpu in CLUSTERS:
        story = STORIES.get(cid)
        not_ready = 2 if story == "node_pool" else (1 if cid == "ocp-prod-02" else 0)
        degraded_ops = {"etcd_disk": 1, "node_pool": 0, "gpu_issue": 1, "registry": 1}.get(story, 0)
        clusters.append({
            "cluster_id": cid, "environment": env, "platform": plat, "version": ver,
            "region": region, "node_count": n, "gpu_node_count": gpu,
            "nodes_not_ready": not_ready, "degraded_operators": degraded_ops,
            "api_latency_p99_ms": round(random.uniform(180, 260) + (420 if story == "etcd_disk" else 0), 0),
            "etcd_commit_p99_ms": round(random.uniform(6, 14) + (118 if story == "etcd_disk" else 0), 1),
            "cpu_util_pct": round(random.uniform(38, 66) + (14 if env == "prod" else 0), 1),
            "mem_util_pct": round(random.uniform(48, 74) + (8 if env == "prod" else 0), 1),
            "pods_running": n * random.randint(38, 62),
            "pods_failing": random.randint(0, 3) + {"registry": 19, "etcd_disk": 7, "node_pool": 12}.get(story, 0),
        })
        down = 0
        for i in range(1, n + 1):
            role = "master" if i <= 3 else ("gpu" if i > n - gpu else "worker")
            status = "Ready"
            if story == "node_pool" and role == "worker" and down < 2 and i > 5:
                status, down = "NotReady", down + 1
            if cid == "ocp-prod-02" and role == "worker" and down < 1 and i == 7:
                status, down = "NotReady", down + 1
            nodes.append({
                "cluster_id": cid, "node_name": f"{cid}-{role}-{i:02d}", "role": role, "status": status,
                "cpu_util_pct": round(random.uniform(25, 88), 1), "mem_util_pct": round(random.uniform(35, 93), 1),
                "disk_util_pct": round(random.uniform(30, 91), 1),
                "gpu_util_pct": round(random.uniform(5, 95), 1) if role == "gpu" else "",
                "kubelet_version": ver, "age_days": random.randint(20, 600),
            })
    return clusters, nodes


def make_alert(cid, env, spec, t, ns=None, labels_extra=""):
    name, sev, comp, default_ns, summary, _ = spec
    return {
        "alert_id": f"ALR-{random.randint(100000, 999999)}", "cluster_id": cid, "environment": env,
        "alertname": name, "severity": sev, "component": comp,
        "namespace": ns or default_ns, "summary": summary + (f" ({labels_extra})" if labels_extra else ""),
        "fired_at": ts(t), "status": "firing" if random.random() < 0.9 else "acknowledged",
    }


def gen_alerts():
    by_name = {a[0]: a for a in ALERT_CATALOG}
    alerts = []
    for cid, env, *_ in CLUSTERS:
        story = STORIES.get(cid)
        base = {"dev": 5, "test": 6, "prod": 7}[env]
        pool = [a for a in ALERT_CATALOG if a[0] in BACKGROUND for _ in range(a[5])]
        for _ in range(base + random.randint(0, 4)):
            spec = random.choice(pool)
            ns = random.choice(APPS) if spec[2] == "workload" else None
            alerts.append(make_alert(cid, env, spec, NOW - timedelta(minutes=random.randint(3, 600)), ns))
        if story == "etcd_disk":
            t0 = NOW - timedelta(minutes=95)
            for name, off in [("EtcdHighCommitDurations", 0), ("KubeAPIErrorBudgetBurn", 20), ("ClusterOperatorDegraded", 35), ("KubePodCrashLooping", 40), ("KubeDeploymentReplicasMismatch", 48)]:
                for k in range(2 if name != "EtcdHighCommitDurations" else 1):
                    alerts.append(make_alert(cid, env, by_name[name], t0 + timedelta(minutes=off + k * 3), random.choice(APPS) if "Pod" in name or "Deploy" in name else None, "etcd-backed latency"))
        if story == "node_pool":
            t0 = NOW - timedelta(minutes=70)
            for k in range(2):
                alerts.append(make_alert(cid, env, by_name["KubeNodeNotReady"], t0 + timedelta(minutes=k * 2), None, f"worker pool aro-prod-01-worker-{6 + k:02d}"))
            for app in ["claims", "eligibility", "member-portal"]:
                alerts.append(make_alert(cid, env, by_name["KubeDeploymentReplicasMismatch"], t0 + timedelta(minutes=12), app))
            alerts.append(make_alert(cid, env, by_name["KubePodCrashLooping"], t0 + timedelta(minutes=15), "claims"))
        if story == "single_node":
            alerts.append(make_alert(cid, env, by_name["KubeNodeNotReady"], NOW - timedelta(minutes=2500), None, "worker ocp-prod-02-worker-07"))
            alerts[-1]["status"] = "firing"
        if story == "gpu_issue":
            t0 = NOW - timedelta(minutes=140)
            alerts.append(make_alert(cid, env, by_name["GPUNodeXidError"], t0, None, "XID 79 on ocp-test-01-gpu-11"))
            alerts.append(make_alert(cid, env, by_name["GPUNodeXidError"], t0 + timedelta(minutes=9), None, "XID 79 on ocp-test-01-gpu-11"))
            for k in range(3):
                alerts.append(make_alert(cid, env, by_name["RayClusterPodPending"], t0 + timedelta(minutes=25 + k * 4), "ray-system"))
            alerts.append(make_alert(cid, env, by_name["ClusterOperatorDegraded"], t0 + timedelta(minutes=30), None, "nvidia-gpu-operator"))
        if story == "registry":
            t0 = NOW - timedelta(minutes=55)
            for app in ["payments", "claims", "provider-search", "eligibility"]:
                alerts.append(make_alert(cid, env, by_name["ImagePullBackOff"], t0 + timedelta(minutes=random.randint(0, 8)), app, "registry pull timeout"))
            alerts.append(make_alert(cid, env, by_name["ClusterOperatorDegraded"], t0 + timedelta(minutes=10), None, "image-registry"))
    alerts.sort(key=lambda a: a["fired_at"], reverse=True)
    return alerts


def gen_changes():
    rows, n = [], 4000
    types = ["standard", "normal", "normal", "emergency"]
    desc = [
        "Upgrade OpenShift minor version", "Rotate ingress certificates", "Roll out ArgoCD application set update",
        "Increase etcd disk IOPS tier", "Patch worker node OS image", "Update image registry storage config",
        "Scale machine pool", "Deploy NVIDIA GPU operator update", "Update network policy baseline", "Helm release upgrade for shared monitoring stack",
    ]
    for cid, env, *_ in CLUSTERS:
        for _ in range(random.randint(2, 4)):
            n += 1
            start = NOW - timedelta(hours=random.randint(2, 120))
            rows.append({"change_id": f"CHG00{n}", "cluster_id": cid, "environment": env, "type": random.choice(types),
                         "short_description": random.choice(desc), "state": random.choice(["Closed", "Closed", "Implement", "Scheduled"]),
                         "risk": random.choice(["low", "moderate", "high"]), "planned_start": ts(start),
                         "planned_end": ts(start + timedelta(hours=2)), "assigned_to": random.choice(OWNERS)})
    # Changes that line up with the stories
    for cid, env, desc_, hrs in [
        ("aro-prod-01", "prod", "Patch worker node OS image", 1.4),
        ("ocp-dev-01", "dev", "Update image registry storage config", 1.1),
        ("ocp-prod-01", "prod", "Roll out ArgoCD application set update", 2.2),
    ]:
        n += 1
        start = NOW - timedelta(hours=hrs + 0.5)
        rows.append({"change_id": f"CHG00{n}", "cluster_id": cid, "environment": env, "type": "normal", "short_description": desc_,
                     "state": "Closed", "risk": "moderate", "planned_start": ts(start), "planned_end": ts(start + timedelta(hours=0.5)),
                     "assigned_to": "Platform SRE"})
    rows.sort(key=lambda r: r["planned_start"], reverse=True)
    return rows


def gen_incidents():
    rows = [
        ("INC0041201", "ocp-prod-01", "prod", 2, "In Progress", "Elevated API latency and slow deployments in prod-01", "Platform SRE", 90),
        ("INC0041188", "aro-prod-01", "prod", 1, "New", "Claims and eligibility pods unavailable after node loss", "", 62),
        ("INC0041175", "ocp-test-01", "test", 3, "Assigned", "Ray workers stuck pending, GPU node reporting XID errors", "Platform SRE", 135),
        ("INC0041169", "ocp-dev-01", "dev", 3, "New", "Image pull failures across multiple namespaces", "", 50),
        ("INC0041102", "ocp-prod-02", "prod", 3, "On Hold", "Intermittent worker node NotReady, awaiting vendor reply", "Platform SRE", 2600),
        ("INC0041044", "tanzu-prod-01", "prod", 4, "Resolved", "Certificate warning on legacy Tanzu ingress", "Network Ops", 4300),
        ("INC0040987", "ocp-prod-01", "prod", 3, "Resolved", "PVC filling up in claims namespace", "Storage Ops", 5200),
        ("INC0040950", "aro-test-01", "test", 4, "Closed", "ArgoCD app drift on test", "App Support", 7200),
    ]
    out = []
    for num, cid, env, prio, state, sd, grp, age in rows:
        opened = NOW - timedelta(minutes=age)
        out.append({"incident_number": num, "cluster_id": cid, "environment": env, "priority": prio, "state": state,
                    "short_description": sd, "assignment_group": grp, "opened_at": ts(opened),
                    "updated_at": ts(opened + timedelta(minutes=min(age - 1, random.randint(5, 40)))),
                    "caller": random.choice(["monitoring-integration", "monitoring-integration", "j.rivera", "a.chen"])})
    return out


def write(name, rows):
    with open(OUT / name, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)
    print(f"{name}: {len(rows)} rows")


if __name__ == "__main__":
    c, n = gen_clusters_nodes()
    write("clusters.csv", c)
    write("nodes.csv", n)
    write("alerts.csv", gen_alerts())
    write("incidents.csv", gen_incidents())
    write("changes.csv", gen_changes())
    (OUT / "as_of.txt").write_text(ts(NOW) + "\n")
