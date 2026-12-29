import { Ticket, Users } from 'lucide-react'
import { Badge } from '../../components/Badge.jsx'
import { Card, CardAction } from '../../components/Card.jsx'

export function IncidentSummary({ incidents, onNav, onAsk }) {
  const rows = [...incidents].sort((a, b) => a.priority - b.priority || a.opened_at.localeCompare(b.opened_at))
  return <Card className="overview-incidents"
    title={<><Ticket />Open incidents <span className="section-count">{rows.length}</span></>}
    action={<CardAction onClick={() => onNav('incidents')}>View all</CardAction>}>
    <ol className="incident-preview" aria-label="Incidents by priority">
      {rows.slice(0, 4).map(r => <li key={r.incident_number}>
        <button type="button" title={'Ask OpsPilot about ' + r.incident_number}
          onClick={() => onAsk(`Tell me about incident ${r.incident_number}`, r.cluster_id,
            { id: r.incident_number, cluster: r.cluster_id, title: r.short_description })}>
          <Badge kind={r.priority === 1 ? 'danger' : r.priority === 2 ? 'warning' : 'primary'}>P{r.priority}</Badge>
          <span className="incident-description">{r.short_description}</span>
          <span className="incident-meta">
            <span>{r.incident_number} · {r.cluster_id}</span>
            <span className={!r.assignment_group && r.priority === 1 ? 'critical-text' : ''}>
              <Users size={13} />{r.assignment_group || 'Unassigned'}
            </span>
          </span>
        </button>
      </li>)}
    </ol>
    {!rows.length && <p className="empty-note">No open incidents.</p>}
  </Card>
}
