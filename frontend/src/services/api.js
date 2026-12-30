import { livePrefix } from './fleet.js'

const j = async (url, opts) => {
  const r = await fetch(url, opts)
  if (!r.ok) {
    const body = await r.json().catch(() => null)
    throw new Error(typeof body?.detail === 'string' ? body.detail : `${r.status} ${url}`)
  }
  return r.json()
}
export const api = {
  liveFleet: (signal, force = false) => j('/live/api/fleet' + (force ? '/triage' : ''),
    { method: force ? 'POST' : 'GET', signal }),
  exercise: (action, id) => j('/live/api/exercise', {
    method: 'POST', headers: { 'Content-Type': 'application/json', 'X-OpsPilot-Review': 'local' },
    body: JSON.stringify({ action, exercise_id: id }),
  }),
  activity: signal => j('/api/activity', { signal }),
  operations: (signal, live = false) => j((live ? '/live' : '') + '/api/operations', { signal }),
  alertHistory: signal => j('/api/records?kind=alert&env=all', { signal }),
  knowledge: signal => j('/api/knowledge', { signal }),
  investigation: (id, env, signal, cluster) => j(livePrefix(cluster) + `/api/investigations/${id}?env=${env}`, { signal }),
  review: (id, decision, cluster) => j(livePrefix(cluster) + `/api/investigations/${id}/review`, {
    method: 'POST', headers: { 'Content-Type': 'application/json', 'X-OpsPilot-Review': 'local' },
    body: JSON.stringify(decision),
  }),
  change: (id, action, changeId, cluster) => j(livePrefix(cluster) + `/api/investigations/${id}/change`, {
    method: 'POST', headers: { 'Content-Type': 'application/json', 'X-OpsPilot-Review': 'local' },
    body: JSON.stringify({ action, change_id: changeId }),
  }),
  investigate: (id, env, signal, cluster) => j(livePrefix(cluster) + `/api/records/${id}/triage?env=${env}`, { method: 'POST', signal }),
  recordHistory: (id, env, signal, cluster) => j(livePrefix(cluster) + `/api/records/${id}/history?env=${env}`, { signal }),
  askAssistant: (payload, signal) => j(livePrefix(payload.cluster_id) + '/api/assistant', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(payload), signal }),
  overview: (env, signal) => j(`/api/overview?env=${env}`, { signal }),
  alerts: (env, signal) => j(`/api/alerts?env=${env}`, { signal }),
  incidents: (env, signal) => j(`/api/incidents?env=${env}`, { signal }),
  changes: (env, signal) => j(`/api/changes?env=${env}`, { signal }),
  triage: (env, signal) => j(`/api/triage?env=${env}`, { signal }),
  runTriage: (env, signal) => j(`/api/triage/run?env=${env}`, { method: 'POST', signal }),
}
