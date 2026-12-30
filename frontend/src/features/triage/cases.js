import { selectCases, stages } from '../overview/operations.js'

export const environments = { prod: 'Production', test: 'Test', dev: 'Development' }
export const tabs = { active: 'Active', review: 'Needs review', approval: 'Awaiting approval', resolved: 'Resolved', '': 'All' }
export const extraStages = { recent: 'Triaged in 24h', recovered: 'Recovered in 24h', live: 'Live findings' }
export const triggers = { background: 'Background', on_demand: 'On demand', dashboard: 'Dashboard', assistant: 'Assistant' }

export function briefId(uid, prefix) {
  return uid ? prefix + '-' + uid.slice(0, 8).toUpperCase() : prefix
}
export const caseId = item => briefId(item.investigation_uid, item.live ? 'LAB' : 'SMP')

// Label the observed symptoms. The agent's diagnosis belongs with its evidence.
export function caseTitle(item) {
  const has = name => item.alert_names?.includes(name)
  if (has('ImagePullBackOff')) {
    if (item.missing_subjects) return 'Image pull evidence unavailable'
    if (item.denied) return 'Registry access denied'
    return item.workload ? 'Image pull failure on ' + item.workload : 'Container image pull failure'
  }
  if (has('KubeNodeNotReady')) return has('KubeDeploymentReplicasMismatch') ? 'Node loss and unavailable replicas' : 'Worker node not ready'
  if (has('KubeAPIErrorBudgetBurn') && has('ClusterOperatorDegraded')) return 'API errors and degraded operators'
  if (has('GPUNodeXidError') && has('RayClusterPodPending')) return 'GPU errors and pending Ray pods'
  if (has('NodeMemoryHighUtilization')) return 'High node memory usage'
  return item.title
}

function searchable(item) {
  return [caseId(item), item.investigation_uid, item.title, caseTitle(item), item.cluster_id,
    environments[item.environment], stages[item.stage][0], item.assignee, item.workload, ...item.alert_ids ?? [],
    ...item.alert_names ?? [], ...item.namespaces ?? [], ...item.context_ids ?? [],
    ...(item.record_uids ?? []).map(uid => 'REC-' + uid), ...(item.run_uids ?? []).map(uid => 'RUN-' + uid)]
    .join(' ').toLowerCase()
}

const severity = { critical: 0, warning: 1, info: 2 }
const priority = { prod: 0, test: 1, dev: 2 }
export function filterCases(ops, { stage = 'active', env, level, store, sort, query, cluster }) {
  const words = query?.trim().toLowerCase().split(/\s+/).filter(Boolean)
  const cases = ops.cases.filter(item => {
    if (cluster && item.cluster_id !== cluster) return false
    if (env && env !== 'all' && item.environment !== env) return false
    if (level && item.severity !== level) return false
    if (store && item.live !== (store === 'lab')) return false
    if (!words?.length) return true
    const text = searchable(item)
    return words.every(word => text.includes(word))
  })
  const subset = key => key === 'active' ? cases.filter(c => c.stage !== 'resolved' && c.stage !== 'dismissed')
    : selectCases({ ...ops, cases }, key)
  const rows = subset(stage).sort((a, b) => {
    const time = Date.parse(b.updated_at) - Date.parse(a.updated_at)
    if (sort === 'recent') return time
    if (sort === 'alerts') return b.alerts - a.alerts || time
    if (sort === 'rank') return (b.score || 0) - (a.score || 0) || time
    return severity[a.severity] - severity[b.severity] || priority[a.environment] - priority[b.environment]
      || b.alerts - a.alerts || time
  })
  const counts = Object.fromEntries(Object.keys(tabs).map(key => [key, subset(key).length]))
  return { rows, counts }
}

export function capturedRecord({ snapshot: s, version, record_uid }) {
  const names = { alert: 'alert_id', incident: 'incident_number', change: 'change_id' }
  return { ...s.attributes, snapshotVersion: version, record_id: s.record_id, record_uid, [names[s.record_type]]: s.source_id,
    cluster_id: s.cluster_id, environment: s.environment, severity: s.severity,
    ...(s.record_type === 'alert' ? { alertname: s.title, status: s.status } : { short_description: s.title, state: s.status }) }
}
