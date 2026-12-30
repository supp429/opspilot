import { ArrowDown, ArrowUp, ArrowUpDown } from 'lucide-react'
import { useState } from 'react'

const columns = {
  cluster: [['cluster_id', 'Cluster'], ['status', 'Health'], ['firing_alerts', 'Firing alerts'], ['nodes_not_ready', 'Not ready']],
  alert: [['alertname', 'Alert'], ['cluster_id', 'Cluster'], ['severity', 'Severity'], ['status', 'Status']],
  incident: [['incident_number', 'Incident'], ['cluster_id', 'Cluster'], ['priority', 'Priority'], ['state', 'State']],
}
const headings = { cluster: 'Cluster health', alert: 'Active alerts', incident: 'Incidents' }
const pageSize = 8

function Summary({ report }) {
  const { kind, totals, rows } = report
  const metrics = kind === 'cluster' && totals.nodes_not_ready === null ? [
    ['Firing alerts', totals.firing_alerts], ['Node health', 'Out of scope'],
  ] : kind === 'cluster' ? [
    ['Healthy', totals.healthy || 0], ['Unhealthy', rows.length - (totals.healthy || 0)],
    ['Firing alerts', totals.firing_alerts], ['Nodes not ready', totals.nodes_not_ready],
  ] : kind === 'alert' ? [['Firing', totals.firing || 0], ['Acknowledged', totals.acknowledged || 0]]
    : Object.entries(totals).map(([priority, value]) => ['P' + priority, value])
  return <dl className="answer-metrics">{metrics.map(([key, value]) =>
    <div key={key}><dt>{key}</dt><dd>{value}</dd></div>)}</dl>
}

function Cell({ row, field }) {
  if (field === 'alertname') return <>
    <strong>{row.alertname}</strong>
    <small>{row.alert_id} · {row.namespace}</small>
    <details><summary>Symptoms</summary>{row.summary}</details>
  </>
  if (field === 'incident_number') return <><strong>{row.incident_number}</strong><small>{row.short_description}</small></>
  if (field === 'nodes_not_ready') return row.node_count == null ? 'Out of scope' : <>{row.nodes_not_ready} / {row.node_count}</>
  if (field === 'priority') return <>P{row.priority}</>
  const critical = ['critical', 'firing'].includes(row[field])
  return <span className={critical ? 'critical-text' : undefined}>{row[field]}</span>
}

const severityOrder = ['critical', 'warning', 'info']
export function sortedRows(rows, field, descending) {
  if (!field) return rows
  return [...rows].sort((a, b) => {
    const delta = field === 'severity'
      ? severityOrder.indexOf(a[field]) - severityOrder.indexOf(b[field])
      : String(a[field]).localeCompare(String(b[field]), 'en', { numeric: true })
    return descending ? -delta : delta
  })
}

function RecordTable({ report }) {
  const [sort, setSort] = useState({})
  const [page, setPage] = useState(0)
  const start = page * pageSize
  const rows = sortedRows(report.rows, sort.field, sort.descending)
  const select = field => {
    setSort({ field, descending: sort.field === field && !sort.descending })
    setPage(0)
  }
  return <>
    <div className="table-scroll" tabIndex={0} role="region" aria-label={headings[report.kind]}>
      <table className="answer-table">
        <thead><tr>{columns[report.kind].map(([field, label]) => {
          const active = sort.field === field
          const Icon = !active ? ArrowUpDown : sort.descending ? ArrowDown : ArrowUp
          return <th key={field} scope="col" aria-sort={active ? (sort.descending ? 'descending' : 'ascending') : undefined}>
            <button onClick={() => select(field)}>{label}<Icon size={12} aria-hidden /></button>
          </th>
        })}</tr></thead>
        <tbody>{rows.slice(start, start + pageSize).map(row =>
          <tr key={row.alert_id || row.incident_number || row.cluster_id}>
            {columns[report.kind].map(([field]) => <td key={field}><Cell row={row} field={field} /></td>)}
          </tr>)}</tbody>
      </table>
    </div>
    {rows.length > pageSize && <div className="answer-pagination">
      <span>{start + 1}–{Math.min(start + pageSize, rows.length)} of {rows.length}</span>
      <button disabled={!page} onClick={() => setPage(page - 1)}>Previous</button>
      <button disabled={start + pageSize >= rows.length} onClick={() => setPage(page + 1)}>Next</button>
    </div>}
  </>
}

function History({ report, cluster }) {
  return <div className="investigation">
    <div className="report-header"><h2>Triage history · {report.label}</h2></div>
    <div className="report-scope">{cluster} · {report.count} saved {report.count === 1 ? 'run' : 'runs'}
      {report.count > report.runs.length && ` · Latest ${report.runs.length} shown`}</div>
    <ol className="report-timeline answer-history">{report.runs.map(run => <li key={run.id}>
      <div>
        <strong>{run.title || 'Triage completed'}</strong> · <time dateTime={run.at}>{run.at.replace('T', ' ')}</time>
        <div className="report-scope">{run.trigger.replaceAll('_', ' ')} · {run.role} · version {run.version}</div>
        <p>{run.assessment}</p>
      </div>
    </li>)}</ol>
  </div>
}

export function RecordAnswer({ message }) {
  const { report, cluster_id: cluster, env } = message
  if (report.kind === 'history') return <History report={report} cluster={cluster} />
  return <div className="investigation">
    <div className="report-header"><h2>{headings[report.kind]}</h2></div>
    <div className="report-scope">{cluster || (env === 'all' ? 'All environments' : env.toUpperCase())} · {report.rows.length} {report.kind}{report.rows.length === 1 ? '' : 's'}</div>
    <Summary report={report} />
    {(message.model || message.hasSummary) && <p>{message.content}</p>}
    <RecordTable report={report} />
  </div>
}
