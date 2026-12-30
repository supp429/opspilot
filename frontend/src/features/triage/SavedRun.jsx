import { useCallback } from 'react'
import { Check, Clock3 } from 'lucide-react'
import { HistoryThread, changeEvents, supervisorEvents } from '../../components/HistoryThread.jsx'
import { PublicId } from '../../components/PublicId.jsx'
import { SEV } from '../../components/Status.jsx'
import { api } from '../../services/api.js'
import { useResource } from '../../services/useResource.js'
import { localTime } from '../activity/Activity.jsx'
import { duration } from '../overview/operations.js'
import { Finding } from './Triage.jsx'
import { HumanReview, reviewEvents } from './HumanReview.jsx'
import { Remediation } from './Remediation.jsx'
import { Stage } from './Stage.jsx'
import { capturedRecord, caseTitle, environments, triggers } from './cases.js'
import { clock, countLabel, day, milestones, runHeading, runStage, runSummary } from './timeline.js'

// The top bar and the investigation must use the same version of the finding.
export function useSavedRun(runId, cluster, env = 'all') {
  const load = useCallback(signal => runId ? api.investigation(runId, env, signal, cluster) : null, [runId, env, cluster])
  const resource = useResource(load)
  const run = resource.data
  return { ...resource, finding: run && { ...run.finding, run_id: run.run_id, investigation_id: run.investigation_id } }
}

function Timeline({ run }) {
  const points = milestones(run)
  const [last, end] = points.at(-1)
  const [first, start] = points[0]
  const elapsed = Date.parse(end) - Date.parse(start)
  const multipleDays = day(start) !== day(end)
  return <>
    <div className="case-pair"><h3>Timeline</h3>
      <small><Clock3 size={13}/>
        {first === 'Detected' && last === 'Verified' && elapsed >= 0 && duration(elapsed) + ' to recovery · '}
        {multipleDays ? day(start) + ' – ' : ''}{day(end)} UTC
      </small>
    </div>
    <ol className="case-milestones">{points.map(([label, at]) => <li key={label}>
      <span><Check size={15}/></span><strong>{label}</strong>
      <time dateTime={at}>{multipleDays && day(at).slice(0, -5) + ' · '}{clock(at)}</time>
    </li>)}</ol>
  </>
}

function Metadata({ run, subjects, workload }) {
  const f = run.finding
  const spaces = [...new Set(subjects.map(s => s.snapshot.attributes.namespace))]
  const statuses = [...new Set(subjects.map(s => s.present || s.current_status === 'resolved' ? s.current_status : 'Unavailable'))]
  const status = statuses.length === 1 ? statuses[0] : 'Mixed'
  const fields = [
    ['Source', run.live ? 'Kubernetes' : 'Sample'],
    ['Cluster', f.cluster_id],
    ['Namespace' + (spaces.length > 1 ? 's' : ''), spaces.length === 1 ? spaces[0] : spaces.length + ' affected', null, spaces.join(', ')],
    workload ? ['Workload', 'Deployment/' + workload] : ['Environment', environments[f.environment]],
    ['Severity', SEV[f.severity]?.label, SEV[f.severity]?.color],
    ['Alert status', status, status === 'resolved' ? 'var(--success)' : null],
  ]
  return <dl className="case-facts">{fields.map(([name, value, color, title]) =>
    <div key={name}><dt>{name}</dt><dd title={title} style={{ color }}>{value || 'Unknown'}</dd></div>)}</dl>
}

function EvidenceLinks({ run, onRecord }) {
  return <div className="case-tags">{run.evidence.map(e => <button key={e.record_uid}
    title={e.snapshot.title} onClick={() => onRecord(capturedRecord(e))}>
    {e.snapshot.source_id} · {e.role === 'context' ? 'Supporting' : e.snapshot.attributes.namespace} · v{e.version}
  </button>)}</div>
}

function investigationEvents(run, finding, { onVersion, onRecord, onKnowledge }) {
  const events = []
  const versions = [...run.versions].reverse()
  versions.forEach((v, index) => {
    const selected = v.run_id === run.run_id
    const additions = run.subjects.filter(s => s.run_id === v.run_id)
    if (additions.length) {
      const [first] = additions
      const single = additions.length === 1
      const detected = run.live && !index && first.detected_at
      const label = single ? first.title : countLabel(additions.length, 'alert')
      events.push({ key: 'joined-' + v.run_id, at: detected || v.recorded_at, kind: 'detected',
        actor: detected ? 'k8s-monitoring-agent' : v.supervision?.owner || 'k8s-triage-agent',
        title: (detected ? 'Detected ' : 'Linked ') + label,
        summary: single && first.pod ? 'Pod ' + first.pod + ' reported ' + first.title + '.'
          : additions.map(s => s.source_id).join(' · '),
        body: additions.map(s => {
          const match = run.evidence.find(e => e.record_uid === s.record_uid)
          return <div className="subject-link" key={s.record_uid}><PublicId uid={s.record_uid} name="record" prefix="REC"/>
            {match ? <button className="text-action" onClick={() => onRecord(capturedRecord(match))}>
              {s.source_id} · {s.namespace} · {s.title}</button> :
              <button className="text-action" onClick={() => onVersion(v.run_uid)}>View {s.source_id} when linked</button>}
          </div>
        }) })
    }
    events.push({ key: 'run-' + v.run_id, at: v.recorded_at, kind: 'triage',
      expanded: selected && run.run_id !== versions.at(-1).run_id,
      actor: v.agent || 'k8s-triage-agent', title: runHeading(v, versions[index - 1]),
      tag: triggers[v.triggered_by] + (selected && versions.length > 1 ? ' · Selected' : ''),
      summary: runSummary(v, versions[index - 1]),
      body: <>
        <div className="case-pair"><span>Evidence as of {v.as_of.replace('T', ' ')}</span>
          <PublicId uid={v.run_uid} name="triage" prefix="RUN"/></div>
        {selected ? <>
          <EvidenceLinks run={run} onRecord={onRecord}/>
          <Finding f={finding} asOf={run.as_of} onKnowledge={onKnowledge} onReference={id => {
            const match = run.evidence.find(e => e.snapshot.source_id === id)
            if (match) onRecord(capturedRecord(match))
          }}/>
        </> : <>
          <p>{v.assessment}</p>
          <p>{v.alert_ids.join(' · ')}</p>
          <button className="text-action" onClick={() => onVersion(v.run_uid)}>View this assessment and its evidence</button>
        </>}
      </> })
    events.push(...supervisorEvents(v, v.supervision))
  })
  if (run.versions[0].run_id === run.run_id && run.status !== 'Recovery verified') {
    for (const e of run.evidence.filter(row => row.current_version > row.version)) {
      const label = e.snapshot.source_id
      events.push({ key: 'update-' + e.record_uid, at: e.updated_at, kind: 'detected',
        actor: run.live ? 'k8s-monitoring-agent' : 'Sample import',
        title: e.present ? 'Updated ' + label : 'Lost visibility of ' + label,
        summary: e.present ? 'Source status · ' + e.current_status : 'The latest observation no longer confirms this condition. Recovery is unverified.',
        body: <button className="text-action" onClick={() => onRecord(capturedRecord(e))}>View evidence and record history</button> })
    }
  }
  return events.concat(reviewEvents(run), changeEvents(run.changes))
}

export function SavedRun({ resource, cluster, chats, onResume, onRecovered, controls, ...actions }) {
  const { data: run, finding, error, retry } = resource
  if (error) return <div className="case-pair col-12"><p role="alert" className="error-note">{error} <button onClick={retry}>Retry</button></p>{controls}</div>
  if (!run) return <p className="empty-note col-12" role="status">Loading saved investigation…</p>
  const related = chats.filter(chat => chat.context?.cluster === finding.cluster_id &&
    (chat.context.runId ? run.versions.some(v => v.run_id === chat.context.runId) : finding.alert_ids.includes(chat.context.id)))
  const subjects = run.evidence.filter(e => e.role === 'subject')
  const change = run.remediation?.change
  const workload = change?.target.name
  const denied = subjects.length > 0 && subjects.every(e => /unauthorized/i.test(e.snapshot.attributes.summary))
  const missing_subjects = subjects.every(e => !e.present)
  const stage = runStage(run)
  const latest = run.versions[0]
  const historical = run.run_id !== latest.run_id
  const proposals = new Set(run.changes.map(c => c.change_id)).size
  return <article className="case-detail col-12">
    <header className="case-pair case-title">
      <div>
        <div className="case-identity">
          {subjects.length === 1 && <button className="text-action" onClick={() => actions.onRecord(capturedRecord(subjects[0]))}>
            {subjects[0].snapshot.source_id}</button>}
          <span>{finding.alert_names.length === 1 ? finding.alert_names[0] : countLabel(subjects.length, 'alert')}</span>
          {run.owner && <span title={run.owner}>Owner · Investigation supervisor</span>}
          <PublicId uid={run.investigation_uid} prefix={run.live ? 'LAB' : 'SMP'} name="investigation"/>
        </div>
        <h1>{caseTitle({ ...finding, workload, denied, missing_subjects })}</h1>
      </div>
      <div className="case-controls"><Stage stage={stage} label={stage === 'resolved' ? 'Recovery verified' : null}/>{controls}</div>
    </header>
    {historical && <div className="case-pair case-notice">
      <span>Viewing the assessment from {day(run.recorded_at) + ' · ' + clock(run.recorded_at) + ' UTC'}. The timeline includes later activity.</span>
      <button className="text-action" onClick={() => actions.onVersion(latest.run_uid)}>Show latest assessment</button>
    </div>}
    <section className="case-box case-summary">
      <Metadata run={run} subjects={subjects} workload={workload}/>
      <Timeline run={run}/>
    </section>
    {stage === 'review' && run.status === 'Review required' && <p className="case-notice">{finding.needs_review
      ? finding.supervision?.summary || 'The agent requested human review.' : 'Evidence changed since this assessment. Check the latest records.'}</p>}
    {run.status === 'Verified' && <p className="case-notice">All subject alerts explicitly resolved as of {run.checked_as_of.replace('T',' ')}. Service recovery still needs confirmation.</p>}
    {!historical && <HumanReview key={run.run_uid + '-' + run.reviews?.at(-1)?.id}
      run={run} cluster={cluster} reload={retry} onVersion={actions.onVersion} onReviewed={actions.onReviewed}/>}
    {run.remediation && stage !== 'resolved' && <Remediation key={run.run_id} cluster={cluster} runId={run.run_id} review={run.remediation} reload={retry} onRecovered={onRecovered}/>}
    <section className="case-box case-history">
      <div className="case-pair"><h3>Investigation history</h3><small>
        {countLabel(run.subjects.length, 'alert')} · {countLabel(run.versions.length, 'assessment')}
        {proposals > 0 && ' · ' + countLabel(proposals, 'proposal')}
      </small></div>
      <HistoryThread key={run.run_uid} events={investigationEvents(run, finding, actions)}/>
    </section>
    {related.length > 0 && <details className="related-chats">
      <summary>Investigation chats ({related.length})</summary>
      {related.map(chat => <button key={chat.id} onClick={() => onResume(chat)}>
        {chat.title}<small>{localTime(chat.updated)}</small>
      </button>)}
    </details>}
  </article>
}
