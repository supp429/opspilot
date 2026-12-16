"""Static runbook knowledge for the rules-based fallback.

Phase 3 replaces this with RAG over your own runbooks, wikis and past incidents.
"""

PLAYBOOKS = [
    {
        "match_any": {"EtcdHighCommitDurations", "EtcdMembersDown"},
        "title": "etcd storage latency degrading the control plane",
        "cause": "etcd disk commit latency is high, which slows API server responses and cascades into operators and workloads.",
        "steps": [
            "Check etcd disk latency and fsync metrics on the control plane nodes (etcd_disk_wal_fsync_duration_seconds).",
            "Look for noisy neighbors or storage throttling on the master node disks.",
            "If a recent change touched storage or GitOps sync load, consider pausing syncs.",
            "Escalate to the infrastructure team if latency stays above 100ms after the checks.",
        ],
    },
    {
        "match_any": {"KubeNodeNotReady", "KubeletDown"},
        "title": "Worker node loss reducing workload capacity",
        "cause": "One or more nodes dropped out of Ready, so their pods were evicted and deployments lost replicas.",
        "steps": [
            "Run oc describe node on the affected nodes and check kubelet and CRI-O status.",
            "Check the machine and MachineHealthCheck status; confirm auto-remediation is replacing the node.",
            "Verify whether a recent OS patch or reboot window overlaps the failure.",
            "Confirm affected deployments recover once replacement capacity joins.",
        ],
    },
    {
        "match_any": {"GPUNodeXidError"},
        "title": "GPU hardware or driver fault blocking GPU workloads",
        "cause": "The NVIDIA driver reported an XID error on a GPU node, so GPU capacity is reduced and Ray workers cannot schedule.",
        "steps": [
            "Run nvidia-smi and check dmesg for the XID code on the affected node.",
            "Cordon and drain the GPU node; reset the GPU or reboot if the XID is recoverable.",
            "If the XID repeats, open a hardware case with the vendor.",
            "Check GPU operator pods and re-run pending Ray workloads after capacity returns.",
        ],
    },
    {
        "match_any": {"ImagePullBackOff"},
        "title": "Image pulls failing across namespaces",
        "cause": "Many namespaces fail to pull images at once, which points to the registry or its storage rather than the applications.",
        "steps": [
            "Check the image-registry operator status and registry pod logs.",
            "Verify registry storage backend health and credentials.",
            "Review the change that touched registry storage config and consider rollback.",
            "Retry the failed pods after the registry is healthy.",
        ],
    },
    {
        "match_any": {"ClusterOperatorDegraded", "ClusterOperatorDown"},
        "title": "Cluster operator degraded",
        "cause": "A cluster operator reports degraded, often a downstream effect of a node, storage or control plane issue.",
        "steps": [
            "Run oc get co and inspect the degraded operator's conditions.",
            "Check operator pod logs in its namespace.",
            "Look for correlated node or control plane alerts.",
        ],
    },
]

GENERIC = {
    "title": "Related alerts on one cluster",
    "cause": "Several alerts fired close together on the same cluster. No known pattern matches, so treat as a possible shared cause.",
    "steps": [
        "Open each alert and review its namespace and component for a common thread.",
        "Check recent changes on this cluster.",
        "Escalate to the platform on-call if impact is growing.",
    ],
}
