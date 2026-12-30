import { ChevronDown, ExternalLink, MessageSquare, ShieldAlert } from 'lucide-react'
import { Badge } from '../../components/Badge.jsx'
import { Card } from '../../components/Card.jsx'
import { RecordHistory } from '../../components/RecordHistory.jsx'
import { Sev, SEV } from '../../components/Status.jsx'

const CVE_SEVERITY = { critical: SEV.critical, high: { label: 'High', color: 'var(--danger)' }, medium: { label: 'Medium', color: 'var(--warning)' }, low: { label: 'Low', color: 'var(--primary)' } }

function Advisory({ matches, onAsk }) {
  const advisory = matches[0]
  const pending = matches.filter(r => r.triage_status === 'Needs triage').length
  return <details className="cve-item">
    <summary>
      <span className="cve-heading">
        <span className="cell-mono">{advisory.advisory_id}</span>
        <Sev meta={CVE_SEVERITY[advisory.severity]} /><ChevronDown size={16} />
      </span>
      <span>{advisory.title}</span>
      <span className="cell-sub">{matches.length} {matches.length === 1 ? 'match' : 'matches'} · {pending} awaiting triage</span>
    </summary>
    <a className="text-action" href={advisory.source_url} target="_blank" rel="noopener noreferrer">
      Official advisory <ExternalLink size={12} />
    </a>
    {matches.map(r => <div key={r.cluster_id} className="cve-match">
      <div><span className="cell-mono">{r.cluster_id}</span>
        <Badge kind={r.triage_status === 'Needs triage' ? 'warning' : 'primary'}>{r.triage_status}</Badge>
      </div>
      <p>{r.component} · {r.next_step}</p>
      <div>
        <button className="text-action" onClick={() => onAsk(`Triage ${r.advisory_id} for ${r.cluster_id}`, r.cluster_id)}>
          <MessageSquare size={14} />Ask about impact
        </button>
        <RecordHistory record={r} label={r.advisory_id} />
      </div>
    </div>)}
  </details>
}

export function Vulnerabilities({ rows, filters = {}, onNav, onAsk }) {
  const advisories = new Map()
  for (const row of rows) {
    if (filters.env && filters.env !== 'all' && row.environment !== filters.env) continue
    if (filters.pending && row.triage_status !== 'Needs triage') continue
    if (!advisories.has(row.advisory_id)) advisories.set(row.advisory_id, [])
    advisories.get(row.advisory_id).push(row)
  }
  return <Card className="overview-cves col-12" title={<><ShieldAlert />CVEs to review <span className="section-count">{advisories.size}</span></>}
    action={<a className="card-action" href="https://kubernetes.io/docs/reference/issues-security/official-cve-feed/" target="_blank" rel="noopener noreferrer">Official feed <ExternalLink /></a>}>
    <p className="cve-notice">Cluster matches and triage statuses are simulated. Exposure is unverified.</p>
    {filters.pending && <button className="text-action" onClick={() => onNav('vulnerabilities')}>
      Needs triage · {filters.env === 'all' ? 'All environments' : filters.env} · Clear filters</button>}
    {Array.from(advisories, ([id, matches]) => <Advisory key={id} matches={matches} onAsk={onAsk} />)}
    {!advisories.size && <p className="empty-note">No simulated cluster matches.</p>}
    {!!rows.length && <p className="card-footnote">Feed snapshot · <time dateTime={rows[0].feed_updated_at}>{rows[0].feed_updated_at}</time></p>}
  </Card>
}
