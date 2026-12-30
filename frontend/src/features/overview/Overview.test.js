import assert from 'node:assert/strict'
import { after, before, test } from 'node:test'
import { createElement } from 'react'
import { renderToStaticMarkup } from 'react-dom/server'
import { createServer } from 'vite'
import { findingQuestion, focusAlert } from '../triage/question.js'
import { knowledgeSummary } from '../knowledge/summary.js'

let server, Overview, Triage, Clusters, Vulnerabilities
before(async () => {
  server = await createServer({
    server: { middlewareMode: true, hmr: false, ws: false, watch: null },
    appType: 'custom', optimizeDeps: { noDiscovery: true },
  })
  Overview = (await server.ssrLoadModule('/src/features/overview/Overview.jsx')).Overview
  Clusters = (await server.ssrLoadModule('/src/features/overview/Clusters.jsx')).Clusters
  Vulnerabilities = (await server.ssrLoadModule('/src/features/overview/Vulnerabilities.jsx')).Vulnerabilities
  Triage = (await server.ssrLoadModule('/src/features/triage/Triage.jsx')).Triage
})
after(() => server.close())

test('the top bar shows the tenant, local profile and theme control before data loads', async () => {
  const { default: App } = await server.ssrLoadModule('/src/App.jsx')
  const previous = globalThis.document
  try {
    for (const theme of ['dark', 'light']) {
      globalThis.document = { documentElement: { dataset: { theme } } }
      const html = renderToStaticMarkup(createElement(App))
      const header = html.match(/<header class="d-topbar">.*?<\/header>/s)[0]
      assert.match(header, /OpsPilot Inc.*profile-icon.*Satheesh U/s)
      assert.ok(header.includes(theme === 'dark' ? 'Switch to light mode' : 'Switch to dark mode'))
      assert.doesNotMatch(header, /Sample workspace|Sample \+ live|Live scan|Sample as of/)
    }
  } finally {
    if (previous) globalThis.document = previous
    else delete globalThis.document
  }
})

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

const guide = { document: 'pull.md', kind: 'runbook', category: 'manifest', platform: 'all', environment: 'all',
  title: 'Image pulls', component: 'container_registry', section: 'Check image', chunk_id: 'a', indexed: true, embedded: true }
const passages = [
  guide,
  { ...guide, section: 'Fix tag', chunk_id: 'b', embedded: false },
  { ...guide, document: 'case.md', kind: 'case', category: 'dns', title: 'Registry DNS', section: 'Recovery',
    chunk_id: 'c', indexed: false, embedded: false },
]
function knowledgeResource(rows = passages, storage = 'postgres', obsolete = 0) {
  const data = { passages: rows, storage, obsolete }
  return { data: { ...data, summary: knowledgeSummary(data) } }
}

test('knowledge counts distinct files by category and tracks index coverage by passage', async () => {
  const { scopedPassages } = await server.ssrLoadModule('/src/features/knowledge/Knowledge.jsx')
  const { summary } = knowledgeResource(passages, 'postgres', 2).data
  assert.deepEqual(summary, {
    documents: 2, runbooks: 1, cases: 1, passages: 3,
    categories: [{ key: 'dns', count: 1 }, { key: 'manifest', count: 1 }],
    index: { indexed: 2, embedded: 1, pending: 1, obsolete: 2 },
  })
  const ids = filters => scopedPassages(passages, { search: '', ...filters }).map(p => p.chunk_id)
  assert.deepEqual(ids({ category: 'manifest' }), ['a', 'b'])
  assert.deepEqual(ids({ index: 'embedded' }), ['a'])
  assert.deepEqual(ids({ index: 'keyword' }), ['b'])
  assert.deepEqual(ids({ index: 'pending' }), ['c'])
  assert.deepEqual(ids({ category: 'dns', index: 'indexed' }), [])
})

test('Knowledge opens the dashboard by default and preserves exact and missing citation behavior', async () => {
  const { Knowledge } = await server.ssrLoadModule('/src/features/knowledge/Knowledge.jsx')
  const view = props => renderToStaticMarkup(createElement(Knowledge, { resource: knowledgeResource(), ...props }))
  assert.match(view(), /Documents by category.*Search index.*Refresh needed/s)
  assert.doesNotMatch(view(), /knowledge-reader/)
  assert.match(view({ library: 'case' }), /1 document · 1 passage.*<h2>Recovery<\/h2>/s)
  assert.match(view({ citation: 'b' }), /<h2>Fix tag<\/h2>.*Keyword only/s)
  assert.match(view({ citation: 'old' }), /cited version is no longer/)
  assert.doesNotMatch(view({ citation: 'old' }), /knowledge-reader/)
  assert.match(view({ resource: knowledgeResource([], 'postgres', 2) }), /Refresh needed.*Obsolete index entries/s)
  assert.doesNotMatch(view({ resource: knowledgeResource([]) }), /Fully indexed|NaN|Infinity/)
  const csv = view({ resource: knowledgeResource(passages, 'csv') })
  assert.match(csv, /unavailable in CSV mode/)
  assert.doesNotMatch(csv, /Fully indexed|Passages with embeddings|Awaiting indexing/)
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

test('investigation questions favor a still-active member of the selected group', () => {
  const finding = { alert_ids: ['ALR-1', 'ALR-2'] }
  const evidence = ['resolved', 'acknowledged'].map((current_status, i) => ({
    role: 'subject', present: true, current_status, snapshot: { source_id: finding.alert_ids[i] },
  }))
  assert.equal(focusAlert(finding, evidence), 'ALR-2')
  assert.equal(focusAlert(finding, []), 'ALR-1')
})

test('saved investigations use the thread for assessment navigation and keep related chats', async () => {
  const { SavedRun } = await server.ssrLoadModule('/src/features/triage/SavedRun.jsx')
  const versions = [2, 1].map(n => ({
    run_id: n, run_uid: 'uid-' + n, as_of: triage.as_of, triggered_by: 'assistant',
    recorded_at: '2026-12-15T22:00:0' + n + 'Z', assessment: 'Check the registry.', alert_ids: second.alert_ids,
  }))
  const evidence = [{ role: 'subject', present: true, current_status: 'firing', version: 1,
    record_uid: 'rec', snapshot: { source_id: 'ALR-200', attributes: { namespace: 'checkout', summary: 'unauthorized' } } }]
  const chats = [{ id: 'chat', title: 'A related question', context: { cluster: second.cluster_id, runId: 1 },
    updated: versions[0].recorded_at }]
  for (const version of versions) {
    const data = { ...version, finding: second, versions, evidence, changes: [], subjects: [], investigation_uid: 'case' }
    const html = renderToStaticMarkup(createElement(SavedRun, {
      resource: { data, finding: second }, chats, onRecord() {}, onVersion() {},
    }))
    assert.match(html, /Investigation history.*2 assessments.*View this assessment and its evidence/s)
    assert.match(html, /Investigation chats.*A related question/s)
    assert.equal(html.includes('Show latest assessment'), version.run_id === 1)
    assert.doesNotMatch(html, /Ask OpsPilot|Run fresh triage|Select triage assessment|<select/)
  }
})

function render(props = {}) {
  return renderToStaticMarkup(createElement(Overview, {
    overview, incidents: [], triage, attention: 'all', ...props,
  }))
}

const clusterPage = props => renderToStaticMarkup(createElement(Clusters, { overview, onRefreshLive() {}, ...props }))

test('Overview shows fleet totals and the work queues without record text or exercise controls', () => {
  const home = render({ attention: 'dev' })
  assert.match(home, /5 clusters: 2 healthy, 3 unhealthy/)
  assert.match(home, /Prod · 2 critical, 1 degraded, 0 healthy/)
  assert.match(home, /40%/)
  assert.match(home, /Investigation lifecycle.*Needs your attention.*Agent activity.*Outcomes/s)
  assert.doesNotMatch(home, /<table|Node loss|Image pulls failing|Start exercise|Run fleet investigation/)
  const html = clusterPage()
  assert.equal((html.match(/<details [^>]*open=""/g) ?? []).length, 3)
  assert.equal((html.match(/Ask about [a-z]+-(prod|dev|test)/g) ?? []).length, clusters.length)
  assert.match(html, /Production clusters.*ocp-prod01.*eks-prod01.*aks-prod01.*Test clusters.*gke-test01.*Development clusters.*aks-dev01/s)
  assert.doesNotMatch(clusterPage({ filters: { status: 'healthy' } }), /ocp-prod01|eks-prod01|aks-prod01/)
  assert.equal(clusters[0].cluster_id, 'aks-dev01')
})

test('Overview keeps Ask OpsPilot, prompt shortcuts and reviewed knowledge independent of index availability', () => {
  const home = render({ knowledge: knowledgeResource() })
  assert.match(home, /Ask OpsPilot.*overview-question.*Control\+k Meta\+k.*Cluster health.*Urgent incidents.*CVE triage.*metric-strip/s)
  assert.match(home, /Knowledge.*Runbooks<strong>1.*Resolved incidents<strong>1.*Passages<strong>3.*Refresh needed/s)
  assert.doesNotMatch(home, /Fix tag|Registry DNS/)
  assert.match(render({ knowledge: { error: 'Offline' } }), /Fleet health.*Knowledge unavailable.*Retry/s)
  assert.match(render({ knowledge: knowledgeResource([guide]) }), /Fully indexed/)
})

test('empty environments and an empty fleet are valid', () => {
  const empty = { kpis: { clusters: 0, healthy: 0, critical: 0, degraded: 0 }, clusters: [] }
  const html = render({ overview: empty, triage: { findings: [] } })
  assert.equal(clusterPage({ overview: empty }).split('No clusters in this environment').length - 1, 3)
  assert.doesNotMatch(html, /NaN|Infinity/)
  assert.match(renderToStaticMarkup(createElement(Vulnerabilities, {rows: []})), /No simulated cluster matches/)
})

test('lab monitoring labels its namespace, missing metrics and stale evidence', () => {
  const lab = { ...cluster('kind-dev01', 'dev', 'unknown'), node_count: null,
    nodes_not_ready: null, degraded_operators: null }
  const props = { overview: { kpis: { firing_alerts: 0, clusters: 1, healthy: 0, critical: 0, degraded: 0 },
    clusters: [lab], lab: { stale: true }, as_of: '2026-12-29T16:00:00' }, triage: { findings: [] },
    alerts: [{ alert_id: 'ALR-3000000', pod: 'checkout-test', container: 'checkout', events: ['BackOff', 'Failed'] }] }
  assert.match(render(props), /Monitoring.*Stale/s)
  const html = clusterPage(props)
  assert.match(html, /opspilot-lab/)
  assert.match(html, /Pod evidence/)
  assert.match(html, /BackOff, Failed/)
  assert.match(html, /Out of scope/)
  assert.match(html, /Unknown/)
  assert.doesNotMatch(html, /NaN|Start exercise/)
})

test('Overview reports monitoring issues in agent activity without displacing Ask OpsPilot', () => {
  const live = { overview: { lab: { stale: false } }, activity: { monitor: { status: 'Scan failed', failed: true } } }
  assert.match(render({ live }), /Ask OpsPilot.*Monitoring.*Scan failed/s)
  live.activity.monitor = { status: 'No recent signal' }
  assert.match(render({ live }), /Monitoring.*Stale/s)
  assert.match(render({ live: { error: 'Timeout' } }), /Monitoring.*Unavailable/s)
})

test('Agent activity separates live attempts, successful scans and the fixed sample snapshot', async () => {
  const { Activity } = await server.ssrLoadModule('/src/features/activity/Activity.jsx')
  const live = { overview: { as_of: '2026-12-30T02:00:00', lab: { stale: true } },
    activity: { runs: [], monitor: { status: 'Scan failed', failed: true, started_at: '2026-12-30T04:10:15Z',
      last_success_at: '2026-12-30T02:00:01Z', alerts_checked: 1, findings_saved: 0 } } }
  const html = renderToStaticMarkup(createElement(Activity, { overview: { ...overview, as_of: triage.as_of },
    refreshed: Date.parse('2026-12-30T04:11:00Z'), live, triage: { ...triage, alerts_considered: 2 } }))
  assert.match(html, /kind-dev01.*Scan failed.*Last attempt.*04:10:15 UTC.*Last successful scan.*02:00:01 UTC.*0 new findings/s)
  assert.match(html, /kind-dev01 snapshot.*02:00:00 UTC.*Sample snapshot.*2026-12-15 22:00:00.*Dashboard refreshed.*04:11:00 UTC/s)
})

test('the chosen finding stays distinct from other findings on the same cluster', () => {
  const details = id => renderToStaticMarkup(createElement(Triage, { triage, cluster: second.cluster_id, findingId: id }))
  assert.match(details(second.id), /Image pulls failing.*Analysis and sources.*OpenRouter.*sample-model.*ALR-200/s)
  assert.doesNotMatch(details(second.id), /Node loss|ALR-100/)
  assert.match(details('stale'), /no longer in the current results/)
  assert.match(findingQuestion(first), /triage.*ALR-100 on ocp-prod01/)
  assert.match(findingQuestion(second), /ImagePullBackOff.*ALR-200 on ocp-prod01/)
})

test('a focused lab finding opens its history and distinguishes checks from recommendations', () => {
  const finding = { ...second, run_id: 7, engine: 'rules', needs_review: true, investigation_steps: [
    { check: 'get_pod_events', selected_by: 'GPT', status: 'completed', detail: 'Failed pull' },
    { check: 'handoff', selected_by: 'rules', status: 'review', detail: 'Unknown cause' },
  ] }
  const html = renderToStaticMarkup(createElement(Triage, { triage: { ...triage, findings: [finding] },
    findingId: finding.id, onFinding() {} }))
  assert.match(html, /Investigation history/)
  assert.match(html, /Check pod events.*GPT.*Failed pull.*Human review.*Unknown cause/s)
  assert.match(html, /Human review needed/)
})

test('home summarizes priority and the CVE page preserves distinct simulated assessments', () => {
  const advisory = { advisory_id: 'CVE-2025-1974', title: 'Admission controller', severity: 'critical',
    feed_updated_at: '2026-12-16T22:57:30Z', source_url: 'https://github.com/kubernetes/kubernetes/issues/131009' }
  const rows = [
    { ...advisory, record_id: 11, cluster_id: 'aks-dev01', environment: 'dev', triage_status: 'Needs triage' },
    { ...advisory, record_id: 12, cluster_id: 'ocp-prod01', environment: 'prod', triage_status: 'Investigating' },
  ]
  const home = render({ incidents: [{ priority: 1 }, { priority: 2 }], overview: { ...overview, vulnerabilities: rows } })
  assert.match(home, /1 P1.*1 P2/s)
  assert.doesNotMatch(home, /CVE-2025-1974|Admission controller/)
  const html = renderToStaticMarkup(createElement(Vulnerabilities, { rows }))
  const pending = renderToStaticMarkup(createElement(Vulnerabilities, { rows, filters: { pending: true, env: 'dev' } }))
  assert.doesNotMatch(pending, /ocp-prod01/)
  assert.equal(html.split('class="cve-item"').length - 1, 1)
  assert.match(html, /simulated.*Exposure is unverified.*2 matches · 1 awaiting triage/s)
  assert.match(html, /History for CVE-2025-1974 on aks-dev01.*Investigating.*History for CVE-2025-1974 on ocp-prod01/s)
  assert.ok(html.includes(advisory.source_url))
})

test('lab remediation requires a local, current proposal and a separate confirmation', async () => {
  const { Remediation } = await server.ssrLoadModule('/src/features/triage/Remediation.jsx')
  const change = { change_id: 'test', state: 'pending', target: { cluster: 'kind-dev01', pod: 'checkout-test',
    container: 'checkout', before: 'registry.invalid/app:missing', after: 'python@sha256:pinned' }, events: [] }
  const view = (local, eligible, state = 'pending') => renderToStaticMarkup(createElement(Remediation, {
    runId: 7, review: { local, eligible, change: { ...change, state } },
  }))
  const pending = view(true, true)
  assert.match(pending, /registry.invalid\/app:missing/)
  assert.match(pending, /python@sha256:pinned/)
  assert.match(pending, /Approve and execute/)
  assert.doesNotMatch(pending, /Confirm live change/)
  assert.doesNotMatch(view(false, true), /Approve and execute|>Reject</)
  assert.doesNotMatch(view(true, false), /Approve and execute/)
  assert.doesNotMatch(view(true, true, 'verified'), /Approve and execute/)
  assert.match(view(true, true, 'unverified'), /Recheck recovery/)
})

test('kind is a live Development cluster with a review action and limited coverage', () => {
  const kind = { ...cluster('kind-dev01', 'dev', 'unknown'), live_as_of: 'live', node_count: null }
  const snapshot = { ...overview, clusters: [...clusters, kind], kpis: { ...overview.kpis, clusters: 6, unknown: 1 } }
  const live = { overview: { as_of: '2026-12-29T20:00:00', lab: { admin: true } },
    alerts: [], activity: { runs: [{ run_id: 6 }] }, triage: { findings: [] } }
  assert.doesNotMatch(render({overview: snapshot, live}), /Start exercise|View latest run/)
  const html = clusterPage({overview: snapshot, live})
  assert.match(html, /Development.*kind-dev01.*>Live<.*Pull alerts only/s)
  assert.doesNotMatch(html, /Scan 2026-12-29/)
  assert.match(html, /Start exercise/)
  assert.match(html, /View latest run/)
  assert.doesNotMatch(html, /Confirm live exercise|NaN/)
  const active = clusterPage({overview: snapshot, live: { ...live,
    alerts: [{alert_id: 'ALR-3000002', container: 'checkout', pod: 'checkout-test', alertname: 'ImagePullBackOff'}],
    triage: { findings: [{run_id: 7, alert_ids: ['ALR-3000002']}] },
  }})
  assert.match(active, /ALR-3000002/)
  assert.doesNotMatch(active, /Start exercise/)
})

test('coordination adds a scoped history entry only when the supervisor reviews evidence', async () => {
  const { HistoryThread, supervisorEvents } = await server.ssrLoadModule('/src/components/HistoryThread.jsx')
  const run = { run_uid: 'saved', recorded_at: '2026-12-30T12:00:00Z' }
  const review = {
    mode: 'deepagents', calls: 2, owner: 'investigation-supervisor', reason: 'Conflicting pull errors',
    summary: 'Compare the failing workloads.', outcome: 'review', checks: [{
      check: 'timeline', selected_by: 'deepagents', objective: 'Check the change window',
      detail: 'The exact time remains unverified.', sources: ['CHG004033'],
    }],
  }
  const render = value => renderToStaticMarkup(createElement(HistoryThread, {events: supervisorEvents(run, value)}))
  assert.doesNotMatch(render(null), /supervisor/)
  assert.doesNotMatch(render({mode: 'routine'}), /supervisor/)
  assert.match(render(review), /Referred for human review.*investigation-supervisor.*Deep Agents.*2 supervisor model calls.*CHG004033/s)
  assert.match(render({...review, fallback: 'Planner unavailable', mode: 'rules'}), /Rules fallback.*Planner unavailable/s)
})

test('latest human review displays allowed actions and the decision in the history', async () => {
  const { SavedRun } = await server.ssrLoadModule('/src/features/triage/SavedRun.jsx')
  const version = { run_id: 2, run_uid: 'uid-2', as_of: triage.as_of, triggered_by: 'background',
    recorded_at: '2026-12-15T22:00:02Z', assessment: 'Check the registry.', alert_ids: second.alert_ids }
  const review = { id: 1, run_id: 2, action: 'escalate', detail: 'Registry team', outcome: 'escalated',
    recorded_at: '2026-12-15T22:00:03Z', actor: 'Local operator' }
  const data = { ...version, finding: second, stage: 'review', versions: [version], reviews: [review],
    evidence: [], changes: [], subjects: [], investigation_uid: 'case', review_options: { recheck: { symptoms: 'Compare symptoms' } } }
  const view = () => renderToStaticMarkup(createElement(SavedRun, { resource: { data, finding: second }, chats: [] }))
  assert.match(view(), /Human review.*Assigned to.*Registry team.*Request further investigation/s)
  assert.match(view(), /Investigation history.*Escalated for review.*Local operator/s)
  assert.doesNotMatch(view(), /Approve and execute|Resolve manually/)
  delete data.review_options
  assert.doesNotMatch(view(), /Choose a review action/)
})
