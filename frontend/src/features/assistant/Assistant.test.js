import assert from 'node:assert/strict'
import { after, before, test } from 'node:test'
import { createElement } from 'react'
import { renderToStaticMarkup } from 'react-dom/server'
import { createServer } from 'vite'

let server, Assistant
before(async () => {
  server = await createServer({
    server: { middlewareMode: true, hmr: false, ws: false, watch: null },
    appType: 'custom', optimizeDeps: { noDiscovery: true },
  })
  Assistant = (await server.ssrLoadModule('/src/features/assistant/Assistant.jsx')).Assistant
})
after(() => server.close())

function render(chat = {}) {
  return renderToStaticMarkup(createElement(Assistant, {
    chat: { env: 'all', messages: [], ...chat },
    session: { retry() {} },
  }))
}

const question = { role: 'user', content: 'Why is ImagePullBackOff happening on aks-dev01?' }

test('new chat puts the composer before suggestions and needs no dashboard data or scope picker', () => {
  const html = render()
  assert.match(html, /<h1>What would you like to investigate/)
  assert.match(html, /<textarea.*Suggested questions.*ImagePullBackOff/s)
  assert.doesNotMatch(html, /<select|Reload|All environments|All clusters|Data as of|chat-scope/)
})

test('the answer stays readable while evidence, links and timestamps share one disclosure', () => {
  const reply = {
    role: 'assistant', content: 'Check access. [1]', cluster_id: 'aks-dev01',
    engine: 'openrouter', model: 'test-model', as_of: '2026-12-15T22:00:00',
    suggestions: ['How can we resolve this?'], sources: [{ kind: 'alert', id: 'alert', label: 'ALR-123' }],
    trace: { route: 'alert', records: [], citations: ['alert'], calls: [], question: question.content, duration_ms: 250 },
  }
  const html = render({ cluster_id: reply.cluster_id, messages: [question, reply] })
  const [conversation, panel] = html.split('<details class="answer-trace">')
  assert.match(conversation, /Check access/)
  assert.doesNotMatch(conversation, /ALR-123|Data as of|OpenRouter|Suggested questions/)
  assert.match(panel, /View reasoning and sources.*test-model.*Data as of.*ALR-123.*<\/details>/s)
  assert.match(html, /How can we resolve this/)
  assert.match(html, /class="chat-scope"[^>]*>.*aks-dev01/s)
  assert.doesNotMatch(html, /<select/)
})

test('pending and retry states retain a text-only environment context', () => {
  const chat = { messages: [question], env: 'dev' }
  assert.match(render({ ...chat, loading: true }), /Checking the evidence.*Send message" disabled.*DEV/s)
  assert.match(render({ ...chat, error: 'Unavailable' }), /Unavailable.*Try again.*DEV/s)
})

test('a cross-cluster follow-up shows a short answer with coverage in the trace', () => {
  const result = { role: 'assistant', content: 'No active ImagePullBackOff alerts on other clusters.',
    cluster_id: 'aks-dev01', env: 'all', engine: 'rules', sources: [], report: null,
    trace: { route: 'cluster_comparison', alertname: 'ImagePullBackOff', checked_clusters: ['eks-dev01', 'ocp-dev01'],
      question: 'Is this happening elsewhere?', environment: 'dev', records: [], calls: [], duration_ms: 15 } }
  const [body, trace] = render({ messages: [question, result] }).split('<details class="answer-trace">')
  assert.match(body, /No active ImagePullBackOff/)
  assert.doesNotMatch(body, /Affected workloads|Timeline|Recommended next steps/)
  assert.match(trace, /Cross-cluster alert check.*Firing and acknowledged.*eks-dev01, ocp-dev01/s)
})

test('investigation renders evidence with inline source buttons and preserves the original text for history', () => {
  const reply = {
    role: 'assistant', content: 'Plain history text', cluster_id: 'aks-dev01', env: 'all',
    suggestions: ['How can we resolve this?', 'Have we seen this before?', 'Run fresh triage for ALR-123'],
    sources: [
      { id: 'alert', kind: 'alert', label: 'ImagePullBackOff', records: [
        { alert_id: 'ALR-123', namespace: 'orders', status: 'firing' },
        { alert_id: 'ALR-234', namespace: 'search', status: 'acknowledged' },
      ] },
      { id: 'kb', kind: 'knowledge', label: 'Image pull guide', section: 'Registry access' },
      { id: 'triage', kind: 'triage', label: 'Run 17', triggered_now: true },
    ],
    report: {
      kind: 'investigation', environment: 'dev', title: 'ImagePullBackOff investigation', alerts: 1, triage: 3,
      summary: { text: 'Image pulls denied.', sources: [1] },
      assessment: { text: 'Check the identity.', sources: [1, 2] },
      steps: [{ text: 'Verify pull permissions.', sources: [2] }],
      timeline: [{ at: '2026-12-15T21:05:00', text: 'First reported pull failure', source: 1 }],
    },
  }
  const renderReply = report => render({ messages: [question, { ...reply, report }] })
  const html = renderReply(reply.report)
  assert.match(html, /Development · 2 active alerts/)
  assert.match(html, /Saved fresh triage/)
  assert.doesNotMatch(html, /Saved fresh triage · Run 17/)
  assert.match(html, /Source 2 · Image pull guide/)
  assert.match(html, /Affected workloads.*orders.*ALR-123.*firing.*search.*acknowledged/s)
  assert.match(html, /Timeline.*21:05.*First reported pull failure.*Verify pull permissions/s)
  assert.match(html, /Show recovery steps.*View similar incidents.*Run fresh triage/s)
  assert.doesNotMatch(html, /Plain history text/)
  const recovery = renderReply({ ...reply.report, kind: 'recovery', example: 'kubectl get events --namespace orders' })
  assert.match(recovery, /Recovery and verification.*Not executed.*<code>kubectl get events/s)
  assert.doesNotMatch(recovery, /Affected workloads|First reported pull failure/)
})

test('record replies show fleet totals, sortable alerts and saved run context', async () => {
  const { sortedRows } = await server.ssrLoadModule('/src/features/assistant/RecordAnswer.jsx')
  const renderReport = report => render({ messages: [{ role: 'assistant', env: 'all', report }] })
  const rows = [
    { cluster_id: 'aks-dev01', alert_id: 'ALR-2', severity: 'warning', status: 'acknowledged', alertname: 'ImagePullBackOff' },
    { cluster_id: 'aks-dev02', alert_id: 'ALR-1', severity: 'critical', status: 'firing', alertname: 'DiskPressure' },
  ]
  assert.deepEqual(sortedRows(rows, 'severity', false).map(r => r.alert_id), ['ALR-1', 'ALR-2'])
  assert.deepEqual(sortedRows(rows, 'cluster_id', true).map(r => r.alert_id), ['ALR-1', 'ALR-2'])
  assert.equal(rows[0].alert_id, 'ALR-2')
  assert.match(renderReport({ kind: 'alert', totals: { firing: 1, acknowledged: 1 }, rows }), /Active alerts.*Acknowledged.*ALR-2.*ALR-1/s)
  assert.match(renderReport({ kind: 'cluster', totals: { healthy: 1 }, rows: [{ cluster_id: 'a' }] }), /Cluster health.*Healthy.*Unhealthy/s)
  assert.match(renderReport({ kind: 'history', count: 6, label: 'ALR-2', runs: [
    { id: 72, at: '2026-12-15T21:05:00', trigger: 'on_demand', version: 2, assessment: 'Review access.' },
  ] }), /Triage history.*6 saved runs.*Triage completed.*on demand.*Review access/s)
})
