# CASE-103 · OpenShift ingress configuration
case | ocp | prod | operator | ClusterOperatorDegraded | cluster_operator

## [case] Symptoms and resolution
In this simulated production incident, an OpenShift ingress operator reported ClusterOperatorDegraded after a configuration update. An invalid certificate reference prevented the router rollout. After approval, the operator restored the previous reference, checked the route and verified that the Degraded condition cleared.
