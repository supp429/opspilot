import { ArrowLeft, ArrowRight, MessageSquare } from 'lucide-react'
import { useState } from 'react'
import { Badge } from '../../components/Badge.jsx'
import { Card } from '../../components/Card.jsx'
import { engineLabel } from '../../components/format.js'
import { SEV } from '../../components/Status.jsx'
import { EnvironmentSwitch } from './EnvironmentSwitch.jsx'

export function Attention({ triage, onAsk, onNav }) {
  const [index, setIndex] = useState(0)
  const [env, setEnv] = useState('all')
  const findings = (triage?.findings ?? []).filter((f) => env === 'all' || f.environment === env)
  const current = Math.min(index, Math.max(0, findings.length - 1))
  const f = findings[current]
  const controls = <div className="attention-controls">
    <button type="button" className="icon-btn" aria-label="Previous finding" disabled={findings.length < 2} onClick={() => setIndex((current - 1 + findings.length) % findings.length)}><ArrowLeft size={16} /></button>
    <span>{findings.length ? current + 1 : 0} / {findings.length}</span>
    <button type="button" className="icon-btn" aria-label="Next finding" disabled={findings.length < 2} onClick={() => setIndex((current + 1) % findings.length)}><ArrowRight size={16} /></button>
  </div>
  return <Card className="overview-attention" eyebrow="Triage agent" title="Needs immediate attention" action={controls}>
    <div className="attention-scope"><EnvironmentSwitch env={env} onChange={(next) => { setEnv(next); setIndex(0) }} includeAll label="Attention environment" /></div>
    <div className="attention-body" aria-live="polite" aria-atomic="true">
      {f ? <><div className="attention-meta"><Badge kind={SEV[f.severity].badge}>{SEV[f.severity].label}</Badge><span className="cell-mono">{f.cluster_id}</span></div><h3>{f.title}</h3><p>{f.impact}</p><div className="card-footnote">{f.alert_ids.length} related alerts · {f.confidence} confidence</div></> : <p className="empty-note">No findings need attention.</p>}
    </div>
    <div className="attention-footer"><span className="cell-sub">{engineLabel(f?.engine ?? triage?.engine)}</span>{f && <button className="card-action" onClick={() => onAsk(f.alert_names.includes('ImagePullBackOff') ? `Why is ImagePullBackOff happening for ${f.alert_ids[0]} on ${f.cluster_id}?` : `Explain triage and next steps for ${f.cluster_id}`, f.cluster_id)}><MessageSquare size={15} /> Ask about this</button>}</div>
    <button className="text-action" onClick={() => onNav('triage')}>View all triage findings <ArrowRight size={14} /></button>
  </Card>
}
