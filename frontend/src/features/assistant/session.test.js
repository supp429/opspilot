import assert from 'node:assert/strict'
import test from 'node:test'
import { createAssistantSession } from './session.js'

function harness() {
  const calls = [], states = []
  const session = createAssistantSession({ askAssistant: (payload, signal) => new Promise((resolve, reject) => calls.push({ payload, signal, resolve, reject })) }, (state) => states.push(state))
  const reply = (scope = {}) => ({ answer: 'Sample answer', engine: 'rules', env: 'prod', cluster_id: 'ocp-prod01', sources: [], suggestions: [], ...scope })
  return { calls, states, session, reply }
}

test('sessions start and reset over LAN HTTP without crypto.randomUUID', t => {
  Object.defineProperty(crypto, 'randomUUID', { value: undefined, configurable: true })
  t.after(() => { delete crypto.randomUUID })
  const { session } = harness()
  const first = session.state.id
  assert.match(first, /^[a-f0-9]{32}$/)
  session.reset('all')
  assert.notEqual(session.state.id, first)
})

test('environment changes abort old chat and ignore late answers', async () => {
  const { calls, session, reply } = harness()
  const pending = session.send('Health for ocp-prod01')
  session.reset('dev')
  assert.equal(calls[0].signal.aborted, true)
  calls[0].resolve(reply())
  await pending
  assert.equal(session.state.env, 'dev')
  assert.equal(session.state.loading, false)
  assert.deepEqual(session.state.messages, [])
})

test('followups send history and the cluster returned by the assistant', async () => {
  const { calls, session, reply } = harness()
  const first = session.send('Health for ocp-prod01')
  const trace = { question: 'Health for ocp-prod01', records: [{ id: 'sample' }] }
  calls[0].resolve(reply({ trace }))
  await first
  assert.deepEqual(session.state.messages[1].trace, trace)
  const second = session.send('Show related incidents')
  assert.equal(calls[1].payload.cluster_id, 'ocp-prod01')
  assert.deepEqual(calls[1].payload.history.map((m) => m.role), ['user', 'assistant'])
  assert.deepEqual(calls[1].payload.history[1], { role: 'assistant', content: 'Sample answer' })
  calls[1].resolve(reply())
  await second
  assert.equal(session.state.messages.length, 4)
})

test('an environment requested in fleet chat scopes subsequent followups', async () => {
  const { calls, session, reply } = harness()
  session.reset('all')
  const first = session.send('Show test cluster health')
  calls[0].resolve(reply({ env: 'test', cluster_id: null }))
  await first
  const next = session.send('Show related incidents')
  assert.equal(calls[1].payload.env, 'test')
  calls[1].resolve(reply({ env: 'test', cluster_id: null }))
  await next
  assert.equal(session.state.env, 'test')
})

test('cluster switches clear conversation and stale errors cannot replace new scope', async () => {
  const { calls, session } = harness()
  const pending = session.send('Health')
  session.reset('prod', 'aks-prod01')
  calls[0].reject(new Error('Old error'))
  await pending
  assert.equal(session.state.error, null)
  assert.equal(session.state.cluster_id, 'aks-prod01')
  assert.deepEqual(session.state.messages, [])
})

test('retry preserves the question without duplicating it in history', async () => {
  const { calls, session, reply } = harness()
  const failed = session.send('Health')
  calls[0].reject(new Error('Unavailable'))
  await failed
  assert.equal(session.state.error, 'Unavailable')
  const retry = session.retry()
  assert.equal(calls[1].payload.message, 'Health')
  assert.deepEqual(calls[1].payload.history, [])
  calls[1].resolve(reply())
  await retry
  assert.equal(session.state.messages.length, 2)
  assert.equal(session.state.error, null)
})

test('empty and duplicate pending messages are ignored; disposal prevents updates', async () => {
  const { calls, session, states, reply } = harness()
  await session.send('  ')
  assert.equal(calls.length, 0)
  const pending = session.send('Health')
  await session.send('Another query')
  assert.equal(calls.length, 1)
  session.cancel()
  const count = states.length
  calls[0].resolve(reply())
  await pending
  assert.equal(states.length, count)
})

test('resuming a pinned chat cancels an older request and sends only ten plain messages', async () => {
  const { session, calls, reply } = harness()
  const pending = session.send('Previous thread')
  const context = { id: 'ALR-1', runId: 99 }
  const messages = Array.from({ length: 14 }, (_, i) => ({
    role: i % 2 ? 'assistant' : 'user', content: String(i), trace: { private: 'session' },
  }))
  session.resume({ id: 'stored', env: 'dev', cluster_id: 'aks-dev01', context, messages })
  calls[0].resolve(reply())
  await pending
  assert.equal(calls[0].signal.aborted, true)
  const next = session.send('What caused it?')
  assert.equal(calls[1].payload.focus_id, context.id)
  assert.equal(calls[1].payload.focus_run_id, 99)
  assert.equal(calls[1].payload.history.length, 10)
  assert.deepEqual(calls[1].payload.history[0], { role: 'user', content: '4' })
  calls[1].resolve(reply({ env: 'dev', cluster_id: 'aks-dev01' }))
  await next
  assert.equal(session.state.context, context)
  session.reset('all')
  assert.equal(session.state.context, null)
})

test('only a fresh response advances investigation context, never a saved comparison or resumed chat', async () => {
  const { session, calls, reply } = harness()
  const cluster = 'aks-dev01'
  const source = { kind: 'triage', cluster_id: cluster, run_id: 8, triggered_now: true }
  session.reset('all', cluster, { id: 'ALR-1', cluster, runId: 7 })
  const first = session.send('Run fresh triage')
  assert.equal(calls[0].payload.focus_run_id, 7)
  calls[0].resolve(reply({ cluster_id: cluster, sources: [source] }))
  await first
  assert.deepEqual(session.state.freshAssessment, { cluster, from: 7, to: 8 })
  const saved = session.state
  const next = session.send('Compare the last two assessments')
  assert.equal(calls[1].payload.focus_run_id, 8)
  calls[1].resolve(reply({ cluster_id: cluster, sources: [{ ...source, run_id: 7, triggered_now: false }] }))
  await next
  assert.equal(session.state.context.runId, 8)
  assert.equal(session.state.freshAssessment, null)
  session.reset('all')
  session.resume(saved)
  assert.equal(session.state.context.runId, 8)
  assert.equal(session.state.freshAssessment, null)
})

test('browser history keeps reports and citations without saving traces or provider fields', async () => {
  const { recentChats } = await import('./history.js')
  const messages = Array.from({ length: 44 }, (_, i) => ({
    role: 'assistant', content: String(i), report: { kind: 'history' }, sources: [{ id: 'ALR-1' }],
    env: 'dev', cluster_id: 'aks-dev01', model: 'sensitive', retrieval: 'bm25',
    trace: { records: ['sensitive'] }, provider: 'sensitive',
  }))
  let chats = []
  for (let i = 0; i < 30; i++) chats = recentChats(chats, { id: String(i), env: 'all', messages })
  assert.equal(chats.length, 25)
  assert.equal(chats[0].messages.length, 40)
  assert.equal(chats[0].messages[0].content, '4')
  assert.equal(chats[0].messages[0].sources[0].id, 'ALR-1')
  assert.equal(chats[0].messages[0].report.kind, 'history')
  assert.equal(chats[0].messages[0].env, 'dev')
  assert.equal(chats[0].messages[0].cluster_id, 'aks-dev01')
  assert.ok(chats[0].messages[0].numbered && chats[0].messages[0].hasSummary)
  assert.doesNotMatch(JSON.stringify(chats), /sensitive|trace|provider/)
})

test('switching between live and sample targets drops earlier messages and matching numeric run IDs', async () => {
  const { session, calls, reply } = harness()
  session.reset('all', 'aks-dev01', { runId: 6, id: 'ALR-99' })
  let pending = session.send('Explain this')
  calls[0].resolve(reply({ env:'all', cluster_id:'aks-dev01' }))
  await pending
  pending = session.send('Check kind-dev01')
  assert.equal(calls[1].payload.cluster_id, 'kind-dev01')
  assert.deepEqual(calls[1].payload.history, [])
  assert.equal(calls[1].payload.focus_run_id, undefined)
  calls[1].resolve(reply({ env: 'all', cluster_id: 'kind-dev01' }))
  await pending
  pending = session.send('Check aks-dev01')
  assert.deepEqual(calls[2].payload.history, [])
  assert.equal(calls[2].payload.cluster_id, null)
  calls[2].resolve(reply({ env: 'all', cluster_id: 'aks-dev01' }))
  await pending
})
