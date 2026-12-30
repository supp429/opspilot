# ImagePullBackOff investigation for registry DNS failures
runbook | all | all | dns | ImagePullBackOff | container_registry

## [diagnosis] Registry hostname lookup
A pull error containing “no such host” means the runtime could not resolve a hostname needed for the pull. Compare the registry hostname in the image reference with the approved release and the hostname in the failed lookup. A DNS failure leaves the tag and pull permissions unverified.

## [recovery] Registry name and DNS recovery
Confirm the intended registry with the workload owner. If the hostname is wrong, propose the approved image reference for human review. If it is correct, ask the platform team to check name resolution from the affected node before changing the image or its credentials.

## [verification] Verify the pull after DNS recovery
Confirm the node can resolve the intended hostname and the runtime pulls the approved digest. Check the updated workload's readiness and application health independently. An expired event or a deleted pod cannot confirm recovery.
