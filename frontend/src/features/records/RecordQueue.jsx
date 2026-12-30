import { stages } from '../overview/operations.js'
import { ArrowDown, ArrowUp, ChevronLeft, ChevronRight, MessageSquare, ScanSearch, Search } from 'lucide-react'
import { Badge } from '../../components/Badge.jsx'
import { Card } from '../../components/Card.jsx'
import { timeAgo } from '../../components/format.js'
import { api } from '../../services/api.js'
import { useResource } from '../../services/useResource.js'
import { defaultQueue, matchesFinding, queueRows, recordId } from './queue.js'

function Choice({ label, value, options, onChange }) {
  return <select aria-label={label} value={value} onChange={e => onChange(e.target.value)}>
    <option value="">{label}</option>
    {options.map(item => Array.isArray(item)
      ? <option key={item[0]} value={item[0]}>{item[1]}</option>
      : <option key={item} value={item}>{item}</option>)}
  </select>
}

const noHistory = async () => []

export function RecordQueue({ kind, rows, liveRecords, ops, asOf, filters, setFilters, findings, onRecord, onFinding, onRun, pending }) {
  const alerts = kind === 'alerts'
  const { data: records, error, retry } = useResource(alerts && rows[0]?.record_id ? api.alertHistory : noHistory)
  const latest = new Map(records?.map(record => [record.record_id, record]))
  const update = patch => setFilters({ ...filters, page: 1, ...patch })
  const grouped = new Set(findings.flatMap(f => f.alert_ids))
  const { visible, total, page, pages, start } = queueRows(rows, filters, grouped)
  const clusters = [...new Set(rows.filter(r => !filters.env || r.environment === filters.env).map(r => r.cluster_id))].sort()
  const states = [...new Set(rows.map(r => r.status || r.state))].sort()
  const columns = [['level', alerts ? 'Severity' : 'Priority'], ['name', alerts ? 'Alert' : 'Incident'], ['cluster', 'Cluster'],
    alerts ? ['namespace', 'Namespace'] : ['owner', 'Owner'], ['status', 'Status'], ['time', alerts ? 'Fired' : 'Opened']]
  const sort = key => update({ sort: key, desc: filters.sort === key ? !filters.desc : key === 'time' })
  const Arrow = filters.desc ? ArrowDown : ArrowUp
  return <Card className="record-queue col-12">
    <div className="record-filters" role="search" aria-label={'Filter ' + kind}>
      <label className="record-search"><Search size={16} />
        <input type="search" aria-label={'Search ' + kind} placeholder={alerts ? 'Search ID, alert, cluster or namespace' : 'Search ID, incident, cluster or owner'}
          value={filters.search} onChange={e => update({ search: e.target.value })} />
      </label>
      <Choice label={alerts ? 'Severity' : 'Priority'} value={filters.level} options={alerts ? ['critical','warning','info'] : ['P1','P2','P3','P4']} onChange={level => update({ level })} />
      <Choice label="Environment" value={filters.env} options={['prod','test','dev']} onChange={env => update({ env, cluster: '' })} />
      <Choice label="Cluster" value={filters.cluster} options={clusters} onChange={cluster => update({ cluster })} />
      <Choice label="Status" value={filters.status} options={states} onChange={status => update({ status, coverage: '' })} />
      {alerts && <Choice label="Coverage" value={filters.coverage} options={[['grouped', 'In findings'], ['outside', 'Outside findings']]}
        onChange={coverage => update({ coverage, status: coverage ? 'firing' : '' })} />}
      <button className="text-action" onClick={() => setFilters(defaultQueue(alerts))}>Reset</button>
    </div>
    <div className="queue-tools">
      <span role="status">{total} of {rows.length} {kind}</span>
      {error && <button className="text-action" onClick={retry}>Retry investigation status</button>}
      <select aria-label="Sort by" value={filters.sort} onChange={e => sort(e.target.value)}>
        {[...columns, ['id','ID']].map(([key, label]) => <option key={key} value={key}>Sort by {label}</option>)}
      </select>
      <button className="icon-btn" aria-label="Reverse order" onClick={() => sort(filters.sort)}><Arrow size={16}/></button>
    </div>
    <table className="table queue-table" aria-label={alerts ? 'Active alerts' : 'Open incidents'}>
      <thead><tr>{columns.map(([key, label]) => <th key={key} scope="col"
        aria-sort={filters.sort === key ? (filters.desc ? 'descending' : 'ascending') : undefined}>
        <button onClick={() => sort(key)}>{label}{filters.sort === key && <Arrow size={12}/>}</button>
      </th>)}<th scope="col">Actions</th></tr></thead>
      <tbody>{visible.map(r => {
        const linked = findings.filter(f => matchesFinding(r, f))
        const run = !linked.length && alerts && r.record_id
        const id = recordId(r)
        const last = r.live_as_of ? liveRecords?.find(item => item.record_id === r.record_id) : latest.get(r.record_id)
        const activeCase = alerts && ops?.cases.find(c => c.cluster_id === r.cluster_id && c.alert_ids?.includes(id))
        const status = pending === id ? 'In progress' : activeCase ? stages[activeCase.stage][0] : !last ? null :
          !last.latest_run_id ? 'Open' : last.version === r.record_version && last.triage_status === 'Investigated'
            ? 'Triaged' : 'Needs review'
        return <tr key={id + r.cluster_id}>
          <td><Badge kind={alerts ? r.severity === 'critical' ? 'danger' : r.severity === 'warning' ? 'warning' : 'primary'
            : r.priority === 1 ? 'danger' : r.priority === 2 ? 'warning' : 'primary'}>{alerts ? r.severity : 'P' + r.priority}</Badge></td>
          <td className="record-name"><button onClick={() => onRecord(r)}>
            <span>{r.alertname || r.short_description}</span><small className="cell-mono">{id}</small>
          </button></td>
          <td><span className="cell-mono">{r.cluster_id}</span><small>{r.environment.toUpperCase()}{r.live_as_of && ' · Live'}</small></td>
          <td data-label={alerts ? 'Namespace' : 'Owner'}>{alerts ? r.namespace : r.assignment_group || 'Unassigned'}</td>
          <td><Badge kind={r.status === 'firing' ? 'warning' : 'primary'}>{r.status ? r.status === 'firing' ? 'Firing' : 'Acknowledged' : r.state}</Badge>
            {status && <small>{status}</small>}
          </td>
          <td><time dateTime={r.fired_at || r.opened_at} title={r.fired_at || r.opened_at}>{timeAgo(r.fired_at || r.opened_at, r.live_as_of || asOf)}</time></td>
          <td><div className="row-actions">
            <button className="text-action" onClick={() => onRecord(r, true)} aria-label={'Ask OpsPilot about ' + id}><MessageSquare size={14}/>Ask OpsPilot</button>
            {linked.length === 1 ? <button className="text-action" onClick={() => onFinding(linked[0])}><ScanSearch size={14}/>Investigate</button>
              : last?.latest_run_id ? <button className="text-action" onClick={() => onFinding({ ...r, run_id: last.latest_run_id, run_uid: last.latest_run_uid })}><ScanSearch size={14}/>Open saved run</button>
              : run && !records && !error ? <span className="cell-sub">Checking history…</span>
              : run ? <button className="text-action" disabled={!!pending} onClick={() => onRun(r)}><ScanSearch size={14}/>{pending === id ? 'Investigating…' : 'Run investigation'}</button>
              : <button className="text-action" onClick={() => onRecord(r)}>{linked.length ? linked.length + ' findings' : 'View summary'}</button>}
          </div></td>
        </tr>
      })}</tbody>
    </table>
    {!total && <p className="empty-note">No matching {kind}. Adjust the filters or reset the search.</p>}
    <div className="queue-pagination">
      <select aria-label="Rows per page" value={filters.size} onChange={e => update({ size: Number(e.target.value) })}>
        {[5,10,25,50].map(n => <option key={n} value={n}>{n} rows</option>)}
      </select>
      <span>{total ? start + 1 : 0}–{start + visible.length} of {total}</span>
      <button className="icon-btn" disabled={page <= 1} onClick={() => update({ page: page - 1 })} aria-label="Previous page"><ChevronLeft /></button>
      <span>{page} / {pages}</span>
      <button className="icon-btn" disabled={page >= pages} onClick={() => update({ page: page + 1 })} aria-label="Next page"><ChevronRight /></button>
    </div>
  </Card>
}
