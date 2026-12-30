import test from 'node:test'
import assert from 'node:assert/strict'
import { duration, operations, outcomes, selectCases } from './operations.js'

const lab = { live: true, cases: [
  { investigation_id: 2, run_id: 6, environment: 'dev', stage: 'resolved', recent: true, recent_recovery: true,
    detected_at: '2026-12-29T17:00:00Z', first_run_at: '2026-12-29T17:00:03Z', verified_at: '2026-12-29T17:05:00Z' },
  { investigation_id: 3, run_id: 7, environment: 'dev', stage: 'approval', recent: true,
    detected_at: '2026-12-29T18:00:00Z', first_run_at: '2026-12-29T18:00:05Z' },
] }
const sample = { live: false, cases: [
  { investigation_id: 2, run_id: 6, environment: 'prod', stage: 'triaged', recent: true },
] }

test('matching IDs in different stores stay distinct and approval counts are scoped', () => {
  const ops = operations([sample, lab])
  assert.equal(ops.cases.length, 3)
  assert.equal(ops.counts.triaged, 1)
  assert.equal(ops.counts.approval, 1)
  assert.equal(ops.counts.resolved, 1)
  assert.equal(selectCases(ops, 'approval', 'prod').length, 0)
  assert.equal(selectCases(ops, 'approval', 'dev')[0].run_id, 7)
  assert.equal(selectCases(ops, 'recent').length, 2)
  assert.equal(selectCases(ops, 'recovered').length, 1)
})

test('only observed live intervals contribute to recovery and triage times', () => {
  assert.deepEqual(outcomes(operations([sample, lab])), { triaged: 2, recovered: 1, triageTime: 4000, recoveryTime: 300000 })
  assert.equal(outcomes(operations([sample])).triageTime, null)
  assert.equal(duration(null), '—')
  assert.equal(duration(3400), '3s')
  assert.equal(duration(300400), '5m 0s')
  assert.equal(duration(7200000), '2h 0m')
})
