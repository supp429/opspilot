import test from 'node:test'
import assert from 'node:assert/strict'
import { createElement } from 'react'
import { renderToStaticMarkup } from 'react-dom/server'
import { createServer } from 'vite'
import { usageSummary, duration } from './trace-metrics.js'

test('usage totals include embeddings without presenting missing prices as zero', () => {
  const embedding = { total_tokens: 28, cost_usd: 0.00000056 }
  const answer = { total_tokens: 1522, cost_usd: 0.00196275 }
  assert.equal(usageSummary([embedding, answer]), '1,550 tokens · $0.00196331')
  assert.equal(usageSummary([embedding, {}]), '28 tokens (partial) · $0.00000056 (partial)')
  assert.equal(usageSummary([{ total_tokens: 25 }]), '25 tokens · Cost unavailable')
  assert.equal(usageSummary([{ total_tokens: 25, cost_usd: 0 }]), '25 tokens · $0.00')
  assert.equal(usageSummary([]), 'No model calls')
  assert.equal(duration(150), '150 ms')
  assert.equal(duration(2362), '2.36 s')
})

test('the trace separates search order, supplied passages and final citations', async t => {
  const server = await createServer({
    server: { middlewareMode: true, hmr: false, ws: false, watch: null },
    appType: 'custom', optimizeDeps: { noDiscovery: true },
  })
  t.after(() => server.close())
  const { AnswerTrace } = await server.ssrLoadModule('/src/features/assistant/AnswerTrace.jsx')
  const render = message => renderToStaticMarkup(createElement(AnswerTrace, { message }))
  const trace = {
    question: 'How can we resolve this?', route: 'guidance', duration_ms: 2850,
    records: [{ id: 'alert', label: 'ImagePullBackOff', records: [
      { alert_id: 'ALR-123', namespace: 'orders', status: 'firing', fired_at: '2026-12-15T21:00:00', summary: 'unauthorized' },
    ] }],
    search: {
      mode: 'hybrid', query: 'ImagePullBackOff unauthorized recovery', environment: 'dev', platform: 'aks',
      filters: { platform: ['all', 'aks'], environment: ['all', 'dev'], alert_name: ['all', 'ImagePullBackOff'], category: ['access'] },
      preferred_section: 'recovery',
      categories: ['access'], ranking: [
        { id: 'a', section: 'Authentication', rank: 1, rrf: 0.03278, bm25: { rank: 1, score: 4.4 }, semantic: { rank: 1, score: 0.9 } },
        { id: 'b', section: 'Recovery', rank: 2, rrf: 0.01612, semantic: { rank: 2, score: 0.7 } },
      ],
    },
    passages: [
      { id: 'b', section: 'Recovery', excerpt: 'Check a new image pull.' },
      { id: 'a', section: 'Authentication', excerpt: 'Verify registry access.' },
    ],
    citations: ['alert', 'b'],
    calls: [{ purpose: 'answer', provider: 'openrouter', model: 'test-model', success: true, duration_ms: 1305 }],
  }
  const html = render({ trace, model: 'test-model', engine: 'openrouter', cluster_id: 'aks-dev01' })
  assert.match(html, /View reasoning and sources/)
  assert.match(html, /ALR-123/)
  assert.match(html, /Search scope.*platform: global or aks.*environment: global or dev.*alert name: global or ImagePullBackOff.*category: access/)
  assert.match(html, /Ranking preference · recovery/)
  assert.match(html, /0\.032780/)
  assert.match(html, /Passages supplied to the model.*Recovery.*Cited \[2\].*Search rank #2.*Check a new image pull.*Uncited.*Verify registry access/s)
  assert.match(html, /Cost unavailable/)
  const fallback = render({ engine: 'rules', trace: { ...trace, search: null, passages: [], calls: [], fallback: true } })
  assert.doesNotMatch(fallback, /Knowledge search|Model usage|supplied to the model/)
  assert.match(fallback, /used local evidence/)
  assert.equal(render({}), '')
})
