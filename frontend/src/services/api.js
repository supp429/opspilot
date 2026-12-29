const j = async (url, opts) => {
  const r = await fetch(url, opts)
  if (!r.ok) {
    const body = await r.json().catch(() => null)
    throw new Error(typeof body?.detail === 'string' ? body.detail : `${r.status} ${url}`)
  }
  return r.json()
}
export const api = {
  activity: signal => j('/api/activity', { signal }),
  alertHistory: signal => j('/api/records?kind=alert&env=all', { signal }),
  knowledge: signal => j('/api/knowledge', { signal }),
  investigation: (id, env, signal) => j(`/api/investigations/${id}?env=${env}`, { signal }),
  investigate: (id, env, signal) => j(`/api/records/${id}/triage?env=${env}`, { method: 'POST', signal }),
  recordHistory: (id, env, signal) => j(`/api/records/${id}/history?env=${env}`, { signal }),
  askAssistant: (payload, signal) => j('/api/assistant', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(payload), signal }),
  overview: (env, signal) => j(`/api/overview?env=${env}`, { signal }),
  alerts: (env, signal) => j(`/api/alerts?env=${env}`, { signal }),
  incidents: (env, signal) => j(`/api/incidents?env=${env}`, { signal }),
  changes: (env, signal) => j(`/api/changes?env=${env}`, { signal }),
  triage: (env, signal) => j(`/api/triage?env=${env}`, { signal }),
  runTriage: (env, signal) => j(`/api/triage/run?env=${env}`, { method: 'POST', signal }),
}
