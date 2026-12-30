import { History } from 'lucide-react'
import { Badge } from '../../components/Badge.jsx'
import { Card } from '../../components/Card.jsx'
import { engineLabel, timeAgo } from '../../components/format.js'
import { Marker, SEV } from '../../components/Status.jsx'
import { supervisorMode } from './timeline.js'
import { findingQuestion } from './question.js'

const checks = {
  inspect_pod: 'Pod status and image', get_pod_events: 'Check pod events',
  search_runbooks: 'Search runbooks', review_changes: 'Review changes',
  check_image_manifest: 'Verify image tag', assess: 'Assessment',
  planner: 'Select next check', handoff: 'Human review',
}

function InvestigationSteps({ finding }) {
  const steps = finding.investigation_steps
  if (!steps?.length) return null
  return <details className="investigation-checks" open>
    <summary>Investigation steps · {steps.length}</summary>
    <ol>{steps.map((step, index) => <li key={`${step.check}-${index}`}>
      <strong>{checks[step.check] ?? step.check}</strong>
      <span className="cell-sub"> · {step.selected_by} · {step.status}</span>
      <p>{step.detail}</p>
    </li>)}</ol>
  </details>
}

export function Finding({ f, asOf, onAsk, onReference, onKnowledge, onFinding, onChat }) {
  const sev = SEV[f.severity]
  return (
    <article className="finding">
      <Marker color={sev.color} />
      <div>
        <div className="finding-title">{f.title}<Badge kind={sev.badge}>{sev.label}</Badge></div>
        <div className="finding-meta">{f.cluster_id} · {f.environment} · first fired {timeAgo(f.first_fired, asOf)} · {f.alert_ids.length} {f.alert_ids.length === 1 ? 'alert' : 'alerts'} · {f.confidence} confidence</div>
        <p className="finding-impact">{f.impact}</p>
        {(onFinding || onChat || onAsk) && <div className="record-options">
          {onFinding && <button className="btn btn--ghost" onClick={() => onFinding(f)}>
            {f.run_id ? <><History size={14} />Investigation history</> : 'Open investigation'}
          </button>}
          {(onChat || onAsk) && <button className="text-action" onClick={() => onChat ? onChat(f) : onAsk(findingQuestion(f), f.cluster_id)}>Ask OpsPilot</button>}
        </div>}
        <div className="finding-block"><span className="eyebrow">{f.needs_review ? 'Human review needed' : 'Likely cause'}</span><p>{f.likely_cause}</p></div>
        <InvestigationSteps finding={f} />
        <div className="finding-block"><span className="eyebrow">Next steps</span><ol>{f.steps.map((s, i) => <li key={i}>{s}</li>)}</ol></div>
        <div className="finding-refs">
          {f.incident_numbers.map(n => <button key={n} onClick={() => onReference(n, f)}><Badge kind="purple">{n}</Badge></button>)}
          {f.related_changes.map(c => <button key={c.change_id} onClick={() => onReference(c.change_id, f)}><Badge kind="warning" title={c.short_description}>{c.change_id}</Badge></button>)}
        </div>
        <details className="finding-sources">
          <summary>Analysis and sources</summary>
          <p>{engineLabel(f.engine, f.model)}</p>
          {f.supervision && <p>Investigation supervisor · {supervisorMode(f.supervision)} · Assigned to {f.supervision.assigned_to}</p>}
          {f.planner && <p>Check selection · {f.planner}</p>}
          <p>Alerts · {f.alert_names.join(', ')}</p>
          <div className="finding-refs">{f.alert_ids.map(id => <button key={id} className="text-action cell-mono" onClick={() => onReference(id, f)}>{id}</button>)}</div>
          {f.knowledge?.map(p => <div key={p.chunk_id}>
            <p>{p.excerpt}</p>
            <button className="text-action" onClick={() => onKnowledge(p.chunk_id)}>{p.document} · {p.section}</button>
          </div>)}
        </details>
      </div>
    </article>
  )
}

export function Triage({ triage, cluster, findingId, onFinding, ...actions }) {
  const findings = triage.findings.filter(f => (!cluster || f.cluster_id === cluster) && (!findingId || f.id === findingId))
  return (
    <Card title={findingId ? 'Finding details' : 'Ranked findings'}
      caption="k8s-triage-agent ranks findings by alert severity and count, related incident priority and environment.">
      <div className="findings">
        {findings.map(f => <Finding key={f.id} f={f} asOf={f.live_as_of || triage.as_of} onFinding={findingId && !f.run_id ? null : onFinding} {...actions} />)}
        {!findings.length && <p className="empty-note">{findingId ? 'This finding is no longer in the current results.' : 'Nothing needs attention.'}</p>}
      </div>
    </Card>
  )
}
