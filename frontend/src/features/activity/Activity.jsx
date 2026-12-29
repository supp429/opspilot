import { Activity as Pulse, ArrowRight, Clock3, ScanSearch } from 'lucide-react'
import { Badge } from '../../components/Badge.jsx'
import { Card } from '../../components/Card.jsx'
import { api } from '../../services/api.js'
import { useResource } from '../../services/useResource.js'

export const triggerLabel = { dashboard: 'Dashboard', background: 'Monitor', on_demand: 'On demand', assistant: 'Assistant' }
export const localTime = iso => iso ? new Date(iso).toLocaleString() : 'No scan reported'

export function Activity({ triage, onRun, onOutside, refreshed }) {
  const { data, error, retry } = useResource(api.activity, 15000)
  const grouped = new Set(triage.findings.flatMap(f => f.alert_ids)).size
  const outside = triage.alerts_considered - grouped
  const monitor = data?.monitor
  return <>
    <Card className="activity-card col-6" title={<><Pulse/>Background monitor</>}>
      {error ? <p role="alert">{error} <button onClick={retry}>Retry</button></p> : !monitor ? <p role="status">Checking monitor…</p> : <>
        <div><Badge kind={monitor.failed ? 'danger' : monitor.status === 'Scan complete' ? 'success' : 'primary'}>{monitor.status}</Badge></div>
        <dl className="record-facts">
          <dt>Last attempt</dt><dd>{localTime(monitor.started_at)}</dd>
          <dt>Last successful scan</dt><dd>{localTime(monitor.last_success_at)}</dd>
          {monitor.last_success_at && <><dt>Last result</dt><dd>{monitor.alerts_checked} active alerts · {monitor.findings_saved} new findings</dd></>}
        </dl>
        <p className="cell-sub">The monitor checks firing and acknowledged alerts. Status refreshes every 15 seconds.</p>
      </>}
    </Card>
    <Card className="activity-card col-6" title={<><ScanSearch/>Dashboard coverage</>}>
      <div className="coverage-totals">
        {[[triage.alerts_considered, 'Firing'],[grouped,'Grouped'],[triage.findings.length,'Findings']].map(([n,title]) =>
          <div key={title}><strong>{n}</strong>{title}</div>)}
      </div>
      <button className="card-action" onClick={onOutside}>{outside} firing alerts outside findings <ArrowRight/></button>
      <p className="cell-sub">Dashboard refreshed {localTime(refreshed)}</p>
    </Card>
    <Card className="activity-card col-12" title={<><Clock3/>Recent investigations</>} action={<button className="card-action" onClick={retry}>Check now</button>}>
      {data?.runs.map(r => <button className="run-entry" key={r.run_id} onClick={() => onRun(r)}>
        <span>#{r.run_id}<small>{triggerLabel[r.triggered_by]}</small></span>
        <span>{r.title}<small>{r.cluster_id} · {r.environment.toUpperCase()} · {r.alerts} {r.alerts === 1 ? 'alert' : 'alerts'}</small></span>
        <time dateTime={r.recorded_at}>{localTime(r.recorded_at)}</time><ArrowRight size={15}/>
      </button>)}
      {data && !data.runs.length && <p className="empty-note">No saved investigation runs available.</p>}
    </Card>
  </>
}
