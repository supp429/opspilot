// A successful API response can still contain an old Kubernetes snapshot.
export function monitorIssue(monitor, lab, unavailable) {
  if (unavailable) return 'Unavailable'
  if (monitor?.failed || monitor?.status === 'Scan failed') return 'Scan failed'
  if (lab?.stale || monitor?.status === 'No recent signal') return 'Stale'
  return null
}
