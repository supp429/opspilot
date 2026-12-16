"""Static runbook knowledge for the rules-based fallback.

Phase 3 replaces this with RAG over your own runbooks, wikis and past incidents.
"""

PLAYBOOKS = [
    {
        "match_any": {"EtcdHighCommitDurations", "EtcdMembersDown"},
        "title": "etcd storage latency degrading the control plane",
        "cause": "etcd disk commit latency is high, which slows API server responses and cascades into operators and workloads.",
        "steps": [
            "Check etcd disk latency and fsync metrics on the control plane nodes (etcd_disk_wal_fsync_duration_seconds). Applies to self-managed control planes such as OpenShift.",
            "Look for noisy neighbors or storage throttling on the control plane node disks.",
            "If a recent change touched storage or GitOps sync load, consider pausing syncs.",
            "Escalate to the infrastructure team if latency stays above 100ms after the checks.",
        ],
    },
    {
        "match_any": {"KubeNodeNotReady", "KubeletDown"},
        "title": "Worker node loss reducing workload capacity",
        "cause": "One or more nodes dropped out of Ready, so their pods were evicted and deployments lost replicas.",
        "steps": [
            "Run kubectl describe node on the affected nodes and check kubelet and container runtime status.",
            "Check node pool or node group health (MachineHealthCheck on OpenShift) and confirm the node is being replaced.",
            "Verify whether a recent node image rollout, OS patch or reboot window overlaps the failure.",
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
            "Check the registry the images come from (ACR, ECR, Artifact Registry or the OpenShift internal registry) and its status.",
            "Verify pull credentials: imagePullSecrets, workload identity or the node role allowed to pull.",
            "Review any recent change to registry credentials or config and consider rolling it back.",
            "Retry the failed pods after the registry is healthy.",
        ],
    },
    {
        "match_any": {"ClusterOperatorDegraded", "ClusterOperatorDown"},
        "title": "Cluster operator or add-on degraded",
        "cause": "A cluster operator reports degraded, often a downstream effect of a node, storage or control plane issue.",
        "steps": [
            "On OpenShift run oc get co; elsewhere check the failing add-on or operator deployment.",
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
