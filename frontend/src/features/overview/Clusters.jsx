import { MessageSquare } from 'lucide-react'
import { Card } from '../../components/Card.jsx'
import { Sev, STATUS } from '../../components/Status.jsx'
import { EnvironmentSwitch } from './EnvironmentSwitch.jsx'

export function ClusterHealth({ k }) {
  const unhealthy = k.critical + k.degraded
  const percent = k.clusters ? k.healthy / k.clusters * 100 : 0
  return <Card className="overview-health" eyebrow="Fleet status" title="Clusters" caption="Across all environments">
    <div className="health-graphic">
      <div className="health-ring" role="img" aria-label={`${k.clusters} clusters: ${k.healthy} healthy, ${unhealthy} unhealthy`} style={{ background: k.clusters ? `conic-gradient(var(--success) 0% ${percent}%, var(--danger) ${percent}% 100%)` : 'var(--border)' }}>
        <div><strong>{k.clusters}</strong><span>Total clusters</span></div>
      </div>
      <div className="health-legend"><div><Sev meta={STATUS.healthy} /><strong>{k.healthy}</strong></div><div><Sev meta={{ label: 'Unhealthy', color: 'var(--danger)' }} /><strong className={unhealthy ? 'critical-text' : ''}>{unhealthy}</strong></div></div>
    </div>
    <p className="card-footnote"><span className={k.critical ? 'critical-text' : ''}>{k.critical} critical</span> · {k.degraded} degraded</p>
  </Card>
}

export function ClusterTable({ clusters, env, onEnv, onNav, onAsk }) {
  const order = { critical: 0, degraded: 1, healthy: 2 }
  const rows = clusters.filter((c) => c.environment === env).sort((a, b) => order[a.status] - order[b.status] || b.critical_alerts - a.critical_alerts || a.cluster_id.localeCompare(b.cluster_id))
  return <Card title="Cluster health" eyebrow="Environment" caption={`${rows.length} ${env} clusters · Environment filter applies to this table only.`} action={<EnvironmentSwitch env={env} onChange={onEnv} label="Cluster environment" />}>
    <div className="table-scroll"><table className="table cluster-table"><thead><tr><th scope="col">Cluster</th><th scope="col">Status</th><th scope="col">Firing alerts</th><th scope="col">Nodes not ready</th><th scope="col">Degraded operators</th><th scope="col"><span className="sr-only">Actions</span></th></tr></thead>
      <tbody>{rows.map((c) => <tr key={c.cluster_id}>
        <td><button className="cluster-link" onClick={() => onNav('alerts', c.cluster_id)}>{c.cluster_id}</button><div className="cell-sub">{c.platform} · {c.region}</div></td>
        <td><Sev meta={STATUS[c.status]} /></td>
        <td><strong className={c.critical_alerts ? 'critical-text' : ''}>{c.firing_alerts}</strong><div className={`cell-sub${c.critical_alerts ? ' critical-text' : ''}`}>{c.critical_alerts} critical</div></td>
        <td><strong className={c.nodes_not_ready ? 'critical-text' : ''}>{c.nodes_not_ready}</strong><span className="cell-sub"> / {c.node_count}</span></td>
        <td>{c.degraded_operators}</td>
        <td><button className="text-action" aria-label={`Ask about ${c.cluster_id}`} onClick={() => onAsk(`Summarize health for ${c.cluster_id}`, c.cluster_id)}><MessageSquare size={15} /> Ask</button></td>
      </tr>)}</tbody></table></div>
    {!rows.length && <p className="empty-note">No clusters in this environment.</p>}
  </Card>
}
