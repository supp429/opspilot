import { Activity as Pulse, ArrowRight, Clock3, ScanSearch } from 'lucide-react'
import { Badge } from '../../components/Badge.jsx'
import { Card } from '../../components/Card.jsx'
import { liveCluster } from '../../services/fleet.js'
import { monitorIssue } from './monitor.js'
import { api } from '../../services/api.js'
import { useResource } from '../../services/useResource.js'

export const triggerLabel = { dashboard: 'Dashboard', background: 'Monitor', on_demand: 'On demand', assistant: 'Assistant' }
export const localTime = iso => iso ? new Date(iso).toLocaleString() : 'No scan reported'

function UtcTime({ value }) {
  if (value == null) return 'No scan reported'
  // The lab snapshot is UTC without an offset. Worker timestamps include their offset.
  const date = new Date(typeof value === 'string' && /^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d$/.test(value) ? value + 'Z' : value)
  if (Number.isNaN(date.getTime())) return 'Unavailable'
  const timestamp = date.toISOString()
  return <time dateTime={timestamp}>{timestamp.slice(0, 19).replace('T', ' ')} UTC</time>
}

function Monitor({ monitor, lab, name }) {
  if (!monitor) return <p role="status">Checking monitor…</p>
  const issue = monitorIssue(monitor, lab)
  const kind = issue === 'Scan failed' ? 'danger' : issue ? 'warning' :
    monitor.status === 'Scan complete' ? 'success' : 'primary'
  return <section className="monitor-summary">
    <div><strong>{name}</strong><Badge kind={kind}>{issue || monitor.status}</Badge></div>
    {monitor.started_at && <dl className="record-facts">
      <dt>Last attempt</dt><dd><UtcTime value={monitor.started_at}/></dd>
      <dt>Last successful scan</dt><dd><UtcTime value={monitor.last_success_at}/></dd>
      {monitor.last_success_at && <><dt>Last result</dt><dd>{monitor.alerts_checked} active alerts · {monitor.findings_saved} new findings</dd></>}
    </dl>}
  </section>
}

export function Activity({ triage, onRun, onOutside, refreshed, overview, live, onRefreshLive }) {
  const lab = overview.lab ?? live?.overview?.lab
  const liveSnapshot = overview.lab ? overview.as_of : live?.overview?.as_of
  const { data, error, retry } = useResource(api.activity, 15000)
  const grouped = new Set(triage.findings.flatMap(f => f.firing_alert_ids ?? f.alert_ids)).size
  const outside = triage.alerts_considered - grouped
  const monitor = data?.monitor
  const runs = [...(live?.activity?.runs || []), ...(data?.runs || [])]
    .sort((a, b) => Date.parse(b.recorded_at) - Date.parse(a.recorded_at))
  return <>
    <Card className="activity-card col-6" title={<><Pulse/>Background monitor</>}>
      {live?.activity && <Monitor monitor={live.activity.monitor} lab={lab} name={liveCluster}/>}
      {live?.error && <p role="alert">{liveCluster} monitoring unavailable. {live.error}</p>}
      {error ? <p role="alert">{error} <button onClick={retry}>Retry</button></p> :
        <Monitor monitor={monitor} lab={overview.lab} name={overview.lab ? liveCluster : 'Sample fleet'}/>}
      <p className="cell-sub">{lab && 'k8s-monitoring-agent collects pod status and events. '}
        The investigation supervisor assigns new and changed evidence to k8s-triage-agent. {lab?.admin && 'k8s-admin-agent applies individually approved image changes.'}</p>
    </Card>
    <Card className="activity-card col-6" title={<><ScanSearch/>Dashboard coverage</>}>
      <div className="coverage-totals">
        {[[triage.alerts_considered, 'Firing'],[grouped,'Grouped'],[triage.findings.length,'Findings']].map(([n,title]) =>
          <div key={title}><strong>{n}</strong>{title}</div>)}
      </div>
      <button className="card-action" onClick={onOutside}>{outside} firing {outside === 1 ? 'alert' : 'alerts'} outside findings <ArrowRight/></button>
      <dl className="record-facts coverage-times">
        {liveSnapshot && <><dt>{liveCluster} snapshot</dt><dd><UtcTime value={liveSnapshot}/></dd></>}
        {!overview.lab && <><dt>Sample snapshot</dt><dd><time dateTime={overview.as_of}>{overview.as_of.replace('T', ' ')}</time></dd></>}
        <dt>Dashboard refreshed</dt><dd><UtcTime value={refreshed}/></dd>
      </dl>
    </Card>
    <Card className="activity-card col-12" title={<><Clock3/>Recent investigations</>} action={<button className="card-action" onClick={() => { retry(); onRefreshLive?.() }}>Check now</button>}>
      {runs.map(r => <button className="run-entry" key={r.cluster_id + ':' + r.run_id} onClick={() => onRun(r)}>
        <span>{triggerLabel[r.triggered_by]}</span>
        <span>{r.title}<small>{r.cluster_id} · {r.environment.toUpperCase()} · {r.alerts} {r.alerts === 1 ? 'alert' : 'alerts'}</small></span>
        <time dateTime={r.recorded_at}>{localTime(r.recorded_at)}</time><ArrowRight size={15}/>
      </button>)}
      {data && !runs.length && <p className="empty-note">No saved investigation runs available.</p>}
    </Card>
  </>
}
