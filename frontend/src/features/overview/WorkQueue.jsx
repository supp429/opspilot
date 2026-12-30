import { ArrowRight, ClipboardCheck } from 'lucide-react'
import { Card, CardAction } from '../../components/Card.jsx'
import { Badge } from '../../components/Badge.jsx'
import { localTime } from '../activity/Activity.jsx'

const changeLabels = { pending: 'Pending approval', executing: 'Applying', verifying: 'Verifying',
  verified: 'Recovery verified', unverified: 'Unverified', stale: 'Stale', rejected: 'Rejected',
  revision_requested: 'Revision requested', expired: 'Expired', failed: 'Failed' }

function Row({ item, title, label, kind, time, onNav }) {
  const open = () => item.run_id
    ? onNav('triage', item.cluster_id, null, { runId: item.run_uid || item.run_id, env: item.environment })
    : onNav('alerts', item.cluster_id)
  return <button className="work-row" onClick={open}>
    <span><strong>{title}</strong><small>{item.cluster_id} · {item.environment.toUpperCase()}</small></span>
    {time && <time dateTime={time}>{localTime(time)}</time>}
    <Badge kind={kind}>{label}</Badge><ArrowRight size={15}/>
  </button>
}

export function WorkQueue({ ops, route, onNav }) {
  const { stage, env } = route
  const items = ops.changes.filter(c => (!env || env === 'all' || c.environment === env)
    && (!stage || c.state === 'pending'))
  return <Card className="work-queue col-12"
    title={<><ClipboardCheck/>{stage ? 'Pending approvals' : 'Change history'}{env && env !== 'all' && ' · ' + env.toUpperCase()}
      <span className="section-count">{items.length}</span></>}
    action={stage && <CardAction onClick={() => onNav('approvals')}>All changes</CardAction>}>
    <p className="cell-sub">Open an investigation to review the proposed image change and its decision history.</p>
    {!items.length && <p className="empty-note">No changes in this view.</p>}
    {items.map(item => <Row key={item.created_at} item={item} title={'Update ' + item.name + ' image'}
      time={item.updated_at} label={changeLabels[item.state] ?? item.state}
      kind={item.state === 'verified' ? 'success' : item.state === 'pending' ? 'warning' : 'primary'} onNav={onNav}/>)}
  </Card>
}
