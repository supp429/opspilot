import { useEffect, useRef, useState } from 'react'
import { api } from '../../services/api.js'

const actions = {
  context: ['Provide additional context', 'What changed?', 'Add context and investigate', 'Provided context',
    'The supervisor will use this lead to choose a check. Only observed evidence can establish the cause.'],
  recheck: ['Request further investigation', 'Check to perform', 'Run check', 'Requested further investigation',
    'The agent will start with this read-only check and save a new assessment.'],
  confirm: ['Confirm diagnosis', 'Your diagnosis', 'Confirm and recheck', 'Confirmed a diagnosis',
    'The agent will check the evidence independently. An eligible repair still requires a separate proposal and approval.'],
  dismiss: ['Mark as false positive', 'Reason', 'Dismiss investigation', 'Marked as false positive',
    'This removes the assessment from Active. Monitoring continues and the source alert stays unchanged.'],
  manual: ['Resolve manually', 'What did you do?', 'Record and verify', 'Reported a manual repair',
    'OpsPilot will check the rollout, replacement pod and HTTP probes. The investigation stays open if verification fails.'],
  escalate: ['Escalate', 'Assign to', 'Assign for review', 'Escalated for review',
    'This assigns the investigation inside OpsPilot. Contact the team separately.'],
}

const outcomes = {
  resumed: 'The supervisor started another assessment. See the following entry for its findings.',
  dismissed: 'This decision applies to this assessment. The source alert was left unchanged.',
  escalated: 'Assigned in OpsPilot. No external notification was sent.',
  unverified: 'Recovery remains unverified. Check the deployment, monitoring access and executor credentials.',
  verified: 'OpsPilot verified the replacement pod, rollout and HTTP probes.',
}

export function reviewEvents(run) {
  return (run.reviews || []).map(r => ({
    key: 'review-' + r.id, at: r.recorded_at, kind: 'human', actor: r.actor,
    title: actions[r.action][3], summary: r.detail, body: outcomes[r.outcome],
    tag: r.outcome === 'verified' ? 'Recovery verified' : r.outcome === 'unverified' ? 'Verification incomplete' : null,
  }))
}

export function HumanReview({ run, cluster, reload, onVersion, onReviewed }) {
  const options = run.review_options || {}
  const latest = run.reviews?.findLast(r => r.run_id === run.run_id)
  const [action, setAction] = useState('')
  const [choice, setChoice] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const active = useRef(true)
  useEffect(() => {
    active.current = true
    return () => { active.current = false }
  }, [])
  const available = Object.keys(options)
  if (!available.length) return null

  async function submit(event) {
    event.preventDefault()
    if (busy || !choice || !options[action]?.[choice]) return
    setBusy(true)
    setError('')
    try {
      const result = await api.review(run.run_uid, { action, choice, previous: latest?.id || 0 }, cluster)
      if (!active.current) return
      if (result.run_uid !== run.run_uid) onVersion(result.run_uid)
      else reload()
      onReviewed?.()
    } catch (e) {
      setError(e.message)
      setBusy(false)
    }
  }

  return <details className="case-box human-review" open={run.stage === 'review'}>
    <summary>Human review</summary>
    {latest?.outcome === 'escalated' && <p>Assigned to <strong>{latest.detail}</strong> in OpsPilot.</p>}
    {latest?.outcome === 'unverified' && <p role="status">{outcomes.unverified}</p>}
    <form onSubmit={submit}>
      <label>Action
        <select required disabled={busy} value={action} onChange={e => {
          setAction(e.target.value)
          setChoice('')
          setError('')
        }}>
          <option value="">Choose a review action</option>
          {available.map(key => <option key={key} value={key}>{actions[key][0]}</option>)}
        </select>
      </label>
      {options[action] && <>
        <label>{actions[action][1]}
          <select required disabled={busy} value={choice} onChange={e => setChoice(e.target.value)}>
            <option value="">Choose an option</option>
            {Object.entries(options[action]).map(([key, label]) => <option key={key} value={key}>{label}</option>)}
          </select>
        </label>
        <button type="submit" className="btn btn--primary" disabled={busy || !choice}>
          {busy ? 'Reviewing…' : actions[action][2]}
        </button>
      </>}
    </form>
    <p className="cell-sub">{actions[action]?.[4] || 'Your decision goes into the history. Review actions cannot change the cluster.'}</p>
    {error && <p className="error-note" role="alert">{error} <button className="text-action" onClick={reload}>Refresh</button></p>}
  </details>
}
