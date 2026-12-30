export const eventLabels = {
  pending: 'Proposed an image change', approved: 'Approved the proposal', executing: 'Revalidated the target',
  verified: 'Verified recovery', unverified: 'Could not confirm recovery', stale: 'Stopped for a fresh review',
  rejected: 'Rejected the proposal', expired: 'Approval window expired', revision_requested: 'Requested a revision',
  failed: 'Could not apply the change',
}

// A verification retry is a read. Only the initial Kubernetes acknowledgement
// can establish that the patch was applied.
export function applied(event) {
  return event.event === 'verifying' && event.actor === 'k8s-admin-agent'
}

export function runHeading(version, previous) {
  if (version.needs_review) return 'Requested human review'
  if (previous?.assessment && previous.assessment === version.assessment) return 'Rechecked the earlier finding'
  const signals = version.diagnostic_signals
  if (signals?.length === 1) {
    const action = {
      'no such host': 'Identified a DNS failure', 'manifest unknown': 'Found a missing image manifest',
      unauthorized: 'Identified a registry access failure', 'certificate error': 'Detected a certificate error',
      'rate limit': 'Detected registry throttling', 'connection timeout': 'Detected a registry timeout',
    }[signals[0]]
    if (action) return action
  }
  return previous ? 'Updated the assessment' : 'Completed initial triage'
}

export function runSummary(version, previous) {
  if (previous?.assessment && previous.assessment === version.assessment) {
    return 'Assessment unchanged after checking ' + countLabel(version.alert_ids.length, 'alert') + '.'
  }
  const text = version.assessment || version.title
  if (text.length <= 140) return text
  const first = text.match(/^.{25,160}?[.!?](?=\s)/)
  return first ? first[0] : text
}

export const day = iso => new Date(iso).toLocaleDateString('en-GB', { timeZone: 'UTC', day: 'numeric', month: 'short', year: 'numeric' })
export const clock = iso => new Date(iso).toISOString().slice(11, 19)
export const countLabel = (count, unit) => count + ' ' + unit + (count === 1 ? '' : 's')

export function milestones(run) {
  const first = run.versions.at(-1)
  const latest = run.versions[0]
  const nodes = []
  if (run.live) {
    const start = run.subjects.map(s => s.detected_at).filter(Boolean).sort()[0]
    if (start) nodes.push(['Detected', start])
  }
  nodes.push([first === latest ? 'Triaged' : 'First triage', first.recorded_at])
  if (first !== latest) nodes.push(['Latest triage', latest.recorded_at])
  // Never splice a rejected proposal or a different run into an approval chain.
  const changes = run.changes.filter(c => c.run_id === latest.run_id)
  const proposal = changes.at(-1)?.change_id
  const labels = { pending: 'Proposed', approved: 'Approved', verified: 'Verified' }
  for (const change of changes) {
    if (change.change_id !== proposal) continue
    const label = applied(change) ? 'Applied' : labels[change.event]
    if (label) nodes.push([label, change.recorded_at])
  }
  const review = run.reviews?.findLast(r => r.run_id === latest.run_id)
  if (review) {
    const label = { verified: 'Verified', unverified: 'Unverified', dismissed: 'Dismissed', escalated: 'Escalated' }[review.outcome]
    if (label) nodes.push([label, review.recorded_at])
  }
  return nodes
}

export function runStage(run) {
  // The server reconciles evidence with the approval ledger. Keep older API snapshots usable.
  if (run.stage) return run.stage
  const state = run.remediation?.change?.state
  if (state === 'verified') return 'resolved'
  if (state === 'executing') return 'applying'
  if (state === 'verifying') return 'verifying'
  if (run.status === 'Review required') return 'review'
  if (state === 'pending') return 'approval'
  return state ? 'review' : 'triaged'
}


export function supervisorMode(review) {
  if (!review) return null
  if (review.mode === 'routine') return 'Routine triage'
  if (review.mode === 'deepagents') return 'Deep Agents'
  return review.fallback ? 'Rules fallback' : 'Rules'
}
