import { BookOpen, Clock3, FileText, ListChecks, TriangleAlert, X } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'

const environments = { dev: 'Development', test: 'Test', prod: 'Production' }

export function Evidence({ source }) {
  const { incident, change, finding } = source
  if (source.kind === 'knowledge') return <>
    <small>{source.document} · {source.section}</small>
    {source.type === 'case' && <p>Applicable scope · {source.platform.toUpperCase()} · {environments[source.environment] || 'All environments'}. Cluster unspecified.</p>}
    <p>{source.excerpt}</p>
  </>
  if (incident) return <>
    <p>P{incident.priority} · {incident.state} · {incident.short_description}</p>
    <p>Opened {incident.opened_at.replace('T', ' ')}</p>
  </>
  if (change) return <>
    <p>{change.short_description}{change.state && ` · ${change.state}`}</p>
    <p>Planned start {change.planned_start.replace('T', ' ')}
      {change.planned_end && <><br />Planned end {change.planned_end.replace('T', ' ')}</>}</p>
  </>
  if (finding) return <>
    <p>{source.triggered_now ? 'Fresh triage' : 'Triage finding'} · {source.confidence} confidence</p>
    <p><strong>Likely cause</strong> · {finding.likely_cause}</p>
    {source.supervisor_summary && <p><strong>Investigation supervisor</strong> · {source.supervisor_summary}</p>}
    <p><strong>Impact</strong> · {finding.impact}</p>
    <ol>{finding.steps.map((step, index) => <li key={index}>{step}</li>)}</ol>
  </>
  return source.records?.map(row => <p key={row.alert_id}>
    <strong>{row.alert_id}</strong> · {row.namespace} · {row.status} · {row.fired_at.replace('T', ' ')}<br />{row.summary}
  </p>)
}

function SourcePreview({ source, number, close, onSource }) {
  const dialog = useRef(null)
  useEffect(() => {
    dialog.current.showModal()
  }, [])
  return <dialog ref={dialog} className="record-history report-source" onClose={close} aria-label={source.label}>
    <header>
      <h2>[{number}] {source.label}</h2>
      <button className="icon-btn" onClick={() => dialog.current.close()} aria-label="Close source"><X size={17} /></button>
    </header>
    {source.cluster_id && source.kind !== 'knowledge' && <small>{source.cluster_id}</small>}
    <Evidence source={source} />
    {onSource && source.kind === 'knowledge' && <button className="text-action" onClick={() => onSource(source)}>Open in Library</button>}
    {onSource && source.run_id && <button className="text-action" onClick={() => onSource(source)}>Open saved run</button>}
  </dialog>
}

function Workloads({ alerts, citation }) {
  return <section>
    <h3>Affected workloads {citation}</h3>
    <div className="table-scroll">
      <table className="report-alerts" aria-label="Affected workloads">
        <thead><tr><th>Namespace</th><th>Alert</th><th>Status</th></tr></thead>
        <tbody>{alerts.map(a => <tr key={a.alert_id}>
          <th scope="row">{a.namespace}</th><td>{a.alert_id}</td>
          <td><span className={`pull-status ${a.status}`}>{a.status}</span></td>
        </tr>)}</tbody>
      </table>
    </div>
  </section>
}

function Timeline({ events, cite }) {
  const day = events[0].at.slice(0, 10)
  const sameDay = events.every(e => e.at.startsWith(day))
  return <section>
    <h3><Clock3 size={14} aria-hidden />Timeline {sameDay && <small>{day}</small>}</h3>
    <ol className="report-timeline">
      {events.map((event, i) => <li key={i}>
        <time dateTime={event.at}>{sameDay ? event.at.slice(11, 16) : event.at.replace('T', ' ').slice(0, 16)}</time>
        <span>{event.text} {cite(event.source)}</span>
      </li>)}
    </ol>
  </section>
}

export function Investigation({ message, onSource }) {
  const [selected, setSelected] = useState(null)
  const { report, sources, cluster_id: cluster } = message
  const source = n => sources[n - 1]
  const alerts = source(report.alerts)?.records
  const triage = source(report.triage)
  const docs = sources.flatMap((s, i) => s.kind === 'knowledge' ? [i + 1] : [])
  const cite = n => <button key={n} className="report-citation" aria-haspopup="dialog"
    aria-label={`Source ${n} · ${source(n).label}`} title={source(n).section || source(n).label}
    onClick={() => setSelected(n)}>[{n}]</button>
  const claim = item => <>{item.text} {item.sources.map(cite)}</>
  const diagnosis = report.kind === 'investigation'
  const past = report.kind === 'comparison'

  return <div className="investigation">
    <div className="report-header">
      {diagnosis && <TriangleAlert size={19} aria-hidden />}
      <h2>{report.title}</h2>
      {triage && <button aria-haspopup="dialog" onClick={() => setSelected(report.triage)}>
        {triage.triggered_now ? 'Saved fresh triage' : 'View triage assessment'} [{report.triage}]
      </button>}
    </div>
    <div className="report-scope">
      {[alerts && source(report.alerts).label, cluster, environments[report.environment], alerts && `${alerts.length} active alert${alerts.length === 1 ? '' : 's'}`]
        .filter(Boolean).join(' · ')}
    </div>
    {report.notice && <p className="report-notice">{report.notice}</p>}
    {past && docs.length > 0 && <p className="report-notice">Historical case · {source(docs[0]).label} · Cluster unspecified</p>}
    {report.summary && <p>{claim(report.summary)}</p>}
    {report.assessment && <section className="report-assessment">
      <h3>{past ? 'Comparison with current evidence' : 'Likely cause'}</h3>
      <p>{claim(report.assessment)}</p>
    </section>}
    {diagnosis && alerts && <div className="report-facts">
      <Workloads alerts={alerts} citation={cite(report.alerts)} />
      {report.timeline.length > 0 && <Timeline events={report.timeline} cite={cite} />}
    </div>}
    {report.steps.length > 0 && <section className="report-steps">
      <h3><ListChecks size={17} aria-hidden />{report.kind === 'recovery' ? 'Recovery and verification' : 'Recommended next steps'}</h3>
      <ol>{report.steps.map((step, i) => <li key={i}>{claim(step)}</li>)}</ol>
    </section>}
    {report.example && <section className="report-example">
      <h3>Read-only example <small>Not executed</small></h3>
      <pre><code>{report.example}</code></pre>
    </section>}
    {docs.length > 0 && <section className="report-knowledge">
      <h3>Related knowledge</h3>
      {docs.map(n => {
        const doc = source(n)
        const Icon = doc.type === 'case' ? FileText : BookOpen
        return <button key={n} onClick={() => setSelected(n)} aria-haspopup="dialog">
          <Icon size={14} aria-hidden />[{n}] {doc.type === 'case' ? doc.label : doc.section}
        </button>
      })}
    </section>}
    {selected && <SourcePreview source={source(selected)} number={selected} close={() => setSelected(null)} onSource={onSource} />}
  </div>
}
