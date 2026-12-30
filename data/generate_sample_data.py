"""Generate realistic sample CSVs for a multi-cloud Kubernetes estate.

Platforms: Azure AKS, Amazon EKS, Google GKE and Red Hat OpenShift, each with dev01, test01 and prod01.
Files written to data/: clusters.csv, nodes.csv, alerts.csv, incidents.csv, changes.csv, vulnerabilities.csv, as_of.txt
Cluster names and operational records are invented. CVEs use a public Kubernetes feed snapshot. Replace these files with real exports later and keep the column names.
"""
import csv
import json
import random
from datetime import datetime, timedelta
from pathlib import Path

random.seed(42)
OUT = Path(__file__).parent
NOW = datetime(2026, 12, 15, 22, 0, 0)

PLATFORMS = {
    # prefix: (platform label, version by env, region, control plane managed by provider?)
    "aks": ("Azure AKS", {"dev": "1.31.3", "test": "1.31.3", "prod": "1.30.7"}, "eastus2", True),
    "eks": ("Amazon EKS", {"dev": "1.31", "test": "1.31", "prod": "1.30"}, "us-east-1", True),
    "gke": ("Google GKE", {"dev": "1.31.4-gke.1", "test": "1.31.4-gke.1", "prod": "1.30.8-gke.2"}, "us-central1", True),
    "ocp": ("OpenShift", {"dev": "4.17.6", "test": "4.17.6", "prod": "4.16.24"}, "dc1", False),
}
SIZE = {"dev": (6, 0), "test": (10, 2), "prod": (20, 4)}  # nodes, gpu nodes per cluster

# How many clusters each platform has per environment. Extra clusters get the next number:
# aks-prod01, aks-prod02, aks-prod03 ... Override per platform with PLATFORM_COUNTS, or from the
# command line: python generate_sample_data.py --prod 3 --test 2
CLUSTER_COUNTS = {"dev": 1, "test": 1, "prod": 1}
PLATFORM_COUNTS = {}  # e.g. {"eks": {"prod": 3}}


def cluster_name(prefix, env, number):
    return f"{prefix}-{env}{number:02d}"


def build_clusters(counts=None, platform_counts=None):
    counts = {**CLUSTER_COUNTS, **(counts or {})}
    platform_counts = platform_counts or PLATFORM_COUNTS
    out = []
    for prefix, (plat, versions, region, _managed) in PLATFORMS.items():
        for env in ("dev", "test", "prod"):
            n, gpu = SIZE[env]
            for number in range(1, platform_counts.get(prefix, {}).get(env, counts[env]) + 1):
                out.append((cluster_name(prefix, env, number), env, plat, versions[env], region, n, gpu))
    return out


CLUSTERS = build_clusters()

# System namespaces differ by platform.
SYS_NS = {
    "monitoring": {"ocp": "openshift-monitoring", "*": "monitoring"},
    "etcd": {"ocp": "openshift-etcd", "*": "kube-system"},
    "apiserver": {"ocp": "openshift-kube-apiserver", "*": "kube-system"},
    "ingress": {"ocp": "openshift-ingress", "*": "ingress-nginx"},
    "gitops": {"ocp": "openshift-gitops", "*": "argocd"},
    "gpu": {"ocp": "nvidia-gpu-operator", "*": "gpu-operator"},
    "registry": {"ocp": "openshift-image-registry", "*": "kube-system"},
    "kube": {"ocp": "kube-system", "*": "kube-system"},
}


def sys_ns(key, cluster_id):
    m = SYS_NS[key]
    return m.get(cluster_id.split("-")[0], m["*"])


ALERT_CATALOG = {
    # name: (severity, component, namespace key or None for app namespace, summary, weight)
    "KubeNodeNotReady": ("critical", "node", "kube", "Node has been NotReady for more than 5 minutes", 3),
    "KubePodCrashLooping": ("warning", "workload", None, "Pod is restarting repeatedly (CrashLoopBackOff)", 8),
    "EtcdHighCommitDurations": ("warning", "control-plane", "etcd", "etcd disk commit latency above 100ms", 3),
    "KubeAPIErrorBudgetBurn": ("critical", "control-plane", "apiserver", "API server error budget burning fast", 2),
    "NodeFilesystemSpaceFillingUp": ("warning", "node", "monitoring", "Filesystem predicted to fill within 24h", 6),
    "NodeMemoryHighUtilization": ("warning", "node", "monitoring", "Node memory above 90% for 15 minutes", 6),
    "KubePersistentVolumeFillingUp": ("warning", "storage", None, "PVC usage above 85%", 5),
    "KubeDeploymentReplicasMismatch": ("warning", "workload", None, "Deployment has not matched expected replicas", 6),
    "ImagePullBackOff": ("warning", "workload", None, "Pods cannot pull image from registry", 5),
    "ClusterOperatorDegraded": ("critical", "operator", "kube", "A cluster operator is reporting Degraded", 2),
    "CertificateExpiringSoon": ("warning", "security", "ingress", "Certificate expires within 14 days", 4),
    "GPUNodeXidError": ("critical", "gpu", "gpu", "NVIDIA XID error reported by GPU driver", 2),
    "GPUUtilizationLow": ("info", "gpu", None, "Allocated GPU idle for over 2 hours", 3),
    "RayClusterPodPending": ("warning", "gpu", None, "Ray worker pods pending, insufficient GPUs", 3),
    "ArgoCDAppOutOfSync": ("info", "gitops", "gitops", "Application has been OutOfSync for over 30 minutes", 7),
    "ArgoCDAppHealthDegraded": ("warning", "gitops", "gitops", "Application health is Degraded", 4),
    "PrometheusRuleFailures": ("info", "monitoring", "monitoring", "Rule evaluations are failing", 2),
    "CPUThrottlingHigh": ("info", "workload", None, "Container CPU throttled above 25%", 6),
}
APPS = ["payments", "catalog", "checkout", "search", "orders", "inventory", "notifications"]
GPU_APPS = ["ml-training", "ray-system"]
OWNERS = ["Platform SRE", "Platform SRE", "Network Ops", "Storage Ops", "App Support", "Security Ops"]

# Only low-signal alerts appear as random background noise; real problems come from the stories below.
BACKGROUND = ["KubePodCrashLooping", "NodeFilesystemSpaceFillingUp", "NodeMemoryHighUtilization", "KubePersistentVolumeFillingUp",
              "KubeDeploymentReplicasMismatch", "CertificateExpiringSoon", "GPUUtilizationLow", "ArgoCDAppOutOfSync",
              "ArgoCDAppHealthDegraded", "PrometheusRuleFailures", "CPUThrottlingHigh"]

# Per-cluster "story" so the triage agent has something real to find.
STORIES = {
    "ocp-prod01": "etcd_disk",    # etcd latency + API burn + workload fallout (self-managed control plane)
    "eks-prod01": "node_pool",    # worker nodes NotReady after a node image rollout
    "gke-test01": "gpu_issue",    # GPU XID + Ray workers pending
    "aks-dev01": "registry",      # ImagePullBackOff across namespaces after a registry credential change
    "aks-prod01": "single_node",  # one worker NotReady, incident on hold
}


def ts(dt):
    return dt.strftime("%Y-%m-%d %H:%M:%S")


def gen_clusters_nodes():
    clusters, nodes = [], []
    for cid, env, plat, ver, region, n, gpu in CLUSTERS:
        story = STORIES.get(cid)
        is_ocp = cid.startswith("ocp")
        not_ready = {"node_pool": 2, "single_node": 1}.get(story, 0)
        degraded_ops = {"etcd_disk": 1, "gpu_issue": 1}.get(story, 0) if is_ocp or story == "gpu_issue" else 0
        clusters.append({
            "cluster_id": cid, "environment": env, "platform": plat, "version": ver,
            "region": region, "node_count": n, "gpu_node_count": gpu,
            "nodes_not_ready": not_ready, "degraded_operators": degraded_ops,
            "api_latency_p99_ms": round(random.uniform(180, 260) + (420 if story == "etcd_disk" else 0), 0),
            "etcd_commit_p99_ms": round(random.uniform(6, 14) + (118 if story == "etcd_disk" else 0), 1) if is_ocp else "",
            "cpu_util_pct": round(random.uniform(38, 66) + (14 if env == "prod" else 0), 1),
            "mem_util_pct": round(random.uniform(48, 74) + (8 if env == "prod" else 0), 1),
            "pods_running": n * random.randint(38, 62),
            "pods_failing": random.randint(0, 3) + {"registry": 19, "etcd_disk": 7, "node_pool": 12}.get(story, 0),
        })
        if not story:
            clusters[-1]["pods_failing"] = 0
        down = 0
        for i in range(1, n + 1):
            if is_ocp and i <= 3:
                role = "master"
            else:
                role = "gpu" if i > n - gpu else "worker"
            status = "Ready"
            if story in ("node_pool", "single_node") and role == "worker" and down < not_ready and i > 5:
                status, down = "NotReady", down + 1
            nodes.append({
                "cluster_id": cid, "node_name": f"{cid}-{role}-{i:02d}", "role": role, "status": status,
                "cpu_util_pct": round(random.uniform(25, 88), 1), "mem_util_pct": round(random.uniform(35, 93), 1),
                "disk_util_pct": round(random.uniform(30, 91), 1),
                "gpu_util_pct": round(random.uniform(5, 95), 1) if role == "gpu" else "",
                "kubelet_version": ver, "age_days": random.randint(20, 600),
            })
    return clusters, nodes


def make_alert(cid, env, name, t, ns=None, labels_extra="", always_firing=False):
    sev, comp, ns_key, summary, _ = ALERT_CATALOG[name]
    if ns is None:
        ns = sys_ns(ns_key, cid) if ns_key else random.choice(GPU_APPS if comp == "gpu" else APPS)
    return {
        "alert_id": f"ALR-{random.randint(100000, 999999)}", "cluster_id": cid, "environment": env,
        "alertname": name, "severity": sev, "component": comp, "namespace": ns,
        "summary": summary + (f" ({labels_extra})" if labels_extra else ""),
        "fired_at": ts(t), "status": "firing" if always_firing or random.random() < 0.9 else "acknowledged",
    }


def story_alert(*args, **kwargs):
    """Alerts that make up a story always fire, so the agent sees them."""
    return make_alert(*args, always_firing=True, **kwargs)


def gen_alerts():
    alerts = []
    for cid, env, _plat, _ver, _region, _n, gpu in CLUSTERS:
        story = STORIES.get(cid)
        pool = [a for a in BACKGROUND if gpu or ALERT_CATALOG[a][1] != "gpu" for _ in range(ALERT_CATALOG[a][4])]
        # Draw the original candidate pool so existing story IDs, changes and times stay stable.
        candidates = [make_alert(cid, env, random.choice(pool), NOW - timedelta(minutes=random.randint(3, 600)))
                      for _ in range({"dev": 4, "test": 5, "prod": 6}[env] + random.randint(0, 3))]
        # Keep unaffected clusters quiet. Retain a standalone warning for on-demand
        # triage and one acknowledged example per affected cluster where available.
        if not story:
            continue
        latest = sorted(candidates, key=lambda alert: alert["fired_at"], reverse=True)
        alerts.extend([a for a in latest if a["status"] == "acknowledged"][:1])
        if story == "registry":
            alerts.extend([a for a in latest if a["status"] == "firing"][:1])
        if story == "etcd_disk":
            t0 = NOW - timedelta(minutes=95)
            for name, off, reps in [("EtcdHighCommitDurations", 0, 1), ("KubeAPIErrorBudgetBurn", 20, 2), ("ClusterOperatorDegraded", 35, 2),
                                    ("KubePodCrashLooping", 40, 2), ("KubeDeploymentReplicasMismatch", 48, 2)]:
                for k in range(reps):
                    alerts.append(story_alert(cid, env, name, t0 + timedelta(minutes=off + k * 3), None, "etcd-backed latency"))
        if story == "node_pool":
            t0 = NOW - timedelta(minutes=70)
            for k in range(2):
                alerts.append(story_alert(cid, env, "KubeNodeNotReady", t0 + timedelta(minutes=k * 2), None, f"node group ng-general, {cid}-worker-{6 + k:02d}"))
            for app in ["orders", "inventory", "checkout"]:
                alerts.append(story_alert(cid, env, "KubeDeploymentReplicasMismatch", t0 + timedelta(minutes=12), app))
            alerts.append(story_alert(cid, env, "KubePodCrashLooping", t0 + timedelta(minutes=15), "orders"))
        if story == "gpu_issue":
            t0 = NOW - timedelta(minutes=140)
            for k in range(2):
                alerts.append(story_alert(cid, env, "GPUNodeXidError", t0 + timedelta(minutes=k * 9), None, f"XID 79 on {cid}-gpu-10"))
            for k in range(3):
                alerts.append(story_alert(cid, env, "RayClusterPodPending", t0 + timedelta(minutes=25 + k * 4), "ray-system"))
        if story == "registry":
            t0 = NOW - timedelta(minutes=55)
            for app in ["payments", "catalog", "search", "orders"]:
                alerts.append(story_alert(cid, env, "ImagePullBackOff", t0 + timedelta(minutes=random.randint(0, 8)), app, "registry pull unauthorized"))
        if story == "single_node":
            alerts.append(story_alert(cid, env, "KubeNodeNotReady", NOW - timedelta(minutes=2500), None, f"{cid}-worker-06"))
    alerts.sort(key=lambda a: a["fired_at"], reverse=True)
    return alerts


CHANGE_DESC = {
    "*": ["Upgrade cluster Kubernetes version", "Rotate ingress certificates", "Roll out Argo CD ApplicationSet update",
          "Patch node image", "Scale node pool", "Update network policy baseline", "Helm upgrade for shared monitoring stack"],
    "ocp": ["Upgrade OpenShift minor version", "Rotate ingress certificates", "Roll out Argo CD ApplicationSet update",
            "Increase etcd disk IOPS tier", "Patch RHCOS node image", "Scale MachineSet", "Update network policy baseline"],
}


def gen_changes():
    rows, n = [], 4000
    types = ["standard", "normal", "normal", "emergency"]
    for cid, env, *_ in CLUSTERS:
        desc = CHANGE_DESC["ocp" if cid.startswith("ocp") else "*"]
        for _ in range(random.randint(2, 3)):
            n += 1
            start = NOW - timedelta(hours=random.randint(8, 120))
            rows.append({"change_id": f"CHG00{n}", "cluster_id": cid, "environment": env, "type": random.choice(types),
                         "short_description": random.choice(desc), "state": random.choice(["Closed", "Closed", "Implement", "Scheduled"]),
                         "risk": random.choice(["low", "moderate", "high"]), "planned_start": ts(start),
                         "planned_end": ts(start + timedelta(hours=2)), "assigned_to": random.choice(OWNERS)})
    # Changes that line up with the stories
    for cid, env, desc_, hrs in [
        ("eks-prod01", "prod", "Roll out new EKS node AMI to node group ng-general", 1.4),
        ("aks-dev01", "dev", "Rotate container registry pull credentials", 1.1),
        ("ocp-prod01", "prod", "Roll out Argo CD ApplicationSet update", 2.2),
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
        ("INC0041201", "ocp-prod01", "prod", 2, "In Progress", "Elevated API latency and slow deployments on ocp-prod01", "Platform SRE", 90),
        ("INC0041188", "eks-prod01", "prod", 1, "New", "Orders and inventory pods unavailable after node loss", "", 62),
        ("INC0041175", "gke-test01", "test", 3, "Assigned", "Ray workers stuck pending, GPU node reporting XID errors", "Platform SRE", 135),
        ("INC0041169", "aks-dev01", "dev", 3, "New", "Image pull failures across multiple namespaces", "", 50),
        ("INC0041102", "aks-prod01", "prod", 3, "On Hold", "Intermittent worker node NotReady, awaiting cloud provider reply", "Platform SRE", 2600),
        ("INC0041044", "gke-prod01", "prod", 4, "Resolved", "Certificate warning on legacy ingress", "Network Ops", 4300),
        ("INC0040987", "ocp-prod01", "prod", 3, "Resolved", "PVC filling up in orders namespace", "Storage Ops", 5200),
        ("INC0040950", "eks-test01", "test", 4, "Closed", "Argo CD app drift on test", "App Support", 7200),
    ]
    out = []
    for num, cid, env, prio, state, sd, grp, age in rows:
        opened = NOW - timedelta(minutes=age)
        out.append({"incident_number": num, "cluster_id": cid, "environment": env, "priority": prio, "state": state,
                    "short_description": sd, "assignment_group": grp, "opened_at": ts(opened),
                    "updated_at": ts(opened + timedelta(minutes=min(age - 1, random.randint(5, 40)))),
                    "caller": random.choice(["monitoring-integration", "monitoring-integration", "oncall-sre", "app-owner"])})
    return out


def write(name, rows):
    with open(OUT / name, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)
    print(f"{name}: {len(rows)} rows")


def gen_vulnerabilities():
    """Real public advisories with simulated, unverified cluster assignments."""
    snapshot = json.loads((OUT / "cve_feed_snapshot.json").read_text())
    advisories = {item["advisory_id"]: item for item in snapshot["items"]}
    mapping = {"aks": "CVE-2025-1974", "eks": "CVE-2025-1974",
               "ocp": "CVE-2025-5187", "gke": "CVE-2025-4563"}
    rows = []
    for cid, env, *_ in CLUSTERS:
        if env == "test" and not cid.startswith("gke-"):
            continue
        if env == "dev" and not cid.startswith("aks-"):
            continue
        advisory = advisories[mapping[cid.split("-")[0]]]
        rows.append({
            **advisory, "cluster_id": cid, "environment": env,
            "potential_impact": "Applicability unverified. This simulated match needs component, version and configuration checks against the advisory.",
            "triage_status": "Investigating" if cid.startswith("eks-") else "Needs triage",
            "assessment_basis": "Simulated cluster assignment", "source": snapshot["source"],
            "feed_url": snapshot["feed_url"], "feed_updated_at": snapshot["feed_updated_at"],
            "updated_at": ts(NOW),
        })
    return rows


if __name__ == "__main__":
    import argparse

    ap = argparse.ArgumentParser(description="Generate OpsPilot sample CSVs")
    for env in ("dev", "test", "prod"):
        ap.add_argument(f"--{env}", type=int, default=CLUSTER_COUNTS[env], help=f"{env} clusters per platform (default {CLUSTER_COUNTS[env]})")
    args = ap.parse_args()
    CLUSTERS = build_clusters({"dev": args.dev, "test": args.test, "prod": args.prod})

    c, n = gen_clusters_nodes()
    write("clusters.csv", c)
    write("nodes.csv", n)
    write("alerts.csv", gen_alerts())
    write("incidents.csv", gen_incidents())
    write("changes.csv", gen_changes())
    write("vulnerabilities.csv", gen_vulnerabilities())
    (OUT / "as_of.txt").write_text(ts(NOW) + "\n")
