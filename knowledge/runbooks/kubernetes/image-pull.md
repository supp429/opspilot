# ImagePullBackOff troubleshooting
runbook | all | all | access | ImagePullBackOff | container_registry

## [overview] What ImagePullBackOff means
The container runtime could not fetch an image. Kubernetes waits longer between retries. Read the earliest failed pull event for the pod, including the namespace, image reference and registry response. The backoff message alone does not identify the cause.

## [diagnosis] Registry authentication
An unauthorized or denied registry response points to an authentication or authorization problem. Identify the pull identity for the affected pod and its repository. Check the service account and imagePullSecrets references in the pod's namespace, or the node's registry identity. Verify pull permissions and compare recent credential changes with the first failure. Do not display secret values.

## [recovery] Recovery after access is restored
If access is wrong, ask the responsible operator to restore the correct registry permission or credential through the approved change process. Check for a successful pull on each affected workload and confirm pods become Ready. Verify that new pull errors stop before closing the incident.
