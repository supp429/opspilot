# Week 3 | How OpsPilot investigates a live Kubernetes alert

[OpsPilot overview](https://github.com/supp429/opspilot/blob/main/README.md) · [Safety boundaries](../../AGENTS.md#safety-boundaries-for-all-agents) · [Future integrations](../future/k8s_agents.md)

An on-call engineer can open an investigation and see which image failed, what
Kubernetes reported, which checks ran and what remains unverified. The background
worker starts the investigation even when nobody has the dashboard open.

```mermaid
flowchart TD
    K["kind-dev01 · opspilot-lab"] --> M["Read-only Kubernetes MCP"]
    M -->|"Pod status and event reasons"| A["k8s-monitoring-agent"]
    A -->|"Versioned alert"| D[("PostgreSQL · opspilot_lab")]
    D -->|"New or changed evidence"| W["Background worker"]
    W --> S1["Investigation supervisor · local rules"]
    C["Assistant"] -->|"On demand"| S1
    S1 --> T["k8s-triage-agent"]
    T --> E{"One clear error?"}
    E -->|Yes| R["Match reviewed guidance and assess"]
    E -->|No| P["Choose next check · optional GPT"]
    P -->|"Read available evidence"| X["Pod events, change records or runbooks"]
    X --> E
    P -->|"Inconclusive or target changed"| H["Human review"]
    H --> D
    R -->|"Save steps, sources and finding"| D
    D --> C
    D -->|"Eligible checkout failure"| A1["k8s-admin-agent prepares proposal"]
    A1 --> Q{"Local human approval?"}
    Q -->|Reject or revise| S["Stop and record decision"]
    Q -->|Approve| V{"Target and evidence unchanged?"}
    V -->|No| S
    V -->|Yes| X1["Apply one conditional image patch"]
    X1 --> X2["Verify rollout and HTTP probes"]
    X2 --> D
```

## Follow the checkout failure

1. **Detect.** Every 60 seconds, `k8s-monitoring-agent` reads the live lab namespace.
   The Pod managed by the `checkout` Deployment enters [ImagePullBackOff](https://kubernetes.io/docs/concepts/containers/images/#imagepullbackoff).
   Current status opens the alert. Matching events provide supporting evidence.
2. **Investigate.** The requested image is `registry.invalid/opspilot/checkout:missing`.
   The waiting message contains `no such host`. This tells `k8s-triage-agent` that
   the node could not resolve the registry hostname. Rules select the DNS runbook
   without calling GPT. The tag is still unverified because the pull failed before
   the node reached the registry.
3. **Review.** Open a case under **Investigations** and expand an assessment in
   **Investigation history** to see its checks and citations. Ask **Compare the last
   two assessments** in the top bar, or ask **Why is ImagePullBackOff
   happening in kind-dev01?** The next check is to confirm the intended hostname
   and DNS resolution from the affected node.

## How the agent decides what to do next

The LangGraph loop tracks the failure signals, checks already performed,
retrieved guidance and remaining model calls. With ambiguous evidence, GPT
can choose an available read-only check or request human review. It receives
categories and counts, and cannot supply a command, target or tool arguments.
OpsPilot rechecks the pod UID, container, image and state before using matching
events. New evidence can change which runbook applies.

Two planner calls are allowed per investigation. Missing credentials, a timeout
or an invalid choice return control to rules. A changed target or unresolved
conflict sends the finding to human review. PostgreSQL keeps each run with its
record versions and results. Unchanged scans reuse the existing finding.

## Where a human takes over

The lab uses one `checkout` Deployment. Monitoring stays read-only when the optional executor is disabled.
Open **Clusters → kind-dev01 → Investigate** on either dashboard. Only
`k8s-admin-agent` can apply the proposed image change. It confirms the live
Pod → ReplicaSet → Deployment relationship and proposes a pinned Python image
for the lab HTTP application.

The local engineer reviews the cluster, namespace, resource version, container,
image diff and risk. **Reject** and **Request revision** stop execution.
An approval is valid once within a ten-minute window. OpsPilot saves the decision
in PostgreSQL and rechecks the evidence before using a dedicated service account
and the Kubernetes Python SDK. A conditional patch fails if the target changed.

Verification requires a completed rollout, a replacement Pod under the same
Deployment and successful HTTP startup and readiness probes. A missing Pod or an
accepted patch cannot prove recovery. An uncertain outcome stays open. The
engineer can request another read-only check without repeating the write.
Use **Change history** to see the decision and verification outcome.

## Repeat the exercise from the main dashboard

The [local dashboard](http://127.0.0.1:8000) shows `kind-dev01` in Development
alongside the sample clusters. The live card uses the latest Kubernetes scan.
Its data, chat context, run IDs and approvals stay separate from sample records.
Monitoring covers image pull failures, so **Unknown** is expected when there
is no alert and broader cluster health is unavailable.

1. With checkout healthy, choose **Clusters → kind-dev01 → Start exercise**. Review the current image
   digest and the exact change to `registry.invalid/opspilot/checkout:missing`.
   **Confirm live exercise** stalls the real lab rollout. Cancel to leave it alone.
2. After the monitor detects the failed pull, open **Pod evidence** or ask
   **Why is ImagePullBackOff happening in kind-dev01?** Open **Investigate**
   for the saved checks and runbook citations.
3. Choose **Prepare proposal**. Restoring the working image requires a new human
   decision through **Approve and execute → Confirm live change**. Look for
   **Recovery verified** after the rollout and probe checks.
