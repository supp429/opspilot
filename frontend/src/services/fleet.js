// Keep IDs scoped to the originating database, even when a run number exists in both.
export const liveCluster = 'kind-dev01'
export const livePrefix = cluster =>
  cluster === liveCluster && globalThis.location?.port !== '8001' ? '/live' : ''

export function combineFleet(sample, live) {
  if (!live?.overview) return { ...sample, live }
  const { overview, triage } = sample
  const seen = live.overview.as_of
  const stamp = row => ({ ...row, live_as_of: seen })
  const clusters = live.overview.clusters.map(row => ({
    ...stamp(row), status: live.overview.lab.stale ? 'unknown' : row.status,
  }))
  const kpis = { ...overview.kpis }
  for (const row of clusters) {
    kpis.clusters++
    kpis[row.status] = (kpis[row.status] || 0) + 1
    kpis.firing_alerts += row.firing_alerts
    kpis.critical_alerts += row.critical_alerts
  }
  const findings = [...triage.findings, ...live.triage.findings.map(stamp)].sort((a, b) => b.score - a.score)
  return { ...sample, live,
    overview: { ...overview, kpis, clusters: [...overview.clusters, ...clusters] },
    alerts: [...live.alerts.map(stamp), ...sample.alerts],
    triage: { ...triage, findings, alerts_considered: triage.alerts_considered + live.triage.alerts_considered },
  }
}
