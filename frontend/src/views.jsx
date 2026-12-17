import { Bell, Cpu, Server, Ticket } from 'lucide-react'
import { Bar, BarChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { Badge, Card, CardAction, Marker, Sev, SEV, STATUS, timeAgo } from './ui.jsx'

/* ---------- KPI cards (Adminator kpi-card) ---------- */

function Kpi({ tone, icon: Icon, label, value, unit, pill, pillKind, compare, onClick }) {
  return (
    <article className={`kpi-card c-${tone}`} onClick={onClick} role="button" tabIndex={0}
      onKeyDown={(e) => (e.key === 'Enter' || e.key === ' ') && onClick()} style={{ cursor: 'pointer' }}>
      <div className="kpi-top">
        <div className="kpi-identity">
          <div className={`kpi-icon ${tone}`}><Icon size={18} /></div>
          <div className="kpi-label">{label}</div>
        </div>
        <span className={`kpi-pill ${pillKind}`}>{pill}</span>
      </div>
      <div className="kpi-value">{value}{unit && <sup>{unit}</sup>}</div>
      <div className="kpi-compare">{compare}</div>
    </article>
  )
}

export function KpiGrid({ k, onNav }) {
  return (
    <section className="kpi-grid col-12" aria-label="Key metrics">
      <Kpi tone="danger" icon={Server} label="Critical clusters" value={k.critical} unit={`/${k.clusters}`}
        pill={k.critical ? 'attention' : 'healthy'} pillKind={k.critical ? 'down' : 'up'}
        compare={<>Degraded <strong>{k.degraded}</strong> · Healthy <strong>{k.healthy}</strong></>} onClick={() => onNav('alerts')} />
      <Kpi tone="primary" icon={Bell} label="Firing alerts" value={k.firing_alerts}
        pill={`${k.critical_alerts} critical`} pillKind={k.critical_alerts ? 'down' : 'up'}
        compare={<>Warning or info <strong>{k.firing_alerts - k.critical_alerts}</strong></>} onClick={() => onNav('alerts')} />
      <Kpi tone="purple" icon={Ticket} label="Open incidents" value={k.open_incidents}
        pill={`${k.p1_p2_incidents} P1/P2`} pillKind={k.p1_p2_incidents ? 'down' : 'flat'}
        compare={<>P3 or lower <strong>{k.open_incidents - k.p1_p2_incidents}</strong></>} onClick={() => onNav('incidents')} />
      <Kpi tone="success" icon={Cpu} label="Nodes not ready" value={k.nodes_not_ready}
        pill={k.nodes_not_ready ? 'check' : 'all ready'} pillKind={k.nodes_not_ready ? 'info' : 'up'}
        compare={<>Clusters checked <strong>{k.clusters}</strong></>} onClick={() => onNav('alerts')} />
    </section>
  )
}

/* ---------- Clusters (Adminator sv-regions) ---------- */

const ORDER = { critical: 0, degraded: 1, healthy: 2 }

export function Clusters({ clusters, onPick, onAll }) {
  const rows = [...clusters].sort((a, b) => ORDER[a.status] - ORDER[b.status] || b.critical_alerts - a.critical_alerts || a.cluster_id.localeCompare(b.cluster_id))
  const total = Math.max(1, rows.reduce((n, c) => n + c.critical_alerts + c.warning_alerts, 0))
  return (
    <Card eyebrow="Environments" title="Clusters" caption={`${rows.length} clusters · bars show each cluster's share of critical and warning alerts`}
      action={<CardAction onClick={onAll}>View alerts</CardAction>}>
      <div className="sv-regions">
        {rows.map((c) => {
          const n = c.critical_alerts + c.warning_alerts
          const pct = (n / total) * 100
          const st = STATUS[c.status]
          return (
            <a key={c.cluster_id} className="sv-region" href={`#alerts/${c.cluster_id}`} onClick={(e) => { e.preventDefault(); onPick(c.cluster_id) }}>
              <div className="sv-region-head"><Marker color={st.color} />{c.cluster_id} <span className="cell-sub" style={{ marginLeft: 'auto' }}>{c.environment.toUpperCase()}</span></div>
              <div className="sv-region-value">{n}<span className="pct">{pct.toFixed(1)}%</span></div>
              <div className="sv-region-bar" aria-hidden="true"><div className="sv-region-bar-fill" style={{ width: `${Math.max(pct, n ? 2 : 0)}%`, background: st.color }} /></div>
              <div className="cell-sub">{st.label} · {c.node_count - c.nodes_not_ready}/{c.node_count} nodes ready</div>
            </a>
          )
        })}
      </div>
    </Card>
  )
}

/* ---------- Triage ---------- */

function Finding({ f, asOf, full }) {
  const sev = SEV[f.severity]
  return (
    <article className="finding">
      <Marker color={sev.color} />
      <div>
        <div className="finding-title">{f.title}<Badge kind={sev.badge}>{sev.label}</Badge></div>
        <div className="finding-meta">{f.cluster_id} · {f.environment} · first fired {timeAgo(f.first_fired, asOf)} · {f.alert_ids.length} alerts · {f.confidence} confidence</div>
        <p className="finding-impact">{f.impact}</p>
        {full && (
          <>
            <div className="finding-block"><span className="eyebrow">Likely cause</span><p>{f.likely_cause}</p></div>
            <div className="finding-block"><span className="eyebrow">Next steps</span><ol>{f.steps.map((s, i) => <li key={i}>{s}</li>)}</ol></div>
          </>
        )}
        {(f.incident_numbers.length > 0 || (full && f.related_changes.length > 0)) && (
          <div className="finding-refs">
            {f.incident_numbers.map((n) => <Badge key={n} kind="purple">{n}</Badge>)}
            {full && f.related_changes.map((c) => <Badge key={c.change_id} kind="warning" title={c.short_description}>{c.change_id}</Badge>)}
          </div>
        )}
      </div>
    </article>
  )
}

export function Triage({ triage, limit, onMore }) {
  const list = limit ? triage?.findings.slice(0, limit) : triage?.findings
  const engine = triage?.engine === 'claude' ? 'Analysis by Claude' : 'Rules-based analysis'
  return (
    <Card eyebrow="Agent" title="Needs attention"
      caption={triage ? `${triage.findings.length} findings · ${engine} · read-only` : undefined}
      action={limit && triage?.findings.length > limit ? <CardAction onClick={onMore}>All findings</CardAction> : null}>
      <div className="findings">
        {list?.map((f) => <Finding key={f.id} f={f} asOf={triage.as_of} full={!limit} />)}
        {triage && !list?.length && <p className="empty-note">Nothing needs attention.</p>}
      </div>
    </Card>
  )
}

/* ---------- Alerts and incidents ---------- */

export function ActivityChart({ data }) {
  const tick = { fill: 'var(--t-light)', fontSize: 11 }
  return (
    <Card eyebrow="Activity" title="Last 12 hours" caption="Currently firing alerts by start hour and severity"
      action={<div className="sev" style={{ gap: 14, fontSize: 12, color: 'var(--t-muted)' }}>{['critical', 'warning', 'info'].map((s) => <Sev key={s} meta={SEV[s]} />)}</div>}>
      <div className="chart-box">
        <ResponsiveContainer>
          <BarChart data={data} margin={{ top: 4, right: 0, left: -28, bottom: 0 }} barCategoryGap="30%">
            <XAxis dataKey="hour" tick={tick} axisLine={false} tickLine={false} interval={1} />
            <YAxis allowDecimals={false} tickCount={4} tick={tick} axisLine={{ stroke: 'var(--border)' }} tickLine={false} />
            <Tooltip cursor={{ fill: 'var(--bg-hover)' }} contentStyle={{ background: 'var(--bg-card)', border: '1px solid var(--border)', borderRadius: 10, fontSize: 12, color: 'var(--t-base)', boxShadow: 'var(--shadow-lg)' }} />
            <Bar dataKey="info" name="Info" stackId="a" fill="var(--t-light)" stroke="var(--bg-card)" strokeWidth={2} />
            <Bar dataKey="warning" name="Warning" stackId="a" fill="var(--warning)" stroke="var(--bg-card)" strokeWidth={2} />
            <Bar dataKey="critical" name="Critical" stackId="a" fill="var(--danger)" stroke="var(--bg-card)" strokeWidth={2} radius={[4, 4, 0, 0]} />
          </BarChart>
        </ResponsiveContainer>
      </div>
    </Card>
  )
}

export function AlertsTable({ rows, asOf }) {
  const firing = rows.filter((a) => a.status === 'firing').length
  const acknowledged = rows.filter((a) => a.status === 'acknowledged').length
  return (
    <Card eyebrow="Monitoring" title="Active alerts" caption={`${rows.length} active · ${firing} firing · ${acknowledged} acknowledged · newest first`}>
      <div style={{ overflowX: 'auto' }}>
        <table className="table">
          <thead><tr><th scope="col">Severity</th><th scope="col">Status</th><th scope="col">Alert</th><th scope="col">Cluster</th><th scope="col">Namespace</th><th scope="col" style={{ textAlign: 'end' }}>Fired</th></tr></thead>
          <tbody>{rows.map((a) => (
            <tr key={a.alert_id}>
              <td><Sev meta={SEV[a.severity]} /></td>
              <td><Badge kind={a.status === 'firing' ? 'warning' : 'info'}>{a.status === 'firing' ? 'Firing' : 'Acknowledged'}</Badge></td>
              <td className="cell-name">{a.alertname}<div className="cell-sub">{a.summary}</div></td>
              <td className="cell-mono" style={{ whiteSpace: 'nowrap' }}>{a.cluster_id}</td>
              <td className="cell-mono">{a.namespace}</td>
              <td className="cell-date" style={{ textAlign: 'end', whiteSpace: 'nowrap' }}>{timeAgo(a.fired_at, asOf)}</td>
            </tr>))}
          </tbody>
        </table>
        {!rows.length && <p className="empty-note">No alerts match.</p>}
      </div>
    </Card>
  )
}

const PRI = { 1: 'danger', 2: 'danger', 3: 'warning', 4: 'info' }

export function IncidentsTable({ rows, asOf }) {
  return (
    <Card eyebrow="ServiceNow data" title="Open incidents" caption={`${rows.length} open, highest priority first`}>
      <div style={{ overflowX: 'auto' }}>
        <table className="table">
          <thead><tr><th scope="col">Number</th><th scope="col">Priority</th><th scope="col">Description</th><th scope="col">State</th><th scope="col">Assigned</th><th scope="col" style={{ textAlign: 'end' }}>Opened</th></tr></thead>
          <tbody>{rows.map((i) => (
            <tr key={i.incident_number}>
              <td className="cell-mono">{i.incident_number}</td>
              <td><Badge kind={PRI[i.priority] || 'info'}>P{i.priority}</Badge></td>
              <td className="cell-name">{i.short_description}<div className="cell-sub cell-mono">{i.cluster_id}</div></td>
              <td>{i.state}</td>
              <td>{i.assignment_group || <span className="cell-sub">Unassigned</span>}</td>
              <td className="cell-date" style={{ textAlign: 'end', whiteSpace: 'nowrap' }}>{timeAgo(i.opened_at, asOf)}</td>
            </tr>))}
          </tbody>
        </table>
        {!rows.length && <p className="empty-note">No open incidents.</p>}
      </div>
    </Card>
  )
}
