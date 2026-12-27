import assert from 'node:assert/strict'
import test from 'node:test'
import { createAssistantSession } from './session.js'

function harness() {
  const calls = [], states = []
  const session = createAssistantSession({ askAssistant: (payload, signal) => new Promise((resolve, reject) => calls.push({ payload, signal, resolve, reject })) }, (state) => states.push(state))
  const reply = (scope = {}) => ({ answer: 'Sample answer', engine: 'rules', env: 'prod', cluster_id: 'ocp-prod01', sources: [], suggestions: [], ...scope })
  return { calls, states, session, reply }
}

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
