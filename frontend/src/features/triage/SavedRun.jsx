import { useCallback } from 'react'
import { Badge } from '../../components/Badge.jsx'
import { Card } from '../../components/Card.jsx'
import { api } from '../../services/api.js'
import { useResource } from '../../services/useResource.js'
import { localTime, triggerLabel } from '../activity/Activity.jsx'
import { Finding } from './Triage.jsx'

function capturedRecord({ snapshot: s, version }) {
  const names = { alert: 'alert_id', incident: 'incident_number', change: 'change_id' }
  return { ...s.attributes, snapshotVersion: version, record_id: s.record_id, [names[s.record_type]]: s.source_id,
    cluster_id: s.cluster_id, environment: s.environment, severity: s.severity,
    ...(s.record_type === 'alert' ? { alertname: s.title, status: s.status } : { short_description: s.title, state: s.status }) }
}

export function SavedRun({ runId, env, onVersion, onRecord, chats, onResume, ...actions }) {
  const load = useCallback(signal => api.investigation(runId, env, signal), [runId, env])
  const { data: run, error, retry } = useResource(load)
  if (error) return <p role="alert" className="error-note col-12">{error} <button onClick={retry}>Retry</button></p>
  if (!run) return <p className="empty-note col-12" role="status">Loading saved investigation…</p>
  const finding = { ...run.finding, run_id: run.run_id, investigation_id: run.investigation_id }
  const related = chats.filter(chat => chat.context?.cluster === finding.cluster_id &&
    (chat.context.runId ? run.versions.some(v => v.run_id === chat.context.runId)
      : finding.alert_ids.includes(chat.context.id)))
  return <Card title={'Investigation #' + run.investigation_id} caption={triggerLabel[run.triggered_by] + ' · ' + localTime(run.recorded_at)}
    action={<select className="run-select" value={runId} aria-label="Investigation run" onChange={e => onVersion(Number(e.target.value))}>
      {run.versions.map(v => <option key={v.run_id} value={v.run_id}>Run #{v.run_id} · {localTime(v.recorded_at)}</option>)}
    </select>}>
    <div className="run-status">
      <Badge kind={run.status === 'Review required' ? 'warning' : 'primary'}>{run.status}</Badge>
      <span>Evidence as of {run.as_of.replace('T',' ')}</span>
      {run.status === 'Review required' && <span>Evidence changed since this run. Check the latest records.</span>}
      {run.status === 'Verified' && <span>All subject alerts explicitly resolved as of {run.checked_as_of.replace('T',' ')}. Service recovery still needs confirmation.</span>}
    </div>
    {related.length > 0 && <details className="related-chats">
      <summary>Investigation chats ({related.length})</summary>
      {related.map(chat => <button key={chat.id} onClick={() => onResume(chat)}>
        {chat.title}<small>{localTime(chat.updated)}</small>
      </button>)}
    </details>}
    <Finding f={finding} asOf={run.as_of} {...actions} onReference={id => {
      const match = run.evidence.find(e => e.snapshot.source_id === id)
      if (match) onRecord(capturedRecord(match))
    }} />
  </Card>
}
