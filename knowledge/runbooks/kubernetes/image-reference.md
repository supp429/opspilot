# ImagePullBackOff and missing images
runbook | all | all | manifest | ImagePullBackOff | container_registry

## [diagnosis] Image tag or digest
For a manifest unknown or image not found event, compare the requested repository, tag and digest with the published release. Check that the registry contains the desired architecture. A missing manifest calls for a release check before changing permissions.

## [recovery] Recovery for missing images
Have the release owner publish the approved artifact or correct the workload reference under change control. Confirm a successful pull of the intended digest and verify rollout readiness.
