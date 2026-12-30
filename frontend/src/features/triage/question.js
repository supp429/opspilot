// A resolved member of a group should not hide its remaining active alerts.
export function focusAlert(finding, evidence = []) {
  const active = new Set(evidence.filter(e => e.role === 'subject' && e.present &&
    ['firing', 'acknowledged'].includes(e.current_status)).map(e => e.snapshot.source_id))
  return finding.alert_ids.find(id => active.has(id)) ?? finding.alert_ids[0]
}

// Anchor the question to the displayed group even if a cluster has several findings.
export function findingQuestion(finding) {
  const target = `${finding.alert_ids[0]} on ${finding.cluster_id}`
  return finding.alert_names.includes('ImagePullBackOff')
    ? `Why is ImagePullBackOff happening for ${target}?`
    : `Explain triage and next steps for ${target}`
}
