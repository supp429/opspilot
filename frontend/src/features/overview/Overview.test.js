import assert from 'node:assert/strict'
import { after, before, test } from 'node:test'
import { createElement } from 'react'
import { renderToStaticMarkup } from 'react-dom/server'
import { createServer } from 'vite'
import { findingQuestion } from '../triage/question.js'

let server, Overview, Triage
before(async () => {
  server = await createServer({
    server: { middlewareMode: true, hmr: false, ws: false, watch: null },
    appType: 'custom', optimizeDeps: { noDiscovery: true },
  })
  Overview = (await server.ssrLoadModule('/src/features/overview/Overview.jsx')).Overview
  Triage = (await server.ssrLoadModule('/src/features/triage/Triage.jsx')).Triage
})
after(() => server.close())

test('knowledge filters keep global guidance and exclude incompatible cases', async () => {
  const { scopedPassages } = await server.ssrLoadModule('/src/features/knowledge/Knowledge.jsx')
  const guide = { kind: 'runbook', title: 'Registry', excerpt: 'Denied', platform: 'all', environment: 'all' }
  const incident = { ...guide, kind: 'case', platform: 'aks', environment: 'dev' }
  const items = [guide, incident, { ...incident, environment: 'prod' }, { ...incident, platform: 'ocp' }]
  const filters = { search: 'DENIED registry', platform: 'aks', environment: 'dev' }
  assert.deepEqual(scopedPassages(items, filters), [guide, incident])
  assert.deepEqual(scopedPassages(items, { ...filters, kind: 'case' }), [incident])
  assert.deepEqual(scopedPassages(items, { ...filters, search: 'unrelated' }), [])
})

const cluster = (cluster_id, environment, status, critical_alerts = 0) => ({
  cluster_id, environment, status, critical_alerts, firing_alerts: critical_alerts,
  node_count: 4, nodes_not_ready: 0, degraded_operators: 0,
})
const clusters = [
  cluster('aks-dev01', 'dev', 'healthy'),
  cluster('aks-prod01', 'prod', 'degraded'),
  cluster('eks-prod01', 'prod', 'critical', 1),
  cluster('ocp-prod01', 'prod', 'critical', 3),
  cluster('gke-test01', 'test', 'healthy'),
]
const overview = { clusters, kpis: { clusters: 5, healthy: 2, critical: 2, degraded: 1 } }
const first = {
  id: 'f1', title: 'Node loss', severity: 'critical', environment: 'prod', cluster_id: 'ocp-prod01',
  alert_ids: ['ALR-100'], alert_names: ['NodeNotReady'], engine: 'rules', confidence: 'medium',
  first_fired: '2026-12-15T21:00:00', steps: [], incident_numbers: [], related_changes: [],
}
const second = {
  ...first, id: 'f2', title: 'Image pulls failing', alert_ids: ['ALR-200'], alert_names: ['ImagePullBackOff'],
  engine: 'openrouter', model: 'sample-model',
}
const triage = { findings: [first, second], as_of: '2026-12-15T22:00:00' }

function render(props = {}) {
  return renderToStaticMarkup(createElement(Overview, {
    overview, incidents: [], triage, attention: { env: 'all', id: null }, ...props,
  }))
}

test('the fleet and the three expanded cluster groups stay independent of attention', () => {
  const html = render({ attention: { env: 'dev', id: null } })
  assert.match(html, /5 clusters: 2 healthy, 3 unhealthy/)
  assert.match(html, /Prod · 2 critical, 1 degraded, 0 healthy/)
  assert.match(html, /No findings need attention/)
  assert.equal((html.match(/<details [^>]*open=""/g) ?? []).length, 3)
  assert.equal((html.match(/Ask about [a-z]+-(prod|dev|test)/g) ?? []).length, clusters.length)
  assert.match(html, /Production clusters.*ocp-prod01.*eks-prod01.*aks-prod01.*Test clusters.*gke-test01.*Development clusters.*aks-dev01/s)
  assert.doesNotMatch(html, /Cluster environment|Investigate<|Image pulls failing/)
  assert.equal(clusters[0].cluster_id, 'aks-dev01')
})

test('empty environments and an empty fleet are valid', () => {
  const html = render({ overview: { kpis: { clusters: 0, healthy: 0, critical: 0, degraded: 0 }, clusters: [] }, triage: { findings: [] } })
  assert.equal(html.split('No clusters in this environment').length - 1, 3)
  assert.match(html, /No open incidents/)
  assert.match(html, /No simulated cluster matches/)
  assert.doesNotMatch(html, /NaN|Infinity/)
})

test('the chosen finding stays distinct from other findings on the same cluster', () => {
  const html = render({ attention: { env: 'prod', id: second.id } })
  assert.match(html, /Image pulls failing.*Investigate/s)
  assert.doesNotMatch(html, /Node loss|sample-model|OpenRouter/)
  const details = id => renderToStaticMarkup(createElement(Triage, { triage, cluster: second.cluster_id, findingId: id }))
  assert.match(details(second.id), /Image pulls failing.*Analysis and sources.*OpenRouter.*sample-model.*ALR-200/s)
  assert.doesNotMatch(details(second.id), /Node loss|ALR-100/)
  assert.match(details('stale'), /no longer in the current results/)
  assert.match(findingQuestion(first), /triage.*ALR-100 on ocp-prod01/)
  assert.match(findingQuestion(second), /ImagePullBackOff.*ALR-200 on ocp-prod01/)
})

test('incident priority and ownership remain visible alongside distinct simulated CVE assessments', () => {
  const advisory = { advisory_id: 'CVE-2025-1974', title: 'Admission controller', severity: 'critical',
    feed_updated_at: '2026-12-16T22:57:30Z', source_url: 'https://github.com/kubernetes/kubernetes/issues/131009' }
  const html = render({
    incidents: [
      { incident_number: 'INC222', priority: 2, assignment_group: 'Platform SRE', cluster_id: 'ocp-prod01' },
      { incident_number: 'INC111', priority: 1, assignment_group: '', cluster_id: 'aks-prod01' },
    ],
    overview: { ...overview, vulnerabilities: [
      { ...advisory, record_id: 11, cluster_id: 'aks-dev01', triage_status: 'Needs triage' },
      { ...advisory, record_id: 12, cluster_id: 'ocp-prod01', triage_status: 'Investigating' },
    ] },
  })
  assert.match(html, /INC111.*Unassigned.*INC222.*Platform SRE/s)
  assert.equal(html.split('class="cve-item"').length - 1, 1)
  assert.match(html, /simulated.*Exposure is unverified.*2 matches · 1 awaiting triage/s)
  assert.match(html, /History for CVE-2025-1974 on aks-dev01.*Investigating.*History for CVE-2025-1974 on ocp-prod01/s)
  assert.ok(html.includes(advisory.source_url))
})
