import { useEffect, useRef, useState } from 'react'
import { ShieldCheck } from 'lucide-react'
import { Badge } from '../../components/Badge.jsx'
import { api } from '../../services/api.js'
import { localTime } from '../activity/Activity.jsx'

const labels = {
  pending: 'Awaiting approval', expired: 'Expired', executing: 'Applying change',
  verifying: 'Checking recovery', unverified: 'Recovery unverified', verified: 'Recovery verified',
  rejected: 'Rejected', stale: 'Review again', revision_requested: 'Revision requested', failed: 'Failed',
}

export function Remediation({ runId, cluster, review, reload, onRecovered }) {
  const { change, eligible, local } = review
  const { target, state, events, expires_at: expires } = change || {}
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [confirming, setConfirming] = useState(false)
  const waiting = state === 'executing' || state === 'verifying'
  const canPrepare = eligible && (!change || state === 'expired' || state === 'stale')
  const canRecheck = state === 'unverified' || (waiting && change.interrupted)
  const previous = useRef(state)
  useEffect(() => {
    if (state === 'verified' && previous.current !== 'verified') onRecovered?.()
    previous.current = state
  }, [state, onRecovered])
  useEffect(() => {
    if (busy || (!waiting && state !== 'pending')) return
    const timer = setTimeout(reload, waiting ? 2500 : Math.max(1000, Date.parse(expires) - Date.now() + 500))
    return () => clearTimeout(timer)
  }, [busy, waiting, state, expires, reload])
  useEffect(() => { setConfirming(false) }, [change?.change_id, state])
  async function act(action) {
    setBusy(true)
    setError('')
    setConfirming(false)
    try {
      await api.change(runId, action, action === 'prepare' ? undefined : change.change_id, cluster)
    } catch (e) {
      setError(e.message)
    } finally {
      reload()
      setBusy(false)
    }
  }
  return <section className="remediation" aria-label="Checkout remediation">
    <div className="remediation-title">
      <ShieldCheck size={18} aria-hidden="true" /><strong>Update checkout image</strong>
      <Badge kind={state === 'verified' ? 'success' : state === 'pending' || canRecheck ? 'warning' : 'primary'}>
        {labels[state] || 'Proposed fix'}
      </Badge>
    </div>
    <p className="cell-sub">k8s-admin-agent · {target ? target.cluster : 'kind-dev01'} · opspilot-lab · Deployment/checkout</p>
    {target ? <>
      <dl className="record-facts">
        <dt>Source pod</dt><dd>{target.pod}</dd>
        <dt>Container</dt><dd>{target.container} · Deployment version {target.version}</dd>
        <dt>Before</dt><dd><code>{target.before}</code></dd>
        {target.verified_at && <><dt>Restore point</dt><dd>Verified on this Deployment · {localTime(target.verified_at)}</dd></>}
        <dt>After</dt><dd><code>{target.after}</code></dd>
      </dl>
      {state === 'pending' && <>
        <p>Replace the failing image reference with the pinned Python runtime for the lab HTTP app. This starts a one-replica rollout. The replacement could fail to start.</p>
        <p>OpsPilot will check the rollout and HTTP probes. Rollback needs a separate review. The old image is known to fail.</p>
        <p className="cell-sub">Approval expires {localTime(expires)} · One use</p>
      </>}
      <p role="status">{events.at(-1)?.detail}</p>
      <details><summary>Change history ({events.length})</summary>
        <ol>{events.map((event, i) => <li key={i}>
          <strong>{labels[event.event] || 'Approved'}</strong> · {event.actor} · {localTime(event.recorded_at)}
          <p>{event.detail}</p>
        </li>)}</ol>
      </details>
    </> : <p>Check the live owner and failing image to prepare a proposed fix. You can review the exact change before anything is applied.</p>}
    {!local && <p>Decisions are available only on the local lab dashboard with approval controls enabled.</p>}
    {local && state === 'pending' && !eligible && <p>Review the latest investigation before approving a change.</p>}
    {error && <p className="error-note" role="alert">{error}</p>}
    {local && <div className="record-options">
      {busy ? <span role="status">Checking change status…</span> : canPrepare ?
        <button className="btn btn--primary" onClick={() => act('prepare')}>Prepare proposal</button> :
        canRecheck ? <button className="btn btn--ghost" onClick={() => act('verify')}>Recheck recovery</button> :
        state === 'pending' && (confirming && eligible ? <>
          <strong>Apply this image change to the live checkout Deployment now?</strong>
          <button className="btn btn--primary" onClick={() => act('approve')}>Confirm live change</button>
          <button className="btn btn--ghost" onClick={() => setConfirming(false)}>Cancel</button>
        </> : <>
          {eligible && <button className="btn btn--primary" onClick={() => setConfirming(true)}>Approve and execute</button>}
          <button className="btn btn--ghost" onClick={() => act('reject')}>Reject</button>
          <button className="btn btn--ghost" onClick={() => act('revise')}>Request revision</button>
        </>)}
    </div>}
  </section>
}
