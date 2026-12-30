import { Stage } from '../triage/Stage.jsx'
import { PublicId } from '../../components/PublicId.jsx'
import { MessageSquare, ScanSearch } from 'lucide-react'
import { RecordHistory } from '../../components/RecordHistory.jsx'
import { matchesFinding, recordId } from './queue.js'

const fields = {
  cluster_id: 'Cluster', environment: 'Environment', severity: 'Severity', priority: 'Priority',
  status: 'Status', state: 'State', namespace: 'Namespace', component: 'Component',
  assignment_group: 'Assignment group', assigned_to: 'Assigned to', risk: 'Risk', type: 'Type',
  opened_at: 'Opened', fired_at: 'Fired', updated_at: 'Updated', planned_start: 'Planned start', planned_end: 'Planned end',
}

export function RecordDetails({ row, ops, findings, onAsk, onFinding, onRun, pending, error }) {
  const current = ops?.cases.find(c => c.cluster_id === row.cluster_id && c.alert_ids?.includes(row.alert_id))
  const linked = findings.filter(f => matchesFinding(row, f))
  return <section className="record-details">
    <span className="eyebrow">{recordId(row)}{row.snapshotVersion && ' · Evidence v' + row.snapshotVersion}</span>
    {row.record_uid && <div className="case-pair record-identity">
      <PublicId uid={row.record_uid} prefix="REC" name="record"/>
      {current && <Stage stage={current.stage}/>}
    </div>}
    <h3>{row.alertname || row.short_description}</h3>
    {row.summary && <p>{row.summary}</p>}
    {row.change_id && <p>A planned window alone does not establish the cause of a failure.</p>}
    <dl className="record-facts">{Object.keys(fields).filter(k => row[k] != null).map(k =>
      <div key={k}><dt>{fields[k]}</dt><dd>{k === 'priority' ? 'P' + row[k] :
        String(row[k] || 'Unassigned').replace(/(\d)T(\d)/,'$1 $2')}</dd></div>)}</dl>
    <div className="record-options">
      <button className="btn btn--primary" onClick={() => onAsk(row)}><MessageSquare/>Ask OpsPilot</button>
      {row.alert_id && row.record_id && !row.snapshotVersion &&
        <button className="btn btn--ghost" onClick={() => onRun(row)} disabled={!!pending}>
          <ScanSearch/>{pending === row.alert_id ? 'Investigating…' : 'Run investigation'}</button>}
      <RecordHistory record={row} label={recordId(row)} onFinding={onFinding} onAsk={onAsk}/>
    </div>
    {error && <p className="error-note" role="alert">{error}</p>}
    <h3>Related findings</h3>
    {linked.map(f => <button className="linked-finding" key={f.id} onClick={() => onFinding(f)}>
      <ScanSearch size={16}/>{f.title}
    </button>)}
    {!linked.length && <p className="cell-sub">No dashboard findings reference this record.</p>}
    {row.snapshotVersion && <p className="cell-sub">This version was used in a saved investigation. Assistant questions check current data.</p>}
  </section>
}
