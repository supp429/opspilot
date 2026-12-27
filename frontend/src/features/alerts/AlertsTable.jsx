import { Badge } from '../../components/Badge.jsx'
import { Card } from '../../components/Card.jsx'
import { timeAgo } from '../../components/format.js'
import { RecordHistory } from '../../components/RecordHistory.jsx'
import { Sev, SEV } from '../../components/Status.jsx'

export function AlertsTable({ rows, asOf, onAsk }) {
  const firing = rows.filter((a) => a.status === 'firing').length
  const acknowledged = rows.filter((a) => a.status === 'acknowledged').length
  return (
    <Card eyebrow="Monitoring" title="Active alerts" caption={`${rows.length} active · ${firing} firing · ${acknowledged} acknowledged · newest first`}>
      <div style={{ overflowX: 'auto' }}>
        <table className="table">
          <thead><tr><th scope="col">Severity</th><th scope="col">Status</th><th scope="col">Alert</th><th scope="col">Cluster</th><th scope="col">Namespace</th><th scope="col" style={{ textAlign: 'end' }}>Fired</th></tr></thead>
          <tbody>{rows.map((a) => (
            <tr key={a.alert_id}>
              <td><Sev meta={SEV[a.severity]} /></td>
              <td><Badge kind={a.status === 'firing' ? 'warning' : 'info'}>{a.status === 'firing' ? 'Firing' : 'Acknowledged'}</Badge></td>
              <td className="cell-name">{a.alertname}<div className="cell-sub">{a.summary}</div><div className="alert-actions">
                {onAsk && a.alertname === 'ImagePullBackOff' && <button className="text-action" onClick={() => onAsk(`Why is ImagePullBackOff happening for ${a.alert_id} on ${a.cluster_id}?`, a.cluster_id)}>Ask OpsPilot</button>}
                <RecordHistory record={a} label={a.alert_id} onAsk={onAsk} />
              </div></td>
              <td className="cell-mono" style={{ whiteSpace: 'nowrap' }}>{a.cluster_id}</td>
              <td className="cell-mono">{a.namespace}</td>
              <td className="cell-date" style={{ textAlign: 'end', whiteSpace: 'nowrap' }}>{timeAgo(a.fired_at, asOf)}</td>
            </tr>))}
          </tbody>
        </table>
        {!rows.length && <p className="empty-note">No alerts match.</p>}
      </div>
    </Card>
  )
}
