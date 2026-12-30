import { useEffect, useState } from 'react'
import { Activity, Play, ScanSearch } from 'lucide-react'
import { Badge } from '../../components/Badge.jsx'
import { Card } from '../../components/Card.jsx'
import { Drawer } from '../../components/Drawer.jsx'
import { api } from '../../services/api.js'
import { liveCluster } from '../../services/fleet.js'
import { localTime } from '../activity/Activity.jsx'

const outcomes = {
  started: 'Image change accepted. Waiting for the monitor to detect the failed pull.',
  executing: 'Change submitted. Wait for the next scan before acting.',
  unknown: 'Change outcome unknown. Inspect checkout before starting another exercise.',
  failed: 'Kubernetes rejected the change. Check the executor and review again.',
  stale: 'Evidence changed or could not be verified. Start a new review.',
}

function ExerciseReview({ proposal, busy, error, onClose, onAction }) {
  const t = proposal.target
  const [expired, setExpired] = useState(false)
  useEffect(() => {
    const timer = setTimeout(() => setExpired(true), Math.max(0, Date.parse(proposal.expires_at) - Date.now()))
    return () => clearTimeout(timer)
  }, [proposal])
  return <Drawer title="Review live exercise" onClose={onClose}>
    <div className="exercise-review">
      <Badge kind="warning">Live Kubernetes change</Badge>
      <h3>Trigger ImagePullBackOff</h3>
      <p>Replace the working checkout image with a deliberately unavailable image. This will stall the rollout and may interrupt service in the disposable lab.</p>
      <dl className="record-facts">
        <dt>Cluster</dt><dd>{t.cluster}</dd>
        <dt>Namespace</dt><dd>{t.namespace}</dd>
        <dt>Target</dt><dd>{t.kind}/{t.name}</dd>
        <dt>Version</dt><dd>{t.version}</dd>
        <dt>Container</dt><dd>{t.container}</dd>
        <dt>Before</dt><dd><code>{t.before}</code></dd>
        <dt>After</dt><dd><code>{t.after}</code></dd>
      </dl>
      <p>OpsPilot will investigate the resulting alert. Restoring the working image requires a separate approval in the investigation.</p>
      <p className="cell-sub">One use · Expires {localTime(proposal.expires_at)}</p>
      {error && <p role="alert">{error}</p>}
      {expired && <p role="status">Review expired. Close this panel and start a new review.</p>}
      <div className="record-options">
        <button className="btn btn--primary" disabled={expired || busy} onClick={() => onAction('confirm')}>Confirm live exercise</button>
        <button className="btn btn--ghost" disabled={busy} onClick={() => onAction('cancel')}>Cancel</button>
      </div>
    </div>
  </Drawer>
}

export function LiveCheckout({ live, onNav, onAsk, onRefresh }) {
  const [proposal, setProposal] = useState(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const lab = live.overview?.lab
  const current = live.exercise
  const alert = live.alerts?.find(a => a.container === 'checkout' && a.pod?.startsWith('checkout-'))
  const finding = live.triage?.findings.find(f => f.alert_ids.includes(alert?.alert_id))
  const last = live.activity?.runs[0]
  const waiting = current && !current.recovered && ['started', 'executing', 'unknown'].includes(current.state)
  const open = id => onNav('triage', liveCluster, null, { runId: id, env: 'dev' })
  async function act(action) {
    setBusy(true)
    setError('')
    try {
      const result = await api.exercise(action, proposal?.exercise_id)
      setProposal(result.state === 'pending' ? result : null)
      await onRefresh()
    } catch (err) {
      setError(err.message)
      if (action !== 'prepare') {
        setProposal(null)
        await onRefresh()
      }
    } finally { setBusy(false) }
  }
  return <Card className="live-checkout" title={<><Activity />{liveCluster}</>}
    action={<Badge kind={lab?.stale || live.error ? 'warning' : 'primary'}>{live.error ? 'Unavailable' : lab.stale ? 'Stale' : 'Live · Dev'}</Badge>}>
    {live.error ? <p role="alert">Live data unavailable. Sample data is still available. {live.error}</p> : <>
      <p className="cell-sub">Deployment/checkout · opspilot-lab</p>
      <p className="live-state" aria-live="polite">{lab.stale ? 'Check the monitoring worker before acting.'
        : alert ? <><strong>{alert.alertname}</strong> · {alert.alert_id}<br/>{alert.pod}</>
        : !current?.recovered && outcomes[current?.state] || 'No active checkout image pull alert.'}</p>
      {alert && <details>
        <summary>Pod evidence</summary>
        <dl className="record-facts">
          <dt>Image</dt><dd>{alert.image || 'Unknown'}</dd>
          <dt>Pull error</dt><dd>{alert.signals?.join(', ') || 'No recognized error'}</dd>
          <dt>Events</dt><dd>{alert.events?.join(', ') || 'No matching events'}</dd>
        </dl>
      </details>}
      {lab.stale && <button className="text-action" onClick={() => onNav('activity')}>View agent activity</button>}
      <div className="record-options">
        {alert ? <button className="btn btn--primary" onClick={() => finding?.run_id ? open(finding.run_id) : onNav('alerts', liveCluster)}>
          <ScanSearch size={15}/>{finding?.run_id ? 'Investigate' : 'View alert'}</button>
          : lab.admin && onRefresh && !waiting && <button className="btn btn--primary" onClick={() => act('prepare')} disabled={busy || lab.stale}>
            <Play size={14}/>{busy ? 'Checking…' : 'Start exercise'}</button>}
        {alert && <button className="text-action" onClick={() => onAsk(
          `Why is ImagePullBackOff happening for ${alert.alert_id} on ${liveCluster}?`, liveCluster,
          { id: alert.alert_id, title: alert.alertname, cluster: liveCluster, env: 'dev', runId: finding?.run_id }
        )}>Ask OpsPilot</button>}
        {last && !alert && <button className="text-action" onClick={() => open(last.run_uid || last.run_id)}>View latest run</button>}
      </div>
    </>}
    {error && !proposal && <p role="alert" className="error-note">{error}</p>}
    {proposal && <ExerciseReview proposal={proposal} busy={busy} error={error}
      onClose={() => { if (!busy) setProposal(null) }} onAction={act} />}
  </Card>
}
