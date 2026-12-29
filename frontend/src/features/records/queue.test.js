import assert from 'node:assert/strict'
import test from 'node:test'
import { defaultQueue, matchesFinding, queueRows } from './queue.js'

const rows = Array.from({ length: 18 }, (_, i) => ({
  alert_id: 'ALR-' + i, environment: i < 12 ? 'dev' : 'prod', cluster_id: i < 12 ? 'aks-dev01' : 'aks-prod01',
  namespace: i % 2 ? 'orders' : 'payments', status: i === 2 ? 'acknowledged' : 'firing',
  alertname: i === 0 ? 'ImagePullBackOff' : 'NodeMemory', severity: i % 3 ? 'warning' : 'critical',
  fired_at: new Date(i * 60000).toISOString(),
}))
const grouped = new Set(['ALR-0','ALR-2','ALR-3'])
const filter = patch => queueRows(rows, { ...defaultQueue(true), ...patch }, grouped)

test('coverage excludes acknowledged alerts and combines with text, severity and scope', () => {
  assert.equal(filter({ coverage: 'outside' }).total, 15)
  assert.equal(filter({ coverage: 'grouped' }).total, 2)
  const result = filter({ search: 'node orders', env: 'dev', level: 'critical', cluster: 'aks-dev01' })
  assert.deepEqual(result.visible.map(r => r.alert_id), ['ALR-9','ALR-3'])
  assert.equal(filter({ search: 'imagepullbackoff ALR-0' }).total, 1)
  assert.equal(filter({ status: 'acknowledged' }).visible[0].alert_id, 'ALR-2')
})

test('page bounds and sorting leave original rows intact', () => {
  assert.equal(filter({ page: 50 }).page, 2)
  assert.equal(filter({ page: 50 }).visible.length, 8)
  assert.equal(filter({ sort: 'level', desc: false }).visible[0].severity, 'critical')
  assert.equal(filter({ sort: 'id', desc: false, page: 2 }).visible[0].alert_id, 'ALR-10')
  assert.equal(filter({ search: 'missing' }).visible.length, 0)
  assert.equal(rows[0].alert_id, 'ALR-0')
})

test('incident priority and finding references are scoped to the exact record and cluster', () => {
  const incident = { incident_number: 'INC123', cluster_id: 'aks-dev01', priority: 2, assignment_group: 'Platform SRE' }
  const records = [incident, { ...incident, priority: 1, incident_number: 'INC456' }]
  assert.equal(queueRows(records, { ...defaultQueue(false), search: 'sre' }, grouped).visible[0].priority, 1)
  const f = { cluster_id: 'aks-dev01', incident_numbers: ['INC123'], alert_ids: ['ALR-3'] }
  assert.ok(matchesFinding(incident, f))
  assert.ok(matchesFinding(rows[3], f))
  assert.ok(!matchesFinding(records[1], f))
  assert.ok(!matchesFinding({ ...incident, cluster_id: 'aks-prod01' }, f))
})
