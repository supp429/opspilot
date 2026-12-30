export const stages = {
  investigating: ['In progress', 'primary'],
  triaged: ['Triaged', 'info'],
  review: ['Needs review', 'danger'],
  dismissed: ['False positive', 'secondary'],
  resolved: ['Resolved', 'success'],
  approval: ['Awaiting approval', 'warning'],
  applying: ['Applying', 'purple'],
  verifying: ['Verifying', 'primary'],
}

export function operations(snapshots) {
  const live = snapshots.find(s => s.live)
  const cases = snapshots.flatMap(s => s.cases.map(c => ({ ...c, live: s.live })))
  const counts = Object.fromEntries(Object.keys(stages).map(key => [key, 0]))
  for (const c of cases) counts[c.stage]++
  return { cases, counts, changes: live?.changes ?? [], monitor: (live ?? snapshots[0])?.monitor,
    live: Boolean(live), observed: (live ?? snapshots[0])?.observed_at }
}

// Keep time-based measurements on one clock. A fixed sample snapshot cannot
// establish how long a live workload was unavailable.
export function outcomes(ops) {
  const rows = ops.cases.filter(c => c.live === ops.live)
  const triaged = rows.filter(c => c.recent)
  const recovered = rows.filter(c => c.recent_recovery)
  function mean(cases, key) {
    const values = cases.map(c => Date.parse(c[key]) - Date.parse(c.detected_at)).filter(n => n >= 0)
    if (!ops.live || !values.length) return null
    return values.reduce((a, b) => a + b, 0) / values.length
  }
  return { triaged: triaged.length, recovered: recovered.length,
    triageTime: mean(triaged, 'first_run_at'), recoveryTime: mean(recovered, 'verified_at') }
}

export function duration(ms) {
  if (ms == null) return '—'
  if (ms < 1000) return '<1s'
  if (ms < 60000) return Math.floor(ms / 1000) + 's'
  if (ms < 3600000) return Math.floor(ms / 60000) + 'm ' + Math.floor(ms / 1000 % 60) + 's'
  return Math.floor(ms / 3600000) + 'h ' + Math.floor(ms / 60000 % 60) + 'm'
}

export function advisoryCount(rows) {
  return new Set(rows.map(r => r.advisory_id)).size
}

export function selectCases(ops, stage, env) {
  return ops.cases.filter(c => {
    if (env && env !== 'all' && c.environment !== env) return false
    if (stage === 'recent') return c.live === ops.live && c.recent
    if (stage === 'recovered') return c.live === ops.live && c.recent_recovery
    if (stage === 'live') return c.live && c.stage === 'triaged'
    return !stage || c.stage === stage
  })
}
