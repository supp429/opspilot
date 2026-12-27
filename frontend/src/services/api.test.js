import assert from 'node:assert/strict'
import test from 'node:test'
import { api } from './api.js'

test('assistant posts bounded conversation scope and cancellation signal as JSON', async (t) => {
  const payload = { env: 'prod', cluster_id: 'ocp-prod01', message: 'Health?', history: [] }
  const { signal } = new AbortController()
  t.mock.method(globalThis, 'fetch', async (url, options) => {
    assert.equal(url, '/api/assistant')
    assert.equal(options.method, 'POST')
    assert.equal(options.headers['Content-Type'], 'application/json')
    assert.equal(options.signal, signal)
    assert.deepEqual(JSON.parse(options.body), payload)
    return new Response('{}', { status: 200 })
  })
  await api.askAssistant(payload, signal)
})

test('API requests forward cancellation signals, including POST triage runs', async (t) => {
  const calls = []
  t.mock.method(globalThis, 'fetch', async (url, options) => {
    calls.push({ url, options })
    return new Response('{}', { status: 200 })
  })
  const { signal } = new AbortController()
  for (const method of ['overview', 'alerts', 'incidents', 'triage', 'runTriage']) {
    await api[method]('dev', signal)
  }
  assert.ok(calls.every((call) => call.options.signal === signal))
  assert.equal(calls.at(-1).options.method, 'POST')
  assert.equal(calls.at(-1).url, '/api/triage/run?env=dev')
})

test('API errors preserve actionable backend messages', async (t) => {
  t.mock.method(globalThis, 'fetch', async () => new Response(
    JSON.stringify({ detail: 'Data changed during triage. Reload CSVs and try again.' }), { status: 409 },
  ))
  await assert.rejects(api.triage('prod'), /Data changed during triage/)
})

test('non-JSON errors still report the failed request', async (t) => {
  t.mock.method(globalThis, 'fetch', async () => new Response('Unavailable', { status: 503 }))
  await assert.rejects(api.overview('prod'), /503 \/api\/overview\?env=prod/)
})

test('history requests retain record scope and can be cancelled', async (t) => {
  const { signal } = new AbortController()
  t.mock.method(globalThis, 'fetch', async (url, options) => {
    assert.equal(url, '/api/records/9/history?env=dev')
    assert.equal(options.signal, signal)
    return new Response('{"runs":[]}')
  })
  assert.deepEqual(await api.recordHistory(9, 'dev', signal), { runs: [] })
})
