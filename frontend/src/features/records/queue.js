export const recordId = row => row.alert_id ?? row.incident_number ?? row.change_id
export const recordKind = row => row.alert_id ? 'Alert' : row.incident_number ? 'Incident' : 'Change'
export const matchesFinding = (row, f) => f.cluster_id === row.cluster_id && (
  row.alert_id ? f.alert_ids.includes(row.alert_id) :
  row.incident_number ? f.incident_numbers.includes(row.incident_number) :
  f.related_changes.some(change => change.change_id === row.change_id)
)

const severity = { critical: 0, warning: 1, info: 2 }
export const defaultQueue = alerts => ({
  search: '', level: '', env: '', status: '', cluster: '', coverage: '',
  sort: alerts ? 'time' : 'level', desc: alerts, page: 1, size: 10,
})

export function queueRows(rows, filters, grouped) {
  const { search, level, env, status, cluster, coverage, sort, desc, size } = filters
  const tokens = search.trim().toLowerCase().split(/\s+/)
  const selected = rows.filter(r => {
    if (level && (r.severity || 'P' + r.priority) !== level) return false
    if (status && (r.status || r.state) !== status) return false
    if (env && r.environment !== env || cluster && r.cluster_id !== cluster) return false
    if (coverage && (r.status !== 'firing' || grouped.has(r.alert_id) !== (coverage === 'grouped'))) return false
    const text = [recordId(r), r.alertname, r.summary, r.cluster_id, r.namespace, r.component,
      r.short_description, r.assignment_group, r.record_id, r.record_uid && 'REC-' + r.record_uid].join(' ').toLowerCase()
    return tokens.every(token => text.includes(token))
  })
  const value = r => ({
    level: r.priority ?? severity[r.severity], time: r.fired_at || r.opened_at,
    name: r.alertname || r.short_description, cluster: r.cluster_id, status: r.status || r.state,
    id: recordId(r), owner: r.assignment_group || 'Unassigned', namespace: r.namespace,
  })[sort]
  selected.sort((a, b) => {
    const delta = String(value(a)).localeCompare(String(value(b)), 'en', { numeric: true })
    return (desc ? -delta : delta) || (a.opened_at || '').localeCompare(b.opened_at || '') ||
      recordId(a).localeCompare(recordId(b))
  })
  const pages = Math.max(1, Math.ceil(selected.length / size))
  const page = Math.min(pages, filters.page)
  const start = (page - 1) * size
  return { visible: selected.slice(start, start + size), total: selected.length, page, pages, start }
}
