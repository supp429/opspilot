import { BookOpen, FileText, LayoutDashboard, Library, Search } from 'lucide-react'
import { useState } from 'react'
import { Card } from '../../components/Card.jsx'
import { Badge } from '../../components/Badge.jsx'
import { api } from '../../services/api.js'
import { useResource } from '../../services/useResource.js'
import { KnowledgeDashboard } from './KnowledgeDashboard.jsx'
import { categoryLabel, knowledgeSummary } from './summary.js'

const emptyFilters = { search: '', platform: '', environment: '', kind: '', category: '', index: '' }

async function loadKnowledge(signal) {
  const data = await api.knowledge(signal)
  return { ...data, summary: knowledgeSummary(data) }
}

const skip = () => null
export function useKnowledge(enabled) {
  return useResource(enabled ? loadKnowledge : skip)
}

export function scopedPassages(passages, { search, kind, platform, environment, category, index }) {
  const terms = search.trim().toLowerCase().split(/\s+/)
  return passages.filter(p => {
    if (kind && p.kind !== kind) return false
    if (category && p.category !== category) return false
    if (index === 'indexed' && !p.indexed) return false
    if (index === 'embedded' && !(p.indexed && p.embedded)) return false
    if (index === 'pending' && p.indexed) return false
    if (index === 'keyword' && (!p.indexed || p.embedded)) return false
    if (platform && !['all', platform].includes(p.platform)) return false
    if (environment && !['all', environment].includes(p.environment)) return false
    const text = [p.title, p.document, p.section, p.excerpt, p.component, p.alert_name, p.category].join(' ').toLowerCase()
    return terms.every(t => text.includes(t))
  })
}

export function Knowledge({ resource, citation, library }) {
  const { data, error, retry } = resource
  const [browsing, setBrowsing] = useState(Boolean(citation || library))
  const [filters, setFilters] = useState({ ...emptyFilters, kind: library && library !== 'all' ? library : '' })
  const [selected, setSelected] = useState(citation)
  if (error) return <p className="error-note col-12" role="alert">{error} <button onClick={retry}>Retry</button></p>
  if (!data) return <p role="status" className="empty-note col-12">Loading reviewed passages…</p>
  function browse(patch) {
    setFilters({ ...emptyFilters, ...patch })
    setSelected(null)
    setBrowsing(true)
  }
  return <>
    <div className="knowledge-switch col-12" role="group" aria-label="Knowledge view">
      <button aria-pressed={!browsing} onClick={() => setBrowsing(false)}><LayoutDashboard size={16}/>Dashboard</button>
      <button aria-pressed={browsing} onClick={() => setBrowsing(true)}><Library size={16}/>Library</button>
    </div>
    {browsing ? <KnowledgeLibrary {...{ data, filters, setFilters, selected, setSelected }}/>
      : <KnowledgeDashboard summary={data.summary} browse={browse}/>}
  </>
}

function KnowledgeLibrary({ data, filters, setFilters, selected, setSelected }) {
  const rows = scopedPassages(data.passages, filters)
  const current = rows.find(p => p.chunk_id === selected) || rows[0]
  const documents = new Set(rows.map(p => p.document))
  const update = patch => { setFilters({ ...filters, ...patch }); setSelected(null) }
  const missing = selected && !data.passages.some(p => p.chunk_id === selected)
  return <Card className="knowledge col-12">
    <div className="record-filters" role="search" aria-label="Search reviewed knowledge">
      <label className="record-search"><Search size={16}/><input type="search" aria-label="Search knowledge" placeholder="Search runbooks, cases or symptoms"
        value={filters.search} onChange={e => update({ search: e.target.value })} /></label>
      <select aria-label="Document type" value={filters.kind} onChange={e => update({ kind: e.target.value })}>
        <option value="">All documents</option><option value="runbook">Runbooks</option><option value="case">Resolved incidents</option>
      </select>
      <select aria-label="Category" value={filters.category} onChange={e => update({ category: e.target.value })}>
        <option value="">All categories</option>
        {data.summary.categories.map(({ key }) => <option key={key} value={key}>{categoryLabel(key)}</option>)}
      </select>
      <select aria-label="Platform" value={filters.platform} onChange={e => update({ platform: e.target.value })}>
        <option value="">All platforms</option>{['aks','eks','gke','ocp'].map(v => <option key={v} value={v}>{v.toUpperCase()}</option>)}
      </select>
      <select aria-label="Environment" value={filters.environment} onChange={e => update({ environment: e.target.value })}>
        <option value="">All environments</option>{['prod','test','dev'].map(v => <option key={v} value={v}>{v.toUpperCase()}</option>)}
      </select>
      {data.summary.index && <select aria-label="Index status" value={filters.index} onChange={e => update({ index: e.target.value })}>
        <option value="">All index states</option><option value="indexed">Indexed</option><option value="embedded">With embeddings</option>
        <option value="keyword">Keyword only</option><option value="pending">Awaiting indexing</option>
      </select>}
    </div>
    <div className="cell-sub">
      <span role="status">{documents.size} {documents.size === 1 ? 'document' : 'documents'} · {rows.length} {rows.length === 1 ? 'passage' : 'passages'} · {data.storage === 'csv' ? 'Reviewed files' :
        rows.filter(p => p.indexed).length + ' indexed · ' + rows.filter(p => p.embedded).length + ' embedded'}
        {(filters.platform || filters.environment) && ' · Includes global guidance'}
        {data.obsolete > 0 && ' · Index refresh needed'}</span>
      {Object.values(filters).some(Boolean) && <button className="text-action" onClick={() => update(emptyFilters)}>Clear filters</button>}
    </div>
    <div className="knowledge-columns">
      <nav aria-label="Reviewed documents">{[...documents].map(doc => {
        const parts = rows.filter(p => p.document === doc)
        const Icon = parts[0].kind === 'case' ? FileText : BookOpen
        return <section key={doc}><h3><Icon size={16}/>{parts[0].title}</h3>
          {parts.map(p => <button key={p.chunk_id} aria-current={!missing && current === p ? 'true' : undefined}
            onClick={() => setSelected(p.chunk_id)}>{p.section}</button>)}
        </section>
      })}</nav>
      {missing ? <p role="alert">The cited version is no longer in the reviewed library. The original excerpt remains in the answer.</p>
        : current ? <article className="knowledge-reader">
          <Badge kind={current.kind === 'case' ? 'purple' : 'primary'}>{current.kind === 'case' ? 'Resolved incident' : 'Runbook'}</Badge>
          <h2>{current.section}</h2>
          <div className="cell-sub">{current.title} · {current.document}</div>
          <p>{current.excerpt}</p>
          <dl className="record-facts">
            <dt>Platform</dt><dd>{current.platform === 'all' ? 'All platforms' : current.platform.toUpperCase()}</dd>
            <dt>Environment</dt><dd>{current.environment === 'all' ? 'All environments' : current.environment.toUpperCase()}</dd>
            <dt>Alert</dt><dd>{current.alert_name}</dd><dt>Component</dt><dd>{current.component.replaceAll('_',' ')}</dd>
            <dt>Category</dt><dd>{categoryLabel(current.category)}</dd>
            <dt>Index</dt><dd>{current.indexed ? current.embedded ? 'Keyword and vector' : 'Keyword only' : 'Reviewed file only'}</dd>
          </dl>
          {current.kind === 'case' && <p className="cell-sub">Historical case. Confirm applicability against the current cluster.</p>}
        </article> : <p className="empty-note">No reviewed passages match these filters.</p>}
    </div>
  </Card>
}
