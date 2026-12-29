import { useEffect, useId, useRef, useState } from 'react'
import { History, X } from 'lucide-react'
import { api } from '../services/api.js'
import { engineLabel } from './format.js'

const triggers = { dashboard: 'Dashboard', background: 'Background', on_demand: 'On demand', assistant: 'Assistant' }
const localTime = (value) => new Date(value).toLocaleString()

function HistoryDialog({ record, label, onClose, onFinding, onAsk }) {
  const dialog = useRef(null)
  const heading = useId()
  const [result, setResult] = useState(null)
  const [error, setError] = useState('')
  useEffect(() => {
    const controller = new AbortController()
    const element = dialog.current
    element.showModal()
    api.recordHistory(record.record_id, record.environment, controller.signal)
      .then((value) => { if (!controller.signal.aborted) setResult(value) })
      .catch((e) => { if (!controller.signal.aborted) setError(e.message) })
    return () => controller.abort()
  }, [record.record_id, record.environment])
  const current = result?.versions[0].snapshot
  return (
    <dialog className="record-history" ref={dialog} aria-labelledby={heading} onClose={onClose}>
      <header>
        <div><span className="eyebrow">Record history · {record.cluster_id}</span>
          <h2 id={heading}>{label}</h2></div>
        <button className="btn btn--ghost" aria-label="Close history" onClick={() => dialog.current.close()}><X size={18} /></button>
      </header>
      {error && <p role="alert">{error}</p>}
      {!result && !error && <p role="status">Loading history…</p>}
      {result && <>
        {current.record_type === 'cve_assessment' && <p>Simulated cluster match. Exposure remains unverified.</p>}
        <h3>Record versions</h3>
        {result.versions.map(({ version, recorded_at, snapshot: r }) => <details key={version}>
          <summary>v{version} · {r.present ? r.status || r.title : 'Removed from sample'} · {localTime(recorded_at)}</summary>
          <p>{r.title}{r.severity && ' · ' + r.severity}</p>
          {r.attributes.summary && <p>{r.attributes.summary}</p>}
          {r.attributes.potential_impact && <p>{r.attributes.potential_impact}</p>}
        </details>)}
        <h3>Triage history</h3>
        {!result.runs.length && <p>No investigations have referenced this record yet.</p>}
        {result.runs.map((run) => <details key={run.run_id}>
          <summary>Run {run.run_id} · {triggers[run.triggered_by] || run.triggered_by} · {localTime(run.recorded_at)}</summary>
          <p className="cell-sub">Investigation {run.investigation_id} · {engineLabel(run.engine, run.model)} · {run.role} · v{run.version}</p>
          <p><strong>{run.finding.title}</strong></p>
          <p>{run.finding.likely_cause}</p>
          <p>{run.finding.impact}</p>
          <ol>{run.finding.steps.map((step, i) => <li key={i}>{step}</li>)}</ol>
          <p className="cell-sub">Evidence · {run.evidence.map((row) => row.source_id + ' v' + row.version).join(', ')}</p>
          {run.finding.knowledge?.map((p) => <p className="cell-sub" key={p.chunk_id}>{p.document} · {p.section}</p>)}
          {onFinding && <button className="text-action" onClick={() => {
            dialog.current.close()
            onFinding({ ...run.finding, run_id: run.run_id })
          }}>Open saved run</button>}
        </details>)}
        {onAsk && current.present && ['firing', 'acknowledged'].includes(current.status) &&
          <button className="btn btn--primary" onClick={() => {
            dialog.current.close()
            onAsk(record, 'Run fresh triage for ' + current.source_id)
          }}>Run fresh triage in Assistant</button>}
      </>}
    </dialog>
  )
}

export function RecordHistory({ record, label, onFinding, onAsk }) {
  const [open, setOpen] = useState(false)
  if (!record.record_id) return null
  return <>
    <button className="text-action" aria-haspopup="dialog" aria-label={'History for ' + label + ' on ' + record.cluster_id}
      onClick={() => setOpen(true)}><History size={13} />History</button>
    {open && <HistoryDialog record={record} label={label} onFinding={onFinding} onAsk={onAsk} onClose={() => setOpen(false)} />}
  </>
}
