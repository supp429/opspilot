import assert from 'node:assert/strict'
import test from 'node:test'
import { briefId, caseId, caseTitle, filterCases } from './cases.js'
import { milestones, runHeading, runStage, runSummary } from './timeline.js'

const sample = {
  live: false, stage: 'triaged', severity: 'warning', investigation_id: 3, cluster_id: 'aks-dev01', environment: 'dev',
  investigation_uid: 'ab81953e-37db-491b-9684-a443aeee0e46', record_uids: ['452d27b3-7d30-416d-8f66-8fe106cb49ae'],
  run_uids: ['2f939cd1-ee94-4626-94fd-ba8da33bc794'], alert_names: ['ImagePullBackOff'], alert_ids: ['ALR-123'],
  context_ids: ['INC001', 'CHG002'], namespaces: ['payments'], denied: true, alerts: 1,
}
const live = {
  live: true, stage: 'resolved', severity: 'warning', investigation_id: 3, cluster_id: 'kind-dev01', environment: 'dev',
  investigation_uid: 'ab81953e-617a-4e91-b077-64c77f384dbd', alert_ids: ['ALR-3001'], recent_recovery: true,
}
const prod = { live: false, severity: 'critical', stage: 'review', environment: 'prod', investigation_uid: '0f312121' }
const ops = { cases: [sample, live, prod], live: true }

test('investigations use independent IDs and search source IDs, short labels and full UUIDs', () => {
  assert.equal(caseId(sample), 'SMP-AB81953E')
  assert.equal(caseId(live), 'LAB-AB81953E')
  for (const query of ['aks-dev01', 'SMP-AB81953E', sample.investigation_uid,
    sample.record_uids[0], briefId(sample.record_uids[0], 'REC'), sample.run_uids[0],
    'INC001', 'CHG002', 'ALR-123 payments', 'registry access denied']) {
    assert.deepEqual(filterCases(ops, { stage: '', query }).rows, [sample])
  }
  assert.equal(caseTitle(sample), 'Registry access denied')
  assert.equal(caseTitle({ ...live, alert_names: sample.alert_names, workload: 'checkout' }), 'Image pull failure on checkout')
})

test('queue defaults to active cases, preserves overview drilldowns and filters scoped counts', () => {
  assert.deepEqual(filterCases(ops, {}).rows, [prod, sample])
  assert.deepEqual(filterCases(ops, { env: 'dev' }).counts, { active: 1, approval: 0, resolved: 1, review: 0, '': 2 })
  assert.deepEqual(filterCases(ops, { stage: 'recovered' }).rows, [live])
  assert.deepEqual(filterCases(ops, { stage: '', store: 'lab' }).rows, [live])
  assert.deepEqual(filterCases(ops, { stage: 'review', level: 'warning' }).rows, [])
})

test('timeline never combines approvals across proposals or treats rechecking as a write', () => {
  const changes = ['pending','approved','executing','verifying','verified'].map((event, i) => ({
    event, change_id: 'first', run_id: 3, actor: event === 'approved' ? 'Local operator' : 'k8s-admin-agent', recorded_at: i,
  }))
  const run = { live: true, subjects: [{ detected_at: '2026-12-29T16:20:32Z' }], versions: [{ run_id: 3 }], changes }
  const labels = () => milestones(run).map(([name]) => name)
  assert.deepEqual(labels(), ['Detected', 'Triaged', 'Proposed', 'Approved', 'Applied', 'Verified'])
  run.changes = [...changes, { ...changes[0], change_id: 'second' }]
  assert.deepEqual(labels(), ['Detected', 'Triaged', 'Proposed'])
  changes[3].actor = 'Local operator'
  run.changes = changes
  assert.ok(!labels().includes('Applied'))
  run.versions.unshift({ run_id: 4 })
  assert.deepEqual(labels(), ['Detected', 'First triage', 'Latest triage'])
  assert.equal(runStage({ status: 'Verified' }), 'triaged')
  assert.equal(runStage({ remediation: { change: { state: 'verified' } } }), 'resolved')
})

test('history headings use the evidence and describe repeated checks without run numbers', () => {
  const finding = { assessment: 'DNS failed.', diagnostic_signals: ['no such host'], alert_ids: ['one'] }
  assert.equal(runHeading(finding), 'Identified a DNS failure')
  assert.equal(runHeading({ ...finding, needs_review: true }), 'Requested human review')
  assert.equal(runHeading(finding, finding), 'Rechecked the earlier finding')
  assert.equal(runSummary(finding, finding), 'Assessment unchanged after checking 1 alert.')
})

test('the supervisor can flag an interrupted rollout for review', () => {
  assert.equal(runStage({ stage: 'review', remediation: { change: { state: 'verifying', interrupted: true } } }), 'review')
})

test('dismissal leaves the active queue without adding a recovery', () => {
  const item = { ...sample, stage: 'dismissed' }
  const snapshot = { ...ops, cases: [item] }
  assert.equal(filterCases(snapshot, {}).rows.length, 0)
  assert.deepEqual(filterCases(snapshot, { stage: '' }).rows, [item])
  assert.deepEqual(filterCases(snapshot, { stage: 'recovered' }).rows, [])
  const review = { run_id: 3, outcome: 'unverified', recorded_at: '2026-12-30T08:00:00Z' }
  const run = { versions: [{ run_id: 3 }], changes: [], reviews: [review] }
  assert.equal(milestones(run).at(-1)[0], 'Unverified')
  review.outcome = 'verified'
  assert.equal(milestones(run).at(-1)[0], 'Verified')
})
