import { ChevronDown, ListTree } from 'lucide-react'
import { engineLabel } from '../../components/format.js'
import { Evidence } from './Investigation.jsx'
import { citationLabel, cost, duration, usageSummary } from './trace-metrics.js'

const routes = {
  guidance: 'ImagePullBackOff investigation', history: 'Saved triage history', scope: 'Request checks',
  cluster_comparison: 'Cross-cluster alert check',
  cluster: 'Cluster health', triage: 'Triage findings', incident: 'Incidents', change: 'Changes',
  alert: 'Alerts', cve: 'CVE assessments',
}
const purposes = { embedding: 'Query embedding', answer: 'Answer', triage: 'Triage' }
const providerNames = { openai: 'OpenAI', openrouter: 'OpenRouter', anthropic: 'Anthropic' }

function RecordSummary({ row }) {
  if (row.alertname) return <p>{row.alertname} · {row.status} · {row.summary}</p>
  if (row.node_count != null) return <p>{row.status} · {row.firing_alerts} firing alerts · {row.nodes_not_ready} nodes not ready</p>
  return <p>{[row.state || row.triage_status || row.severity, row.title || row.short_description].filter(Boolean).join(' · ')}</p>
}

function Records({ trace }) {
  const count = trace.records.reduce((n, ref) => n + (ref.records?.length ?? 1), 0)
  if (!count) return trace.matched === 0 && <p>No matching operational records.</p>
  return <details className="trace-step">
    <summary>Operational evidence <span>{count} {count === 1 ? 'record' : 'records'}</span></summary>
    {trace.matched > count && <p>OpsPilot used details from the first {count} of {trace.matched} matching records.</p>}
    {trace.records.map(ref => <div key={ref.id} className="trace-entry">
      <div className="trace-line">
        <strong>{ref.label}{ref.cluster_id && ref.label !== ref.cluster_id && ` · ${ref.cluster_id}`}</strong>
        <span>{citationLabel(trace, ref.id)}</span>
      </div>
      <Evidence source={ref} />
      {ref.details && <RecordSummary row={ref.details} />}
      {ref.details && <details className="trace-fields">
        <summary>Record fields</summary>
        <pre>{JSON.stringify(ref.details, null, 2)}</pre>
      </details>}
    </div>)}
    {trace.runs?.length > 0 && <p>Saved runs {trace.runs.map(id => '#' + id).join(', ')}</p>}
  </details>
}

function Score({ value }) {
  return value ? <><b>#{value.rank}</b> {value.score.toFixed(4)}</> : 'No match'
}

function Search({ search }) {
  const hybrid = search.mode === 'hybrid'
  const label = { hybrid: 'Hybrid', bm25: 'BM25 only', unavailable: 'Unavailable' }[search.mode]
  const filters = [search.platform.toUpperCase(), search.environment.toUpperCase(), search.kind || 'Runbooks and cases', ...(search.categories ?? [])]
  const scope = search.filters && Object.entries(search.filters).map(([field, values]) =>
    `${field.replaceAll('_', ' ')}: ${values.map(value => value === 'all' ? 'global' : value).join(' or ')}`)
  const preferences = [search.preferred_category, search.preferred_section].filter(Boolean)
  return <details className="trace-step">
    <summary>Knowledge search <span>{label}</span></summary>
    <p>Search scope · {(scope ?? filters).join(' · ')}</p>
    {!!preferences.length && <p>Ranking preference · {preferences.join(' then ')}. Other matching passages remain eligible.</p>}
    <strong>Enriched query</strong>
    <div className="trace-query">{search.query}</div>
    {search.reason && <p>{search.reason}</p>}
    {search.ranking?.length ? <>
      <table className="trace-ranks" aria-label="Passages in retrieval order">
        <thead><tr><th>Passage</th><th>BM25</th>{hybrid && <th>Cosine</th>}{hybrid && <th>RRF</th>}</tr></thead>
        <tbody>{search.ranking.map(row => <tr key={row.id}>
          <th scope="row">#{row.rank} · {row.section}<small>{[row.document, row.category, row.section_type].filter(Boolean).join(' · ')}</small></th>
          <td data-method="BM25"><Score value={row.bm25} /></td>
          {hybrid && <td data-method="Cosine"><Score value={row.semantic} /></td>}
          {hybrid && <td data-method="RRF">{row.rrf.toFixed(6)}</td>}
        </tr>)}</tbody>
      </table>
      <p>{hybrid
        ? 'BM25 measures keyword relevance. Cosine measures semantic similarity. Reciprocal rank fusion (RRF) adds 1 / (60 + rank) for each match.'
        : 'BM25 ranks keyword matches by relevance.'} Higher scores rank first within each preference group.</p>
    </> : <p>{search.mode === 'unavailable' ? 'The knowledge index was unavailable.' : 'No passages matched this scope.'}</p>}
  </details>
}

function Passages({ trace, generated }) {
  return <details className="trace-step">
    <summary>{generated ? 'Passages supplied to the model' : 'Retrieved passages'} <span>{trace.passages.length}</span></summary>
    <p>Passages appear in the order used to prepare the answer. Citation numbers follow the final reply.</p>
    {trace.passages.map(p => <div key={p.id} className="trace-entry">
      <div className="trace-line"><strong>{p.section}</strong><span>{citationLabel(trace, p.id)}</span></div>
      <small>Search rank #{trace.search.ranking.find(row => row.id === p.id).rank} · {p.document} · {p.label}</small>
      <p>{p.excerpt}</p>
    </div>)}
  </details>
}

function Usage({ calls }) {
  return <details className="trace-step">
    <summary>Model usage <span>{usageSummary(calls)}</span></summary>
    {calls.map((call, i) => <div className="trace-entry" key={i}>
      <div className="trace-line">
        <strong>{purposes[call.purpose]}{!call.success && ' · Failed'} · {providerNames[call.provider] || call.provider} · {call.model}</strong>
        <span>{duration(call.duration_ms)}</span>
      </div>
      <p>{[call.input_tokens != null && `${call.input_tokens} input`,
        call.output_tokens != null && `${call.output_tokens} output`, usageSummary([call])].filter(Boolean).join(' · ')}</p>
    </div>)}
    <p>Provider-reported usage for this question only. Earlier triage runs and indexing are excluded.</p>
  </details>
}

function reveal(event) {
  const panel = event.currentTarget
  if (!panel.open || event.target !== panel) return
  const transcript = panel.closest('.chat-transcript')
  if (transcript && panel.getBoundingClientRect().bottom > transcript.getBoundingClientRect().bottom) {
    transcript.scrollTop += panel.getBoundingClientRect().top - transcript.getBoundingClientRect().top - 12
  }
}

export function AnswerTrace({ message, children }) {
  const { trace, engine, model } = message
  if (!trace) return null
  return <details className="answer-trace" onToggle={reveal}>
    <summary><ListTree size={16} aria-hidden />View reasoning and sources
      <span>{duration(trace.duration_ms)}</span><ChevronDown size={16} aria-hidden />
    </summary>
    <div className="trace-body">
      <div className="trace-line">
        <strong>{routes[trace.route]} · {message.cluster_id || (message.env === 'all' ? 'All environments' : message.env?.toUpperCase())}</strong>
        <span>{trace.id ? `Saved trace #${trace.id}` : 'Session only'}</span>
      </div>
      <p className="trace-question">{trace.question}</p>
      <p>{engineLabel(engine, model, trace.route === 'scope' ? 'Local checks' : 'Local data lookup')}{!trace.calls.length && ' · No model calls'}</p>
      {message.as_of && <p>Data as of <time dateTime={message.as_of}>{message.as_of.replace('T', ' ')}</time></p>}
      {children}
      {trace.route === 'cluster_comparison' && <div className="trace-entry">
        <strong>{trace.alertname} · Firing and acknowledged alerts</strong>
        <p>{trace.checked_clusters.length} other clusters checked · {trace.environment === 'all' ? 'All environments' : trace.environment.toUpperCase()}</p>
        {trace.checked_clusters.length > 0 && <p>{trace.checked_clusters.join(', ')}</p>}
      </div>}
      {trace.search && trace.records.length > 0 && <p>
        OpsPilot added the matching alert symptoms to your question and searched for guidance applicable to this cluster.
      </p>}
      {trace.fallback && <p>The model response was unavailable or failed validation. OpsPilot used local evidence.</p>}
      <Records trace={trace} />
      {trace.search && <Search search={trace.search} />}
      {trace.passages?.length > 0 && <Passages trace={trace} generated={Boolean(model)} />}
      {trace.calls.length > 0 && <Usage calls={trace.calls} />}
    </div>
  </details>
}
