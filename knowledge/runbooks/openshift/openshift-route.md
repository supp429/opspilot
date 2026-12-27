# OpenShift cluster operator degradation
runbook | ocp | all | operator | ClusterOperatorDegraded | cluster_operator

## [diagnosis] ClusterOperatorDegraded investigation
Identify the affected OpenShift operator. Compare its Degraded, Available and Progressing conditions. Check the condition messages, operator pod events and recent configuration changes. Use the operator namespace to narrow the investigation.

## [recovery] Recovery verification
Confirm that the affected operator becomes Available and that Degraded clears. Verify the affected service independently before marking the incident resolved.
