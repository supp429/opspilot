import { useEffect, useId, useRef, useState } from 'react'
import { History, X } from 'lucide-react'
import { api } from '../services/api.js'
import { engineLabel } from './format.js'
import { HistoryThread, changeEvents, supervisorEvents } from './HistoryThread.jsx'
import { PublicId } from './PublicId.jsx'
import { triggers } from '../features/triage/cases.js'
import { day, runHeading, runSummary } from '../features/triage/timeline.js'

function recordEvents(result, open) {
  const versions = result.versions.map(({ version, recorded_at, snapshot: r }) => ({
    key: 'version-' + version, at: recorded_at, kind: 'detected',
    title: !r.present ? (result.live ? 'Evidence unavailable' : 'Record removed') : version === 1 ? 'Record opened' : 'Record updated',
    actor: r.source === 'kubernetes' ? 'Kubernetes' : 'Sample import',
    tag: 'v' + version, summary: [r.title, r.status].filter(Boolean).join(' · '),
    body: <>
      <p>{r.source_id} · {r.cluster_id} · {r.severity || r.record_type}</p>
      {r.attributes.summary && <p>{r.attributes.summary}</p>}
      {r.attributes.potential_impact && <p>{r.attributes.potential_impact}</p>}
    </>,
  }))
  const prior = new Map()
  const runs = [...result.runs].reverse().map(run => {
    const f = run.finding
    const version = { ...f, assessment: f.likely_cause }
    const previous = prior.get(run.investigation_uid)
    prior.set(run.investigation_uid, version)
    return { key: run.run_uid, kind: 'triage', at: run.recorded_at, actor: f.agent || 'k8s-triage-agent',
      title: run.role === 'context' ? 'Referenced as supporting evidence' :
        runHeading(version, previous),
      tag: triggers[run.triggered_by], summary: runSummary(version, previous),
      body: <>
        <PublicId uid={run.investigation_uid} name="investigation" prefix={result.live ? 'LAB' : 'SMP'}/>
        <p className="cell-sub">{engineLabel(run.engine, run.model)} · {run.role} · v{run.version}</p>
        <p><strong>{f.title}</strong></p><p>{f.likely_cause}</p><p>{f.impact}</p>
        <ol>{f.steps.map((step, i) => <li key={i}>{step}</li>)}</ol>
        <p className="cell-sub">Evidence · {run.evidence.map(row => row.source_id + ' v' + row.version).join(', ')}</p>
        {f.knowledge?.map(p => <p className="cell-sub" key={p.chunk_id}>{p.document} · {p.section}</p>)}
        {open && <button className="text-action" onClick={() => open({ ...f, run_id: run.run_id, run_uid: run.run_uid })}>
          Open investigation</button>}
      </> }
  })
  const reviews = result.runs.flatMap(run => supervisorEvents(run, run.finding.supervision))
  return versions.concat(runs, reviews, changeEvents(result.changes))
}

function HistoryDialog({ record, label, onClose, onFinding, onAsk }) {
  const dialog = useRef(null)
  const heading = useId()
  const [result, setResult] = useState(null)
  const [error, setError] = useState('')
  useEffect(() => {
    const controller = new AbortController()
    const element = dialog.current
    element.showModal()
    api.recordHistory(record.record_uid || record.record_id, record.environment, controller.signal, record.cluster_id)
      .then((value) => { if (!controller.signal.aborted) setResult(value) })
      .catch((e) => { if (!controller.signal.aborted) setError(e.message) })
    return () => controller.abort()
  }, [record.record_uid, record.record_id, record.environment, record.cluster_id])
  const current = result?.versions[0].snapshot
  const events = result && recordEvents(result, onFinding && (finding => {
    dialog.current.close()
    onFinding(finding)
  }))
  const dates = events && [...new Set(events.map(e => day(e.at)))]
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
        <div className="case-pair">
          <PublicId uid={result.record_uid} prefix="REC" name="record"/>
          <small>{current.record_type.replaceAll('_',' ')} · {current.source} · {current.status}</small>
        </div>
        <h3>Record activity · {dates.length === 1 && dates[0] + ' '}UTC</h3>
        <HistoryThread events={events}/>
        {!result.runs.length && <p>No investigations have referenced this record yet.</p>}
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
