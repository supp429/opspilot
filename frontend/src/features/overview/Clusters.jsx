import { Activity, ChevronDown, Layers, MessageSquare } from 'lucide-react'
import { LiveCheckout } from './LiveCheckout.jsx'
import { Badge } from '../../components/Badge.jsx'
import { Card } from '../../components/Card.jsx'
import { Sev, STATUS } from '../../components/Status.jsx'
import { environments } from './EnvironmentSwitch.jsx'

const statusOrder = { critical: 0, degraded: 1, healthy: 2, unknown: 3 }
const unknown = { label: 'Unknown', color: 'var(--t-light)' }

export function groupClusters(clusters) {
  return environments.map(env => {
    const rows = clusters.filter(c => c.environment === env.id).sort((a, b) =>
      statusOrder[a.status] - statusOrder[b.status] || b.critical_alerts - a.critical_alerts ||
      a.cluster_id.localeCompare(b.cluster_id))
    const counts = { critical: 0, degraded: 0, healthy: 0 }
    for (const row of rows) counts[row.status] = (counts[row.status] ?? 0) + 1
    return { ...env, rows, counts }
  })
}

export function ClusterHealth({ k, groups, onNav }) {
  const open = filters => onNav('clusters', null, null, { filters })
  const known = k.clusters - (k.unknown || 0)
  const unhealthy = k.critical + k.degraded
  const ring = k.clusters ? {
    '--known-end': (k.clusters - (k.unknown || 0)) / k.clusters * 100 + '%',
    '--critical-end': k.critical / k.clusters * 100 + '%',
    '--unhealthy-end': unhealthy / k.clusters * 100 + '%',
  } : { background: 'var(--border)' }
  return <Card className="overview-health" title={<><Activity />Fleet health</>}
    action={<button className="health-total" onClick={() => open({ status: 'unhealthy' })}>{unhealthy} unhealthy</button>}>
    <div className="health-graphic">
      <div className="health-ring" role="img" aria-label={`${k.clusters} clusters: ${k.healthy} healthy, ${unhealthy} unhealthy` + (k.unknown ? `, ${k.unknown} unknown` : '')} style={ring}>
        <div title="Confirmed healthy clusters as a share of the fleet"><strong>{known ? Math.round(k.healthy / k.clusters * 100) + '%' : '—'}</strong><span>Healthy</span></div>
      </div>
      <div className="health-legend">
        {Object.entries({ ...STATUS, ...(k.unknown ? { unknown } : {}) }).map(([status, meta]) =>
          <button key={status} onClick={() => open({ status })}>
            <Sev meta={meta} /><strong className={status === 'critical' && k.critical ? 'critical-text' : ''}>{k[status]}</strong>
          </button>)}
      </div>
    </div>
    <div className="health-environments">
      {groups.map(({ id, short, counts, rows }) => {
        const description = `${counts.critical} critical, ${counts.degraded} degraded, ${counts.healthy} healthy` + (counts.unknown ? `, ${counts.unknown} unknown` : '')
        return <button key={id} onClick={() => open({ env: id })}>
          <div>{short}<strong>{rows.length}</strong></div>
          <div className="health-bar" role="img" title={description} aria-label={short + ' · ' + description}>
            {Object.entries(counts).map(([status, count]) => count > 0 &&
              <span key={status} style={{ flex: count, background: (STATUS[status] ?? unknown).color }} />)}
          </div>
        </button>
      })}
    </div>
  </Card>
}

function ClusterRow({ cluster: c, live, onNav, onAsk }) {
  return <tr>
    <td className="cluster-name">
      <button className="cluster-link" title={'View active alerts for ' + c.cluster_id} onClick={() => onNav('alerts', c.cluster_id)}>{c.cluster_id}</button>
      {live && <Badge>Live</Badge>}
      <div className="cell-sub">{c.platform} · {c.region}</div>
    </td>
    <td className="cluster-status"><Sev meta={STATUS[c.status] ?? unknown} />
      {live && <div className="cell-sub">Pull alerts only</div>}</td>
    <td>
      <span className="mobile-metric" aria-hidden="true">Firing alerts</span>
      <strong>{c.firing_alerts}</strong>
      {c.critical_alerts > 0 && <span className="critical-text"> {c.critical_alerts} critical</span>}
    </td>
    <td>
      <span className="mobile-metric" aria-hidden="true">Unready nodes</span>
      {c.node_count == null ? 'Out of scope' : <>
        <strong className={c.nodes_not_ready ? 'critical-text' : ''}>{c.nodes_not_ready}</strong>
        <span className="cell-sub"> / {c.node_count}</span>
      </>}
    </td>
    <td><span className="mobile-metric" aria-hidden="true">Degraded operators</span>{c.degraded_operators ?? 'Out of scope'}</td>
    <td className="cluster-ask">
      <button className="text-action" aria-label={`Ask about ${c.cluster_id}`} onClick={() => onAsk(`Summarize health for ${c.cluster_id}`, c.cluster_id)}>
        <MessageSquare size={14} />Ask
      </button>
    </td>
  </tr>
}

export function Clusters({ overview, live, alerts, triage, onRefreshLive, filters = {}, onNav, onAsk }) {
  const { status, env } = filters
  const groups = groupClusters(overview.clusters.filter(c => !status || (status === 'unhealthy'
    ? ['critical', 'degraded'].includes(c.status) : c.status === status))).filter(g => !env || g.id === env)
  const lab = overview.lab ? { overview, alerts, triage } : live
  const showLab = lab && (lab.error || groups.some(g => g.rows.some(c => c.live_as_of || overview.lab)))
  return <div className={'cluster-page col-12' + (showLab ? ' has-live' : '')}>
    {showLab && <LiveCheckout live={lab} onNav={onNav} onAsk={onAsk} onRefresh={overview.lab ? null : onRefreshLive} />}
    <ClusterTable groups={groups} lab={overview.lab} onNav={onNav} onAsk={onAsk} filter={status || env}/>
  </div>
}

export function ClusterTable({ groups, lab, filter, onNav, onAsk }) {
  return <Card className="overview-clusters" title={<><Layers />Clusters</>}
    action={filter && <button className="text-action" onClick={() => onNav('clusters')}>Clear {filter} filter</button>}>
    {groups.map(({ id, label, rows, counts }) => <details key={id} open className="cluster-group">
      <summary>
        <ChevronDown size={16} />
        <span>{label}</span>
        <span className="section-count">{rows.length}</span>
        <span className="cluster-breakdown">
          {Object.entries(counts).map(([status, count]) => count > 0 && <span key={status}
            className={status === 'critical' ? 'critical-text' : ''}>{count} {status}</span>)}
        </span>
      </summary>
      {rows.length ? <table className="table cluster-table" aria-label={label + ' clusters'}>
        <thead><tr>
          <th scope="col">Cluster</th>
          <th scope="col">Status</th>
          <th scope="col">Firing alerts</th>
          <th scope="col">Nodes<br />not ready</th>
          <th scope="col">Degraded<br />operators</th>
          <th scope="col"><span className="sr-only">Actions</span></th>
        </tr></thead>
        <tbody>{rows.map(c => <ClusterRow key={c.cluster_id} cluster={c} live={Boolean(lab || c.live_as_of)} onNav={onNav} onAsk={onAsk} />)}</tbody>
      </table> : <p className="empty-note">No clusters in this environment.</p>}
    </details>)}
  </Card>
}
