import { ArrowRight, ShieldCheck } from 'lucide-react'
import { Badge } from '../../components/Badge.jsx'
import { Card } from '../../components/Card.jsx'
import { RecordHistory } from '../../components/RecordHistory.jsx'
import { Sev, SEV } from '../../components/Status.jsx'

const CVE_SEVERITY = { critical: SEV.critical, high: { label: 'High', color: 'var(--danger)' }, medium: { label: 'Medium', color: 'var(--warning)' }, low: { label: 'Low', color: 'var(--primary)' } }

export function Vulnerabilities({ rows, onAsk }) {
  const count = new Set(rows.map((r) => r.advisory_id)).size
  return <Card eyebrow="Security watch · All environments" title="CVEs to review" caption={`${count} advisories · ${rows.length} simulated cluster matches`} action={<Badge kind="info"><ShieldCheck size={13} /> Official feed snapshot</Badge>}>
    <p className="cve-notice">Real Kubernetes advisories. Cluster matches and triage statuses are simulated; exposure is unverified. <a href="https://kubernetes.io/docs/reference/issues-security/official-cve-feed/" target="_blank" rel="noopener noreferrer">View official feed</a></p>
    <div className="cve-list">{rows.map((r) => <article className="cve-item" key={`${r.advisory_id}-${r.cluster_id}`}>
      <div className="cve-heading"><a href={r.source_url} target="_blank" rel="noopener noreferrer" className="cell-mono">{r.advisory_id}</a><Sev meta={CVE_SEVERITY[r.severity]} /></div>
      <div><h3>{r.title}</h3><p className="cell-sub">{r.component} · {r.cluster_id}</p><p className="cve-step">{r.next_step}</p></div>
      <div className="cve-triage"><Badge kind={r.triage_status === 'Needs triage' ? 'warning' : 'primary'}>{r.triage_status}</Badge><button className="text-action" onClick={() => onAsk(`Triage ${r.advisory_id} for ${r.cluster_id}`, r.cluster_id)}>Ask about impact <ArrowRight size={14} /></button><RecordHistory record={r} label={r.advisory_id} /></div>
    </article>)}</div>
    {!rows.length && <p className="empty-note">No sample CVE matches in this environment. This is not a vulnerability scan.</p>}
    {!!rows.length && <p className="card-footnote">Feed timestamp: {rows[0].feed_updated_at} · Saved selection, automatic updates planned.</p>}
  </Card>
}
