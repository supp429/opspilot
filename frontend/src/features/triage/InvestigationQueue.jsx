import { ArrowRight, Bell, ChevronDown, FileText, GitPullRequest, ScanSearch, Search, Server } from 'lucide-react'
import { Stage } from './Stage.jsx'
import { SEV, Sev } from '../../components/Status.jsx'
import { PublicId } from '../../components/PublicId.jsx'
import { clock, day, supervisorMode } from './timeline.js'
import { stages } from '../overview/operations.js'
import { useSavedRun } from './SavedRun.jsx'
import { caseId, caseTitle, capturedRecord, environments, extraStages, filterCases, tabs, triggers } from './cases.js'

function Group({ title, count, children, open = true }) {
  return <details className="case-group" open={open}>
    <summary>{title}<span>{count}</span><ChevronDown size={15}/></summary>{children}
  </details>
}

function guidance(item, run) {
  if (item.stage === 'dismissed') return ['False positive', 'The operator dismissed this assessment. Monitoring continues.']
  if (item.assignee) return ['Assigned to ' + item.assignee, 'Review the handoff in the investigation history.']
  if (item.stage === 'resolved') return ['Recovery verified', 'Rollout and HTTP probes passed. Review the evidence in the timeline.']
  if (item.stage === 'approval') return ['Decision needed', 'Review the exact target and image change before deciding.']
  if (item.missing_subjects) return ['Review needed', 'The monitor can no longer confirm the original pod failure. Check the workload before closing the investigation.']
  if (item.stage === 'review' && !run.finding.needs_review) return ['Review needed', 'Check the latest evidence and change history before acting on this finding.']
  if (['applying', 'verifying'].includes(item.stage)) return ['Change in progress', 'Follow the rollout and recovery checks in the investigation.']
  if (run.finding.supervision?.summary) return [item.stage === 'review' ? 'Review needed' : 'Supervisor assessment', run.finding.supervision.summary]
  return ['Suggested next check', run.finding.steps[0] || run.finding.likely_cause]
}

function Preview({ item, onNav, onRecord }) {
  const { data: run, error, retry } = useSavedRun(item.run_uid, item.cluster_id, item.environment)
  const open = id => onNav('triage', item.cluster_id, null, { runId: id, env: item.environment })
  const subjects = run?.evidence.filter(e => e.role === 'subject')
  const context = run?.evidence.filter(e => e.role === 'context')
  const [heading, text] = run ? guidance(item, run) : []
  return <section className="case-preview case-box" aria-label="Investigation preview">
    <div className="case-pair">
      <PublicId uid={item.investigation_uid} prefix={item.live ? 'LAB' : 'SMP'} name="investigation"/>
      <Stage stage={item.stage}/>
    </div>
    <h2>{caseTitle(item)}</h2>
    <div className="case-location"><Server size={15}/>{item.cluster_id} · {environments[item.environment]}</div>
    {item.owner && <div className="case-location" title={item.owner}>Investigation supervisor
      {run?.finding.supervision && ' · ' + supervisorMode(run.finding.supervision)}</div>}
    {error && <p role="alert">{error} <button className="text-action" onClick={retry}>Retry</button></p>}
    {!item.run_id ? <>
      <p className="empty-note">Triage is running. Findings will appear when the agent finishes.</p>
      <button className="text-action" onClick={() => onNav('alerts', item.cluster_id)}>View active alerts</button>
    </> : !run && !error && <p role="status" className="empty-note">Loading evidence…</p>}
    {run && <>
      <div className="case-guidance"><strong><ScanSearch size={16}/>{heading}</strong><p>{text}</p></div>
      <Group title="Alerts under investigation" count={subjects.length}>
        {subjects.map(e => <button key={e.record_uid} onClick={() => onRecord(capturedRecord(e))}>
          <Bell size={13}/>{e.snapshot.source_id}<span>{e.snapshot.attributes.namespace}</span>
        </button>)}
      </Group>
      {context.length > 0 && <Group title="Supporting records" count={context.length}>
        <div className="case-tags">{context.map(e => <button key={e.record_uid} title={e.snapshot.title}
          onClick={() => onRecord(capturedRecord(e))}>
          {e.snapshot.record_type === 'change' ? <GitPullRequest size={14}/> : <FileText size={14}/>}{e.snapshot.source_id}
        </button>)}</div>
      </Group>}
      <Group title="Triage history" count={run.versions.length} open={false}>
        {run.versions.map(v => <button key={v.run_uid} onClick={() => open(v.run_uid)}>
          {triggers[v.triggered_by]} triage <span>{shortTime(v.recorded_at)}</span>
        </button>)}
      </Group>
    </>}
    {item.run_id && <button className="btn btn--primary" onClick={() => open(item.run_uid)}>Open investigation <ArrowRight size={15}/></button>}
  </section>
}

function shortTime(value) {
  return day(value).slice(0, -5) + ' · ' + clock(value).slice(0, 5)
}

function Filter({ label, value, options, change }) {
  return <select aria-label={label} value={value || ''} onChange={e => change(e.target.value)}>
    {Object.entries(options).map(([key, name]) => <option value={key} key={key}>{name}</option>)}
  </select>
}

export function InvestigationQueue({ ops, route, onUpdate, onNav, onRecord }) {
  const { stage = 'active', level, env, store, sort, query, selected, cluster } = route
  const { rows, counts } = filterCases(ops, route)
  const choice = rows.find(c => c.investigation_uid === selected) || rows[0]
  const tabList = stage in tabs ? tabs : { ...tabs, [stage]: stages[stage]?.[0] || extraStages[stage] }
  const reset = () => onUpdate({ level: '', env: 'all', store: '', query: '', stage: '', cluster: null })
  return <section className="case-queue col-12" aria-label="Investigation queue">
    <div className="case-tabs">
      {Object.entries(tabList).map(([key, label]) => <button key={key} aria-pressed={stage === key}
        onClick={() => onUpdate({ stage: key })}>{label}<span>{counts[key] ?? rows.length}</span></button>)}
    </div>
    <div className="case-filters">
      <label><Search size={16}/><input type="search" aria-label="Search investigations" value={query || ''}
        placeholder="Search investigation, cluster or record ID…" onChange={e => onUpdate({ query: e.target.value })}/></label>
      <Filter label="Environment" value={env || 'all'} options={{ all: 'All environments', ...environments }} change={env => onUpdate({ env })}/>
      <Filter label="Severity" value={level} options={{ '': 'All severities', critical: 'Critical', warning: 'Warning', info: 'Info' }} change={level => onUpdate({ level })}/>
      <Filter label="Source" value={store} options={{ '': 'Sample + lab', sample: 'Sample', lab: 'Lab' }} change={store => onUpdate({ store })}/>
      <Filter label="Sort investigations" value={sort} options={{ '': 'Highest severity', recent: 'Last activity', alerts: 'Most alerts', rank: 'Agent ranking' }} change={sort => onUpdate({ sort })}/>
    </div>
    {!rows.length ? <div className="case-box case-empty">No investigations match this view. <button className="text-action" onClick={reset}>Show all investigations</button></div> :
      <div className="case-split">
        <div className="case-box case-list">
          <div className="case-line case-head" aria-hidden="true"><span>Investigation</span><span>Severity</span><span>Status</span><span>Alerts</span><span>Last activity</span></div>
          {rows.map(item => <button className="case-line" key={item.investigation_uid} aria-pressed={choice === item}
            onClick={() => onUpdate({ selected: item.investigation_uid })}>
            <span className="case-name"><strong>{caseTitle(item)}</strong><small title={item.investigation_uid}>
              <span>{caseId(item)}</span> · {item.cluster_id} · {environments[item.environment]}</small></span>
            <Sev meta={SEV[item.severity] || SEV.info}/><Stage stage={item.stage}/>
            <span className="case-number"><Bell size={13}/>{item.alerts}<span className="sr-only"> alerts</span></span>
            <time dateTime={item.updated_at} title={day(item.updated_at) + ' ' + clock(item.updated_at) + ' UTC'}>{shortTime(item.updated_at)}</time>
          </button>)}
          <div className="case-total">{rows.length} {rows.length === 1 ? 'investigation' : 'investigations'} · {rows.filter(c => c.severity === 'critical').length} critical · Times in UTC</div>
        </div>
        <Preview key={choice.investigation_uid} item={choice} onNav={onNav} onRecord={onRecord}/>
      </div>}
    {cluster && <button className="text-action" onClick={reset}>Clear {cluster} filter</button>}
  </section>
}
