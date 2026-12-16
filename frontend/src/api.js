const j = async (url, opts) => {
  const r = await fetch(url, opts)
  if (!r.ok) throw new Error(`${r.status} ${url}`)
  return r.json()
}
export const api = {
  overview: (env) => j(`/api/overview?env=${env}`),
  alerts: (env) => j(`/api/alerts?env=${env}`),
  incidents: (env) => j(`/api/incidents?env=${env}`),
  changes: (env) => j(`/api/changes?env=${env}`),
  triage: (env) => j(`/api/triage?env=${env}`),
  runTriage: (env) => j(`/api/triage/run?env=${env}`, { method: 'POST' }),
}
