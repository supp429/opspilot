import { Badge } from '../../components/Badge.jsx'
import { Card, CardAction } from '../../components/Card.jsx'
import { engineLabel, timeAgo } from '../../components/format.js'
import { Marker, SEV } from '../../components/Status.jsx'

function Finding({ f, asOf, full, onAsk }) {
  const sev = SEV[f.severity]
  return (
    <article className="finding">
      <Marker color={sev.color} />
      <div>
        <div className="finding-title">{f.title}<Badge kind={sev.badge}>{sev.label}</Badge></div>
        <div className="finding-meta">{f.cluster_id} · {f.environment} · first fired {timeAgo(f.first_fired, asOf)} · {f.alert_ids.length} alerts · {f.confidence} confidence</div>
        <p className="finding-impact">{f.impact}</p>
        {onAsk && <button className="text-action finding-ask" onClick={() => onAsk(f.alert_names.includes('ImagePullBackOff') ? `Why is ImagePullBackOff happening for ${f.alert_ids[0]} on ${f.cluster_id}?` : `Explain triage and next steps for ${f.cluster_id}`, f.cluster_id)}>Ask about this finding</button>}
        {full && (
          <>
            <div className="finding-block"><span className="eyebrow">Likely cause</span><p>{f.likely_cause}</p></div>
            <div className="finding-block"><span className="eyebrow">Next steps</span><ol>{f.steps.map((s, i) => <li key={i}>{s}</li>)}</ol></div>
          </>
        )}
        {(f.incident_numbers.length > 0 || (full && f.related_changes.length > 0)) && (
          <div className="finding-refs">
            {f.incident_numbers.map((n) => <Badge key={n} kind="purple">{n}</Badge>)}
            {full && f.related_changes.map((c) => <Badge key={c.change_id} kind="warning" title={c.short_description}>{c.change_id}</Badge>)}
          </div>
        )}
      </div>
    </article>
  )
}

export function Triage({ triage, limit, onMore, onAsk }) {
  const list = limit ? triage?.findings.slice(0, limit) : triage?.findings
  const engine = engineLabel(triage?.engine)
  return (
    <Card eyebrow="Agent" title="Needs attention"
      caption={triage ? `${triage.findings.length} findings · ${engine} · read-only` : undefined}
      action={limit && triage?.findings.length > limit ? <CardAction onClick={onMore}>All findings</CardAction> : null}>
      <div className="findings">
        {list?.map((f) => <Finding key={f.id} f={f} asOf={triage.as_of} full={!limit} onAsk={onAsk} />)}
        {triage && !list?.length && <p className="empty-note">Nothing needs attention.</p>}
      </div>
    </Card>
  )
}
