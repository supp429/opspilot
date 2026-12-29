import { Activity, ChevronDown, Layers, MessageSquare } from 'lucide-react'
import { Card } from '../../components/Card.jsx'
import { Sev, STATUS } from '../../components/Status.jsx'
import { environments } from './EnvironmentSwitch.jsx'

const statusOrder = { critical: 0, degraded: 1, healthy: 2 }

export function groupClusters(clusters) {
  return environments.map(env => {
    const rows = clusters.filter(c => c.environment === env.id).sort((a, b) =>
      statusOrder[a.status] - statusOrder[b.status] || b.critical_alerts - a.critical_alerts ||
      a.cluster_id.localeCompare(b.cluster_id))
    const counts = { critical: 0, degraded: 0, healthy: 0 }
    for (const row of rows) counts[row.status]++
    return { ...env, rows, counts }
  })
}

export function ClusterHealth({ k, groups }) {
  const unhealthy = k.critical + k.degraded
  const ring = k.clusters ? {
    '--critical-end': k.critical / k.clusters * 100 + '%',
    '--unhealthy-end': unhealthy / k.clusters * 100 + '%',
  } : { background: 'var(--border)' }
  return <Card className="overview-health" title={<><Activity />Fleet health</>}
    action={<span className="health-total">{unhealthy} unhealthy</span>}>
    <div className="health-graphic">
      <div className="health-ring" role="img" aria-label={`${k.clusters} clusters: ${k.healthy} healthy, ${unhealthy} unhealthy`} style={ring}>
        <div><strong>{k.clusters}</strong><span>Total clusters</span></div>
      </div>
      <div className="health-legend">
        {Object.entries(STATUS).map(([status, meta]) => <div key={status}>
          <Sev meta={meta} /><strong className={status === 'critical' && k.critical ? 'critical-text' : ''}>{k[status]}</strong>
        </div>)}
      </div>
    </div>
    <div className="health-environments">
      {groups.map(({ id, short, counts, rows }) => {
        const description = `${counts.critical} critical, ${counts.degraded} degraded, ${counts.healthy} healthy`
        return <div key={id}>
          <div>{short}<strong>{rows.length}</strong></div>
          <div className="health-bar" role="img" title={description} aria-label={short + ' · ' + description}>
            {Object.entries(counts).map(([status, count]) => count > 0 &&
              <span key={status} style={{ flex: count, background: STATUS[status].color }} />)}
          </div>
        </div>
      })}
    </div>
  </Card>
}

function ClusterRow({ cluster: c, onNav, onAsk }) {
  return <tr>
    <td className="cluster-name">
      <button className="cluster-link" title={'View active alerts for ' + c.cluster_id} onClick={() => onNav('alerts', c.cluster_id)}>{c.cluster_id}</button>
      <div className="cell-sub">{c.platform} · {c.region}</div>
    </td>
    <td className="cluster-status"><Sev meta={STATUS[c.status]} /></td>
    <td>
      <span className="mobile-metric" aria-hidden="true">Firing alerts</span>
      <strong>{c.firing_alerts}</strong>
      {c.critical_alerts > 0 && <span className="critical-text"> {c.critical_alerts} critical</span>}
    </td>
    <td>
      <span className="mobile-metric" aria-hidden="true">Unready nodes</span>
      <strong className={c.nodes_not_ready ? 'critical-text' : ''}>{c.nodes_not_ready}</strong>
      <span className="cell-sub"> / {c.node_count}</span>
    </td>
    <td><span className="mobile-metric" aria-hidden="true">Degraded operators</span>{c.degraded_operators}</td>
    <td className="cluster-ask">
      <button className="text-action" aria-label={`Ask about ${c.cluster_id}`} onClick={() => onAsk(`Summarize health for ${c.cluster_id}`, c.cluster_id)}>
        <MessageSquare size={14} />Ask
      </button>
    </td>
  </tr>
}

export function ClusterTable({ groups, onNav, onAsk }) {
  return <Card className="overview-clusters" title={<><Layers />Clusters</>}>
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
        <tbody>{rows.map(c => <ClusterRow key={c.cluster_id} cluster={c} onNav={onNav} onAsk={onAsk} />)}</tbody>
      </table> : <p className="empty-note">No clusters in this environment.</p>}
    </details>)}
  </Card>
}
