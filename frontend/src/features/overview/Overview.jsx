import { ArrowUpRight, Bell, Bot, ChartNoAxesCombined, CheckCircle2, ClipboardCheck,
  Layers, ListChecks, MessageSquare, Radio, ScanSearch, ShieldAlert, ShieldCheck, Ticket, UserRoundSearch } from 'lucide-react'
import { Card, CardAction } from '../../components/Card.jsx'
import { AssistantLauncher } from '../assistant/AssistantLauncher.jsx'
import { monitorIssue } from '../activity/monitor.js'
import { KnowledgeSummary } from '../knowledge/KnowledgeDashboard.jsx'
import { Attention } from './Attention.jsx'
import { ClusterHealth, groupClusters } from './Clusters.jsx'
import { advisoryCount, duration, outcomes, stages } from './operations.js'

function Metrics({ k, incidents, advisories, onNav }) {
  const priority = p => incidents.filter(r => r.priority === p).length
  const critical = advisoryCount(advisories.filter(row => row.severity === 'critical'))
  const cards = [
    ['clusters', Layers, 'primary', 'Clusters', k.clusters, k.healthy + ' healthy'],
    ['alerts', Bell, 'warning', 'Firing alerts', k.firing_alerts, k.critical_alerts + ' critical', k.critical_alerts],
    ['incidents', Ticket, 'purple', 'Open incidents', incidents.length,
      <><span className={priority(1) ? 'critical-text' : ''}>{priority(1)} P1</span> · {priority(2)} P2 · {priority(3)} P3</>],
    ['vulnerabilities', ShieldAlert, 'danger', 'CVEs to review', advisoryCount(advisories), critical + ' critical', critical],
  ]
  return <div className="metric-strip">
    {cards.map(([view, Icon, color, label, count, note, danger]) => <button className="card metric-tile"
      key={view} onClick={() => onNav(view, null, null, view === 'alerts' ? { filters: { status: 'firing' } } : { filters: {} })}>
      <span className="metric-label"><Icon size={17} style={{ color: 'var(--' + color + ')' }}/>{label}<ArrowUpRight size={15}/></span>
      <span className="metric-line"><strong>{count ?? 0}</strong><span className={danger ? 'critical-text' : ''}>{note}</span></span>
    </button>)}
  </div>
}

const mainStages = [['investigating', ScanSearch], ['triaged', ListChecks], ['review', UserRoundSearch], ['resolved', CheckCircle2]]

function Lifecycle({ ops, onNav }) {
  const open = stage => onNav('triage', null, null, { queue: true, stage })
  const count = key => ops?.counts[key] ?? '—'
  return <Card className="overview-progress" title={<><ScanSearch/>Investigation lifecycle</>}
    action={<CardAction onClick={() => ops ? open('') : onNav('triage')}>View all</CardAction>}>
    <div className="stage-grid">
      {mainStages.map(([key, Icon]) => <button key={key} onClick={() => open(key)} disabled={!ops}
        style={{ '--tone': 'var(--' + stages[key][1] + ')' }}>
        <span><Icon size={17}/><strong>{count(key)}</strong></span>{stages[key][0]}
      </button>)}
    </div>
    <div className="stage-bar" aria-hidden="true">
      {ops && Object.entries(stages).map(([key, [, color]]) => ops.counts[key] > 0 &&
        <span key={key} style={{ background: 'var(--' + color + ')', flex: ops.counts[key] }}/>)}
    </div>
    <div className="stage-footer">
      {['approval', 'applying', 'verifying', ...(ops?.counts.dismissed ? ['dismissed'] : [])].map(key =>
        <button key={key} onClick={() => open(key)} disabled={!ops}>
          <span className="signal" style={{ '--tone': 'var(--' + stages[key][1] + ')' }}/>
          {stages[key][0]} <strong>{count(key)}</strong>
        </button>)}
    </div>
  </Card>
}

function Agents({ ops, admin, issue, chat, onNav }) {
  const m = ops?.monitor
  const monitor = issue ? [issue, 'warning'] : m?.status === 'Scan complete' ? ['Running', 'success']
    : m?.status === 'Investigating' ? ['Scanning', 'primary'] : ['No signal', 'muted']
  const counts = ops?.counts
  const executor = !admin ? ['Disabled', 'muted'] : counts?.applying ? ['Applying', 'purple']
    : counts?.verifying ? ['Verifying', 'primary'] : counts?.approval ? ['Awaiting approval', 'warning'] : ['Idle', 'muted']
  const rows = [
    [Radio, 'Monitoring', 'activity', monitor],
    [ScanSearch, 'Triage', 'triage', counts?.investigating ? ['Investigating', 'primary'] : ['Idle', 'muted']],
    [ShieldCheck, 'Remediation', 'approvals', executor],
    [MessageSquare, 'Assistant', 'assistant', chat?.loading ? ['Responding', 'primary'] : chat?.error ? ['Error', 'danger'] : ['On demand', 'muted']],
  ]
  return <Card className="overview-agents" title={<><Bot/>Agent activity</>}
    action={<CardAction onClick={() => onNav('activity')}>Details</CardAction>}>
    <div className="compact-list">
      {rows.map(([Icon, title, view, status]) => {
        const [label, color] = !ops && view !== 'assistant' && !(view === 'activity' && issue) ? ['Unknown', 'muted'] : status
        return <button key={title} onClick={() => onNav(view)}>
          <Icon size={15}/>{title}<span className={'agent-state ' + color}><span className="signal"/>{label}</span>
        </button>
      })}
    </div>
  </Card>
}

function Outcomes({ ops, onNav }) {
  const values = ops && outcomes(ops)
  const measurements = [
    ['Triaged', values?.triaged, 'recent', 'Distinct investigations with a saved finding in the last 24 hours'],
    ['Verified recoveries', ops?.live ? values.recovered : null, 'recovered', 'Verified rollout and application readiness'],
    ['Avg. to triage', duration(values?.triageTime), 'recent', 'Detection to first recorded finding'],
    ['Avg. recovery', duration(values?.recoveryTime), 'recovered', 'Detection to verified recovery, including approval time'],
  ]
  return <Card className="overview-outcomes" title={<><ChartNoAxesCombined/>Outcomes</>}
    action={<span className="outcomes-window">{ops?.live ? 'Live · ' : ''}Last 24h</span>}>
    <div className="outcome-grid">
      {measurements.map(([label, value, stage, title]) => <button key={label} title={title}
        onClick={() => onNav('triage', null, null, { queue: true, stage })} disabled={value == null || value === '—'}>
        <strong>{value ?? '—'}</strong>{label}
      </button>)}
    </div>
  </Card>
}

export function Overview({ overview, live, ops, incidents, triage, attention = 'all', onAttention, onNav, onAsk, chat, knowledge }) {
  const groups = groupClusters(overview.clusters)
  const k = { ...overview.kpis, unknown: overview.clusters.filter(c => c.status === 'unknown').length }
  const lab = overview.lab ?? live?.overview?.lab
  const issue = monitorIssue(ops?.monitor ?? live?.activity?.monitor, lab, live?.error)
  const advisories = overview.vulnerabilities ?? []
  const csv = overview.storage === 'csv'
  const summary = csv ? { cases: triage.findings.map(f => ({ ...f, stage: 'triaged' })),
    counts: { triaged: triage.findings.length }, changes: [] } : ops
  return <>
    <AssistantLauncher onAsk={onAsk} lab={overview.lab}/>
    <Metrics k={k} incidents={incidents} advisories={advisories} onNav={onNav}/>
    <ClusterHealth k={k} groups={groups} onNav={onNav}/>
    {csv ? <Card className="overview-progress" title={<><ClipboardCheck/>Ranked findings</>}
      action={<CardAction onClick={() => onNav('triage')}>Investigate</CardAction>}>
      <strong className="csv-count">{triage.findings.length}</strong>
      <p className="cell-sub">Investigation history requires PostgreSQL.</p>
    </Card> : <Lifecycle ops={ops} onNav={onNav}/>}
    <Attention ops={summary} env={attention} onSelect={onAttention} onNav={onNav} incidents={incidents} advisories={advisories}/>
    <Agents ops={ops} admin={lab?.admin} issue={issue} chat={chat} onNav={onNav}/>
    <Outcomes ops={ops} onNav={onNav}/>
    <KnowledgeSummary resource={knowledge} onNav={onNav}/>
  </>
}
