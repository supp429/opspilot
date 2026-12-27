# CASE-101 · Registry access after rotation
case | aks | dev | access | ImagePullBackOff | container_registry

## [case] Symptoms and resolution
In this simulated resolved AKS development incident, several workloads stopped downloading container images after registry credential rotation. Events reported unauthorized access. The registry audit trail showed that the old identity no longer had pull permission. The operator corrected the service account credential reference and observed successful pulls in each affected namespace. This case is a comparison, not evidence of the current cause.
