# CASE-102 · Unpublished release tag
case | aks | test | manifest | ImagePullBackOff | container_registry

## [case] Symptoms and resolution
In this simulated AKS test incident, ImagePullBackOff followed a deployment. The registry returned manifest unknown for an image tag that had never been published. The release owner corrected the reference and confirmed the intended digest was running. The registry credentials were unchanged.
