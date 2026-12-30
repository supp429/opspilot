# Kubernetes monitoring and remediation lab

Run OpsPilot against a disposable local cluster. The `checkout` Deployment starts
one Pod with an unavailable image. `k8s-monitoring-agent` reads current pod status and matching
events through [Kubernetes MCP](https://github.com/containers/kubernetes-mcp-server/tree/v0.2.0).
It publishes alerts to the `opspilot_lab` PostgreSQL schema. `k8s-triage-agent`
investigates active alerts and saves its checks and findings in the same schema. The
sample dashboard keeps its own operational data. Both can search the reviewed runbooks.

## Set up the lab

Complete [local development](../../README.md#local-development) first. For this lab,
install [kind](https://kind.sigs.k8s.io/docs/user/quick-start/) and
[kubectl](https://kubernetes.io/docs/tasks/tools/install-kubectl-linux/) under
`$HOME/.local/share/opspilot-lab/bin`. The tested versions were kind v0.33.0,
Kubernetes v1.37.0 and kubectl v1.38.0. Run these commands from `backend/`.

```sh
uv sync --locked
npm install --prefix . --no-save --no-package-lock --ignore-scripts kubernetes-mcp-server@0.2.0
umask 077
LAB="$HOME/.local/share/opspilot-lab"
"$LAB/bin/kind" create cluster --name opspilot-lab --kubeconfig "$LAB/admin.conf" --wait 120s
"$LAB/bin/kubectl" --kubeconfig "$LAB/admin.conf" --context kind-opspilot-lab apply -f lab/monitor.yaml
"$LAB/bin/kubectl" --kubeconfig "$LAB/admin.conf" --context kind-opspilot-lab -n opspilot-lab create -f lab/checkout.yaml
sh lab/reader.sh
```

These operator steps create the namespace, a service account with a
[namespace Role](https://kubernetes.io/docs/reference/access-authn-authz/rbac/)
for listing pods and events, a RoleBinding and the [checkout Deployment](checkout.yaml).
Create the Deployment only once on a new cluster. Reapplying its initial template
would restore the failing image after a successful repair. The setup script
requests an [eight-hour token](https://kubernetes.io/docs/reference/kubectl/generated/kubectl_create/kubectl_create_token/)
and writes a private `reader.conf`. Run `sh lab/reader.sh` to renew it.
Keep the administrator and reader files outside the repository.

## Run and verify

From `backend/`, run `uv run python -m app.rag --keywords-only` if the shared index
does not yet include the [DNS runbook](../../knowledge/runbooks/kubernetes/image-pull-dns.md).
For optional GPT check selection, set the [planner variables](#enable-the-hybrid-planner)
in each terminal before starting the processes below.

In one terminal, run the worker. It initializes the lab schema and polls every
60 seconds. Use `--once` for a single scan.

```sh
OPSPILOT_K8S_LAB=1 uv run python -m app.monitor
```

After the first successful scan, start the UI in another terminal from `backend/`.

```sh
OPSPILOT_K8S_LAB=1 uv run uvicorn app.main:app --host 127.0.0.1 --port 8001
```

Open [the lab dashboard](http://127.0.0.1:8001). Select **Refresh** to see the
latest scan. Open **Clusters** for `kind-dev01` and the pod evidence in `opspilot-lab`. Ask
**Why is ImagePullBackOff happening in kind-dev01?** Use `env: "dev"` or
`env: "all"` when sending an assistant request directly to the API.

- Both agents can call only `pods_list_in_namespace` and `events_list` over stdio.
  They filter events by pod UID and retain known reason codes. A new alert requires
  a current `ImagePullBackOff` waiting state. The first pull may show
  `ErrImagePull` until Kubernetes backs off.
- An unchanged scan reuses the investigation. A failed scan retains the last
  snapshot. Check **Agent activity** for its time and the most recent attempt.
  Removing a pod cannot verify recovery.
- In **Investigations**, open the relevant investigation and use the run selector. Compare the image,
  recognized error, checks, assessment and runbook citations across runs.
  For `registry.invalid/opspilot/checkout:missing`, a `no such host` error
  indicates that DNS resolution failed before the node could ask the registry
  for the manifest. The tag remains unverified. OpsPilot has no registry client.
- The default lab is read-only. To allow a single approved image correction,
  follow [Review a live image change](#review-a-live-image-change).

## Enable the hybrid planner

The lab defaults to rules and local keyword retrieval. To enable GPT for
ambiguous investigation decisions only, configure the existing OpenRouter key
in the ignored root `.env` and run this in both the worker and web terminals.

```sh
export OPSPILOT_K8S_LAB=1 OPSPILOT_TRIAGE_PLANNER=openrouter LLM_PROVIDER=''
```

With one recognized error, rules select guidance without a planner call. Otherwise
GPT can choose a pod event check, a review of available change records, a runbook
search or human review. It sees error categories, event reasons, counts and check
names. The backend controls every argument and verifies the exact pod, container
and image before reading events. A changed target stops the check.

Each investigation allows two planner calls. With no key, a timeout or an invalid
choice, rules select the remaining checks. If the evidence stays inconclusive,
the finding requests human review. **Analysis and sources** shows the planner
separately from the rules that assess the result.

To return to local operation, unset `OPSPILOT_TRIAGE_PLANNER`, keep `LLM_PROVIDER`
empty and restart both processes. Explicitly exporting a hosted `LLM_PROVIDER`
also enables general model use, which can send scoped records and passages to
the provider.

## Handle Needs review

On the computer running OpsPilot, open **Investigations → Needs review** and
open the latest assessment. **Human review** opens automatically. On a triaged
case, expand it to record a decision. Each decision is timestamped in the
investigation history. The menu shows only actions available for that assessment.

| Action | What happens |
| --- | --- |
| Provide additional context | Pick a lead, such as a recent image change. The supervisor requests the relevant check. |
| Request further investigation | Choose which read-only check to perform first. The new assessment stays in the same history. |
| Confirm diagnosis | Record your assessment. The agent independently checks current evidence. Conflicting or missing evidence keeps the case open. |
| Mark as false positive | Choose a reason. Find the dismissed assessment under **All**. Monitoring continues and the source alert keeps its status. |
| Resolve manually | Report an external checkout repair. OpsPilot checks ownership, the pinned image, rollout and HTTP probes. Failed or incomplete verification keeps the case open. |
| Escalate | Assign the case to a team in OpsPilot. Contact the team separately. |

A review decision cannot patch Kubernetes. When OpsPilot recognizes a supported
failure, **Prepare proposal** starts a separate review of the exact image change.
For a missing manifest outside the original exercise, the lab must have a
verified recovery to the pinned digest on an earlier generation of the same
Deployment UID. A pull event must match the pod and requested image. A generic
`not found` message is insufficient. A replacement Deployment needs its own history.

## Review a live image change

Keep the monitoring process running without write access. The optional
[executor manifest](remediation.yaml) adds a restricted `opspilot-executor`
service account. Its [Role](https://kubernetes.io/docs/reference/access-authn-authz/rbac/)
permits get and patch on that Deployment and get on ReplicaSets in the lab namespace.
OpsPilot limits the patch to one image field. The identity cannot read Secrets.

From `backend/`, run these operator setup commands once on the dedicated kind
cluster. Create the fixture only if it does not already exist. The image is the
official Python 3.12 Alpine runtime for the small HTTP app in the Deployment.

```sh
LAB="$HOME/.local/share/opspilot-lab"
"$LAB/bin/kubectl" --kubeconfig "$LAB/admin.conf" --context kind-opspilot-lab -n opspilot-lab create -f lab/remediation.yaml
sh lab/reader.sh executor
docker exec opspilot-lab-control-plane crictl pull docker.io/library/python@sha256:3ed2b2d6f92e4b4fce1ae0ea0e6759f05799626387ec288962e947565ab7d3dc
```

Run `sh lab/reader.sh executor` to renew the separate eight-hour executor token.
Restart the worker after upgrading an existing lab so it initializes the change
tables. Start the **web server only** with the extra flag below. Keep it on
loopback with no proxy. The lab relies on the local computer as its trust
boundary and does not authenticate individual users.

```sh
OPSPILOT_K8S_LAB=1 OPSPILOT_K8S_ADMIN=1 uv run uvicorn app.main:app --host 127.0.0.1 --port 8001 --no-proxy-headers
```

1. In [the lab dashboard](http://127.0.0.1:8001), open **Clusters → kind-dev01 →
   Investigate** for the generated `checkout-…` Pod. Choose **Prepare proposal**.
2. Check the Deployment, version, container, before and after images, risk and
   expiry. Rejecting or requesting revision stops the change. Start a fresh
   investigation to reconsider. An expired proposal can be prepared again.
3. **Approve and execute → Confirm live change** requests a real one-time write.
   The agent rechecks the latest investigation and live ownership chain. Kubernetes
   must match the Deployment UID, resource version, container and old image atomically.
   The ten-minute review window ends on the first decision.
4. **Change history** records the decision and outcome. Recovery requires a completed
   rollout and a new, owned Pod passing HTTP startup and readiness probes. An unknown
   outcome keeps the investigation open. **Recheck recovery** only repeats reads.
   No automatic rollback is performed. The original invalid image is unsafe to restore.

To disable execution, restart the server without `OPSPILOT_K8S_ADMIN`.

## Use the combined fleet

Use this setup to work from the [main dashboard](http://127.0.0.1:8000).
Complete the cluster and executor setup above. The standalone UI on port 8001
is optional. Keep one read-only worker running in its own terminal from
`backend/`. Restart it after upgrading to initialize the lab tables.

```sh
OPSPILOT_K8S_LAB=1 OPSPILOT_TRIAGE_PLANNER=openrouter LLM_PROVIDER='' uv run python -m app.monitor
```

Build the current frontend with `npm run build` from `frontend/`. In a new
terminal from `backend/`, replace the usual web server on port 8000 with
the following command. Leave `OPSPILOT_K8S_LAB` and `LLM_PROVIDER` unset in
this terminal. The sample assistant can still use the root `.env`. Omit
`OPSPILOT_TRIAGE_PLANNER=openrouter` in both terminals for rules-only planning.

```sh
OPSPILOT_FLEET_LAB=1 OPSPILOT_K8S_ADMIN=1 OPSPILOT_TRIAGE_PLANNER=openrouter \
  uv run uvicorn app.main:app --host 127.0.0.1 --port 8000 --no-proxy-headers
```

**Overview** summarizes health and work in progress. **Clusters** shows
`kind-dev01` under **Development** with its own scan time and exercise controls.
The dashboard checks for new lab results every 12 seconds. The worker scans
about once a minute. Cluster health is **Unknown** when no pull failure is
observed because node and operator health are outside this monitor's scope.
Use **Ask** on the cluster or name `kind-dev01` in chat to select live evidence.
General questions use the sample records.

1. A new lab starts with a failing image. If checkout is already healthy,
   select **Clusters → kind-dev01 → Start exercise**. Review the Deployment
   version, container, current digest and proposed image
   `registry.invalid/opspilot/checkout:missing`. **Cancel** stops the review.
   **Confirm live exercise** changes the real lab Deployment and stalls its
   rollout. This may interrupt the lab service.
2. Wait for **ImagePullBackOff**. Open **Pod evidence** and **Investigate**
   to see the pull error, checks and sources. **Agent activity** shows the
   latest successful scan and previous investigations.
3. Select **Prepare proposal** and review the separate repair. Only **Approve
   and execute → Confirm live change** authorizes the pinned working image.
   Both approvals are single-use and expire after ten minutes. OpsPilot
   checks the current target again before dispatching either change.
4. Look for **Recovery verified** and inspect **Change history**. If verification
   is inconclusive, **Recheck recovery** reads fresh evidence without repeating
   the patch. A new exercise requires a healthy checkout and a recent scan.

## Stop the lab

Stop both processes with Ctrl+C. To discard the cluster, use its dedicated
configuration. This leaves the PostgreSQL history intact.

```sh
LAB="$HOME/.local/share/opspilot-lab"
"$LAB/bin/kind" delete cluster --name opspilot-lab --kubeconfig "$LAB/admin.conf"
```
