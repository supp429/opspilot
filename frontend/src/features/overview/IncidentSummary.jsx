import { Badge } from '../../components/Badge.jsx'
import { Card, CardAction } from '../../components/Card.jsx'

export function IncidentSummary({ incidents, onNav, onAsk }) {
  const rows = [...incidents].sort((a, b) => a.priority - b.priority || a.opened_at.localeCompare(b.opened_at))
  return <Card className="overview-incidents" eyebrow="Incident queue · All environments" title="Open incidents" action={<CardAction onClick={() => onNav('incidents')}>View all</CardAction>}>
    <div className="incident-total"><strong className={rows.some((r) => r.priority <= 2) ? 'critical-text' : ''}>{rows.length}</strong><span>{rows.filter((r) => r.priority <= 2).length} at P1 / P2</span></div>
    <ol className="incident-preview" aria-label="Incidents by priority">
      {rows.slice(0, 4).map((r) => <li key={r.incident_number}>
        <Badge kind={r.priority <= 2 ? 'danger' : 'warning'}>P{r.priority}</Badge>
        <button onClick={() => onAsk(`Tell me about incident ${r.incident_number}`, r.cluster_id)}><span>{r.short_description}</span><small>{r.incident_number} · {r.cluster_id}</small></button>
      </li>)}
    </ol>
    {!rows.length && <p className="empty-note">No open incidents.</p>}
    {rows.length > 4 && <p className="card-footnote">Showing the 4 highest priority incidents.</p>}
  </Card>
}
