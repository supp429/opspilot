import { ChevronRight, TriangleAlert } from 'lucide-react'
import { Card } from '../../components/Card.jsx'
import { EnvironmentSwitch } from './EnvironmentSwitch.jsx'
import { advisoryCount } from './operations.js'

export function Attention({ ops, incidents, advisories, env, onSelect, onNav }) {
  const scoped = row => env === 'all' || row.environment === env
  const cases = ops?.cases.filter(scoped)
  const pending = ops?.changes.filter(c => scoped(c) && c.state === 'pending').length
  const ready = cases?.filter(c => c.live && c.stage === 'triaged').length
  const items = [
    ['Pending approvals', pending, 'warning', 'approvals', { stage: 'pending', env }],
    ...(ready ? [['Live findings', ready, 'primary', 'triage', { queue: true, stage: 'live', env }]] : []),
    ['P1 incidents', incidents.filter(r => scoped(r) && r.priority === 1).length,
      'danger', 'incidents', { filters: { level: 'P1', env: env === 'all' ? '' : env } }],
    ['Investigations to review', cases?.filter(c => c.stage === 'review').length,
      'warning', 'triage', { queue: true, stage: 'review', env }],
    ['CVEs awaiting triage', advisoryCount(advisories.filter(r => scoped(r) && r.triage_status === 'Needs triage')),
      'purple', 'vulnerabilities', { filters: { pending: true, env } }],
  ]
  return <Card className="overview-attention" title={<><TriangleAlert/>Needs your attention</>}
    action={<EnvironmentSwitch env={env} onChange={onSelect}/>}>
    <div className="compact-list">
      {items.map(([label, count, color, view, options]) =>
        <button key={label} disabled={count == null} onClick={() => onNav(view, null, null, options)}>
          <span className="signal" style={{ '--tone': count ? 'var(--' + color + ')' : 'var(--t-light)' }}/>
          {label}<strong className={color === 'danger' && count ? 'critical-text' : ''}>{count ?? '—'}</strong>
          <ChevronRight size={14}/>
        </button>)}
    </div>
  </Card>
}
