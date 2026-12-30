import { ArrowUpRight, BookOpen, ChartBar, ChevronRight, Database, Files, FileText, Layers, Library } from 'lucide-react'
import { Card, CardAction } from '../../components/Card.jsx'
import { categoryLabel } from './summary.js'

function indexStatus({ index, passages }) {
  if (!index) return ['Reviewed files only', 'muted']
  if (index.obsolete || index.pending) return ['Refresh needed', 'warning']
  if (!passages) return ['No passages', 'muted']
  if (!index.embedded) return ['Keyword only', 'primary']
  if (index.embedded < passages) return ['Partial embeddings', 'warning']
  return ['Fully indexed', 'success']
}

export function KnowledgeSummary({ resource = {}, onNav }) {
  const { data: snapshot, error, retry } = resource
  const data = snapshot?.summary
  const open = library => onNav('knowledge', null, null, { library })
  const [status, tone] = data ? indexStatus(data) : []
  return <Card className="overview-knowledge" title={<><Library/>Knowledge</>}
    action={<CardAction onClick={() => open()}>Details</CardAction>}>
    {error ? <p role="alert" className="cell-sub">Knowledge unavailable. <button className="text-action" onClick={retry}>Retry</button></p>
      : !data ? <p className="cell-sub" role="status">Loading knowledge…</p>
      : <div className="compact-list">
        <button onClick={() => open('runbook')}><BookOpen size={15}/>Runbooks<strong>{data.runbooks}</strong></button>
        <button onClick={() => open('case')}><FileText size={15}/>Resolved incidents<strong>{data.cases}</strong></button>
        <button onClick={() => open('all')}><Layers size={15}/>Passages<strong>{data.passages}</strong></button>
        <button onClick={() => open()}><Database size={15}/>Index<span className={'agent-state ' + tone}><span className="signal"/>{status}</span></button>
      </div>}
  </Card>
}

function IndexCoverage({ summary, browse }) {
  const { passages, index } = summary
  const [label, tone] = indexStatus(summary)
  return <Card className="knowledge-chart col-6" title={<><Database/>Search index</>}
    action={<span className={'agent-state ' + tone}><span className="signal"/>{label}</span>}>
    {!index ? <p className="cell-sub">Index status is unavailable in CSV mode. You can browse the reviewed files in the Library.</p>
      : <>
        {passages ? <div className="index-coverage">
          {[
            ['indexed', 'Indexed passages', index.indexed, 'primary'],
            ['embedded', 'Passages with embeddings', index.embedded, 'purple'],
          ].map(([key, name, count, color]) =>
            <button key={key} onClick={() => browse({ index: key })}>
              <span>{name}<strong>{count} / {passages}</strong></span>
              <span className="knowledge-bar" aria-hidden><span style={{ width: count / passages * 100 + '%', background: 'var(--' + color + ')' }}/></span>
            </button>)}
        </div> : <p className="cell-sub">No reviewed passages yet.</p>}
        <div className="index-details">
          <button onClick={() => browse({ index: 'pending' })}>Awaiting indexing <strong>{index.pending}</strong></button>
          <button onClick={() => browse({ index: 'keyword' })}>Keyword only <strong>{index.indexed - index.embedded}</strong></button>
        </div>
        {index.obsolete > 0 && <p className="cell-sub" role="status">Obsolete index entries excluded from the Library · {index.obsolete}</p>}
      </>}
  </Card>
}

export function KnowledgeDashboard({ summary, browse }) {
  const tiles = [
    [Library, 'Documents', summary.documents, 'primary', {}],
    [BookOpen, 'Runbooks', summary.runbooks, 'success', { kind: 'runbook' }],
    [FileText, 'Resolved incidents', summary.cases, 'purple', { kind: 'case' }],
    [Files, 'Passages', summary.passages, 'info', {}],
  ]
  return <>
    <div className="metric-strip knowledge-counts">
      {tiles.map(([Icon, label, count, color, filters]) =>
        <button className="card metric-tile" key={label} onClick={() => browse(filters)}>
          <span className="metric-label"><Icon size={17} style={{ color: 'var(--' + color + ')' }}/>{label}<ArrowUpRight size={15}/></span>
          <span className="metric-line"><strong>{count}</strong></span>
        </button>)}
    </div>
    <Card className="knowledge-chart col-6" title={<><ChartBar/>Documents by category</>}>
      <div className="knowledge-categories">
        {summary.categories.map(({ key, count }) =>
          <button key={key} onClick={() => browse({ category: key })}>
            {categoryLabel(key)}
            <span className="knowledge-bar" aria-hidden><span style={{ width: count / summary.documents * 100 + '%' }}/></span>
            <strong>{count}</strong><ChevronRight size={15}/>
          </button>)}
        {!summary.documents && <p className="cell-sub">No reviewed documents yet.</p>}
      </div>
    </Card>
    <IndexCoverage summary={summary} browse={browse}/>
  </>
}
