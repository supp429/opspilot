// Anchor the question to the displayed group even if a cluster has several findings.
export function findingQuestion(finding) {
  const target = `${finding.alert_ids[0]} on ${finding.cluster_id}`
  return finding.alert_names.includes('ImagePullBackOff')
    ? `Why is ImagePullBackOff happening for ${target}?`
    : `Explain triage and next steps for ${target}`
}
