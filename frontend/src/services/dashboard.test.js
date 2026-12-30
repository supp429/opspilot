import assert from 'node:assert/strict'
import test from 'node:test'
import { createDashboardLoader } from './dashboard.js'

function harness() {
  const calls = []
  const states = []
  const api = Object.fromEntries(['overview', 'alerts', 'incidents', 'triage', 'runTriage'].map((method) => [
    method, (env, signal) => new Promise((resolve, reject) => {
      calls.push({ method, env, signal, resolve, reject })
    }),
  ]))
  const loader = createDashboardLoader(api, (state) => states.push(state))
  const finish = (requests, label) => requests.forEach((call) => call.resolve(`${label}:${call.method}`))
  return { calls, states, loader, finish }
}

test('a slow previous environment cannot overwrite the selected environment', async () => {
  const { calls, states, loader, finish } = harness()
  const prod = loader.load('prod')
  const previous = calls.slice()
  const dev = loader.load('dev')
  assert.ok(previous.every((call) => call.signal.aborted))
  assert.equal(states.at(-1).data, null)
  finish(calls.slice(4), 'dev')
  await dev
  const selected = states.at(-1)
  finish(previous, 'prod')
  await prod
  assert.strictEqual(states.at(-1), selected)
  assert.equal(selected.env, 'dev')
  assert.equal(selected.data.overview, 'dev:overview')
  assert.equal(selected.data.triage, 'dev:triage')
  assert.equal(selected.loading, false)
})

test('a late triage run cannot change a newly selected environment or its loading state', async () => {
  const { calls, states, loader, finish } = harness()
  const prod = loader.load('prod', { runTriage: true })
  assert.equal(calls.at(-1).method, 'runTriage')
  assert.equal(states.at(-1).runningTriage, true)
  const dev = loader.load('dev')
  const pending = states.at(-1)
  finish(calls.slice(0, 4), 'old')
  await prod
  assert.strictEqual(states.at(-1), pending)
  assert.equal(pending.env, 'dev')
  assert.equal(pending.loading, true)
  assert.equal(pending.runningTriage, false)
  finish(calls.slice(4), 'dev')
  await dev
})

test('rerunning triage replaces an older reload and refreshes all dashboard data', async () => {
  const { calls, states, loader, finish } = harness()
  const reload = loader.load('prod')
  const rerun = loader.load('prod', { runTriage: true })
  assert.deepEqual(calls.slice(4).map((call) => call.method), ['overview', 'alerts', 'incidents', 'runTriage'])
  finish(calls.slice(4), 'new')
  await rerun
  const latest = states.at(-1)
  finish(calls.slice(0, 4), 'old')
  await reload
  assert.strictEqual(states.at(-1), latest)
  assert.deepEqual(latest.data, {
    overview: 'new:overview', alerts: 'new:alerts', incidents: 'new:incidents', triage: 'new:runTriage',
  })
})

test('errors from an obsolete request do not affect the current request', async () => {
  const { calls, states, loader, finish } = harness()
  const prod = loader.load('prod')
  const dev = loader.load('dev')
  const pending = states.at(-1)
  calls[0].reject(new Error('Old environment failed'))
  await prod
  assert.strictEqual(states.at(-1), pending)
  finish(calls.slice(4), 'dev')
  await dev
  assert.equal(states.at(-1).error, null)
})

test('failure clears loading, cancels sibling requests, and allows a retry', async () => {
  const { calls, states, loader, finish } = harness()
  const failed = loader.load('prod')
  calls[3].reject(new Error('Data changed during triage. Reload CSVs and try again.'))
  await failed
  assert.ok(calls.every((call) => call.signal.aborted))
  assert.equal(states.at(-1).loading, false)
  assert.equal(states.at(-1).data, null)
  assert.match(states.at(-1).error, /Data changed/)
  const retry = loader.load('prod')
  assert.equal(states.at(-1).error, null)
  finish(calls.slice(4), 'retry')
  await retry
  assert.equal(states.at(-1).data.overview, 'retry:overview')
})

test('cancelling on unmount prevents subsequent state updates', async () => {
  const { calls, states, loader, finish } = harness()
  const pending = loader.load('test')
  loader.cancel()
  assert.ok(calls.every((call) => call.signal.aborted))
  const count = states.length
  finish(calls, 'test')
  await pending
  assert.equal(states.length, count)
})

test('a new load hides the previous successful result while refreshing', async () => {
  const { calls, states, loader, finish } = harness()
  const first = loader.load('all')
  finish(calls, 'first')
  await first
  assert.ok(states.at(-1).data)
  const refresh = loader.load('all')
  assert.equal(states.at(-1).data, null)
  assert.equal(states.at(-1).loading, true)
  finish(calls.slice(4), 'updated')
  await refresh
  assert.equal(states.at(-1).data.alerts, 'updated:alerts')
})

test('mixed fleet keeps independent clocks, sample rows, live records and ranked findings', async () => {
  const { combineFleet } = await import('./fleet.js')
  const sample = {
    overview: { as_of: 'sample', kpis: { clusters: 1, firing_alerts: 4, critical_alerts: 2 }, clusters: [{ cluster_id: 'aks-dev01' }] },
    alerts: [{ record_id: 1, cluster_id: 'aks-dev01' }], triage: { alerts_considered: 4, findings: [{ run_id: 6, score: 3 }] },
  }
  const live = {
    overview: { as_of: 'live', lab: { stale: false }, clusters: [{ cluster_id: 'kind-dev01', status: 'unknown', firing_alerts: 1, critical_alerts: 0 }] },
    alerts: [{ record_id: 1, cluster_id: 'kind-dev01' }], triage: { alerts_considered: 1, findings: [{ run_id: 6, score: 4 }] },
  }
  const data = combineFleet(sample, live)
  assert.equal(data.overview.kpis.clusters, 2)
  assert.equal(data.overview.kpis.unknown, 1)
  assert.equal(data.overview.kpis.firing_alerts, 5)
  assert.equal(data.overview.as_of, 'sample')
  assert.equal(data.alerts[0].live_as_of, 'live')
  assert.equal(data.triage.findings[0].live_as_of, 'live')
  assert.equal(data.triage.findings.length, 2)
  assert.equal(sample.overview.kpis.clusters, 1)
  assert.equal(combineFleet(sample, { error: 'offline' }).overview, sample.overview)
})
