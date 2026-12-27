import { Badge } from '../../components/Badge.jsx'
import { Card } from '../../components/Card.jsx'
import { timeAgo } from '../../components/format.js'
import { RecordHistory } from '../../components/RecordHistory.jsx'

const PRI = { 1: 'danger', 2: 'danger', 3: 'warning', 4: 'info' }

export function IncidentsTable({ rows, asOf }) {
  return (
    <Card eyebrow="ServiceNow data" title="Open incidents" caption={`${rows.length} open, highest priority first`}>
      <div style={{ overflowX: 'auto' }}>
        <table className="table">
          <thead><tr><th scope="col">Number</th><th scope="col">Priority</th><th scope="col">Description</th><th scope="col">State</th><th scope="col">Assigned</th><th scope="col" style={{ textAlign: 'end' }}>Opened</th></tr></thead>
          <tbody>{rows.map((i) => (
            <tr key={i.incident_number}>
              <td className="cell-mono">{i.incident_number}<div><RecordHistory record={i} label={i.incident_number} /></div></td>
              <td><Badge kind={PRI[i.priority] || 'info'}>P{i.priority}</Badge></td>
              <td className="cell-name">{i.short_description}<div className="cell-sub cell-mono">{i.cluster_id}</div></td>
              <td>{i.state}</td>
              <td>{i.assignment_group || <span className="cell-sub">Unassigned</span>}</td>
              <td className="cell-date" style={{ textAlign: 'end', whiteSpace: 'nowrap' }}>{timeAgo(i.opened_at, asOf)}</td>
            </tr>))}
          </tbody>
        </table>
        {!rows.length && <p className="empty-note">No open incidents.</p>}
      </div>
    </Card>
  )
}
