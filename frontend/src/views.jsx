import { Bar, BarChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { Badge, Card, CardAction, Marker, Sev, SEV, timeAgo } from './ui.jsx'

/* ---------- Triage ---------- */

function Finding({ f, asOf, full, onAsk }) {
  const sev = SEV[f.severity]
  return (
    <article className="finding">
      <Marker color={sev.color} />
      <div>
        <div className="finding-title">{f.title}<Badge kind={sev.badge}>{sev.label}</Badge></div>
        <div className="finding-meta">{f.cluster_id} · {f.environment} · first fired {timeAgo(f.first_fired, asOf)} · {f.alert_ids.length} alerts · {f.confidence} confidence</div>
        <p className="finding-impact">{f.impact}</p>
        {onAsk && <button className="text-action finding-ask" onClick={() => onAsk(`Explain triage and next steps for ${f.cluster_id}`, f.cluster_id)}>Ask about this finding</button>}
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

export function Triage({ triage, limit, onMore, onAsk }) {
  const list = limit ? triage?.findings.slice(0, limit) : triage?.findings
  const engine = triage?.engine === 'claude' ? 'Analysis by Claude' : 'Rules-based analysis'
  return (
    <Card eyebrow="Agent" title="Needs attention"
      caption={triage ? `${triage.findings.length} findings · ${engine} · read-only` : undefined}
      action={limit && triage?.findings.length > limit ? <CardAction onClick={onMore}>All findings</CardAction> : null}>
      <div className="findings">
        {list?.map((f) => <Finding key={f.id} f={f} asOf={triage.as_of} full={!limit} onAsk={onAsk} />)}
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
