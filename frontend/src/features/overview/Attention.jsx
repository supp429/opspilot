import { ChevronLeft, ChevronRight, MessageSquare, ScanSearch, TriangleAlert } from 'lucide-react'
import { Badge } from '../../components/Badge.jsx'
import { Card } from '../../components/Card.jsx'
import { SEV } from '../../components/Status.jsx'
import { findingQuestion } from '../triage/question.js'
import { environments, EnvironmentSwitch } from './EnvironmentSwitch.jsx'

export function Attention({ triage, selection, onSelect, onAsk, onNav }) {
  const { env, id } = selection
  const findings = triage.findings.filter(f => env === 'all' || f.environment === env)
  const current = Math.max(0, findings.findIndex(f => f.id === id))
  const f = findings[current]
  const move = step => onSelect({ env, id: findings[(current + step + findings.length) % findings.length].id })

  return <Card className="overview-attention" title={<><TriangleAlert />Needs immediate attention</>}
    action={<EnvironmentSwitch env={env} onChange={env => onSelect({ env, id: null })} />}>
    <div className="attention-body" aria-live="polite" aria-atomic="true">
      {f ? <>
        <div className="attention-meta">
          <Badge kind={SEV[f.severity].badge}>{SEV[f.severity].label}</Badge>
          <span className="cell-mono">{f.cluster_id}</span>
          <span>{environments.find(item => item.id === f.environment)?.label}</span>
          <span>{f.confidence} confidence</span>
        </div>
        <h3>{f.title}</h3>
        <p>{f.impact}</p>
      </> : <p className="empty-note">No findings need attention in this scope.</p>}
    </div>
    <div className="attention-footer">
      {f && <>
        <button type="button" className="btn btn--primary" onClick={() => onNav('triage', f.cluster_id, f.id)}>
          <ScanSearch />Investigate
        </button>
        <button type="button" className="btn btn--ghost" onClick={() => onAsk(findingQuestion(f), f.cluster_id,
          { id: f.alert_ids[0], title: f.title, cluster: f.cluster_id, env: f.environment, runId: f.run_id, findingId: f.id })}>
          <MessageSquare />Ask OpsPilot
        </button>
      </>}
      <div className="attention-controls">
        <button type="button" className="icon-btn" aria-label="Previous finding" disabled={findings.length < 2} onClick={() => move(-1)}><ChevronLeft /></button>
        <span title="Ranked by alert severity and count, related incident priority and environment">
          <span className="rank-label">Agent rank </span>{f ? current + 1 : 0} of {findings.length}
        </span>
        <button type="button" className="icon-btn" aria-label="Next finding" disabled={findings.length < 2} onClick={() => move(1)}><ChevronRight /></button>
      </div>
    </div>
  </Card>
}
