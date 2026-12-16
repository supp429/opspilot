import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { Bot, GitPullRequest, Loader2, Play, Server, Ticket } from 'lucide-react'
import { Card, Collapse, EnvTag, Kpi, Meter, Pill, SEV, STATUS, timeAgo } from './ui.jsx'

/* ---------- Overview pieces ---------- */

export function KpiRow({ k }) {
  return (
    <div className="grid grid-cols-2 gap-4 lg:grid-cols-5">
      <Kpi label="Clusters" value={k.clusters} sub={`${k.healthy} healthy · ${k.degraded} degraded · ${k.critical} critical`} />
      <Kpi label="Critical clusters" value={k.critical} tone={k.critical ? 'var(--color-crit)' : undefined} sub="At least one critical alert" />
      <Kpi label="Firing alerts" value={k.firing_alerts} sub={`${k.critical_alerts} critical`} />
      <Kpi label="Open incidents" value={k.open_incidents} sub={`${k.p1_p2_incidents} at P1 or P2`} tone={k.p1_p2_incidents ? 'var(--color-serious)' : undefined} />
      <Kpi label="Nodes not ready" value={k.nodes_not_ready} tone={k.nodes_not_ready ? 'var(--color-warn)' : undefined} sub="Across selected clusters" />
    </div>
  )
}

export function ClusterGrid({ clusters, onPick }) {
  return (
    <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
      {clusters.map((c) => {
        const st = STATUS[c.status]
        return (
          <button key={c.cluster_id} onClick={() => onPick(c.cluster_id)}
            className="group flex flex-col justify-start rounded-xl border border-line bg-surface p-4 text-left transition hover:border-white/20 hover:bg-surface-2">
            <div className="flex items-start justify-between gap-2">
              <div className="min-w-0">
                <div className="flex items-center gap-2"><Server size={15} className="shrink-0 text-ink-3" /><span className="truncate font-mono text-[13px] font-medium">{c.cluster_id}</span></div>
                <div className="mt-1 text-xs text-ink-3">{c.platform} · {c.version}</div>
              </div>
              <EnvTag env={c.environment} />
            </div>
            <div className="mt-3"><Pill meta={st} /></div>
            <div className="mt-4 grid grid-cols-2 gap-x-4 gap-y-3">
              <Meter label="CPU" value={c.cpu_util_pct} />
              <Meter label="Memory" value={c.mem_util_pct} />
            </div>
            <div className="num mt-4 flex flex-wrap gap-x-4 gap-y-1 text-xs text-ink-2">
              <span>{c.node_count - c.nodes_not_ready}/{c.node_count} nodes ready</span>
              <span>{c.critical_alerts} crit · {c.warning_alerts} warn</span>
              {c.degraded_operators > 0 && <span className="text-warn">{c.degraded_operators} operator degraded</span>}
            </div>
            <div className="num mt-2 text-[11px] text-ink-3">API p99 {Math.round(c.api_latency_p99_ms)}ms · etcd commit p99 {c.etcd_commit_p99_ms}ms</div>
          </button>
        )
      })}
    </div>
  )
}

const TIP = { background: '#1c212a', border: '1px solid #262c37', borderRadius: 8, fontSize: 12, color: '#efefef' }

export function AlertTimeline({ data }) {
  const legend = ['critical', 'warning', 'info']
  return (
    <Card title="Alerts fired, last 12 hours"
      right={<div className="flex gap-3 text-xs text-ink-2">{legend.map((s) => (
        <span key={s} className="inline-flex items-center gap-1.5"><span className="h-2 w-2 rounded-sm" style={{ background: SEV[s].color }} />{SEV[s].label}</span>))}</div>}>
      <div className="h-56">
        <ResponsiveContainer>
          <BarChart data={data} margin={{ top: 4, right: 0, left: -24, bottom: 0 }} barCategoryGap="22%">
            <CartesianGrid vertical={false} stroke="#262c37" strokeDasharray="3 3" />
            <XAxis dataKey="hour" tick={{ fill: '#6b7280', fontSize: 11 }} axisLine={false} tickLine={false} />
            <YAxis allowDecimals={false} tick={{ fill: '#6b7280', fontSize: 11 }} axisLine={false} tickLine={false} />
            <Tooltip cursor={{ fill: 'rgba(255,255,255,0.04)' }} contentStyle={TIP} itemStyle={{ color: '#efefef' }} />
            <Bar dataKey="info" name="Info" stackId="a" fill="#338ced" stroke="#161a21" strokeWidth={2} />
            <Bar dataKey="warning" name="Warning" stackId="a" fill="#fbb315" stroke="#161a21" strokeWidth={2} />
            <Bar dataKey="critical" name="Critical" stackId="a" fill="#dc3c3d" stroke="#161a21" strokeWidth={2} radius={[4, 4, 0, 0]} />
          </BarChart>
        </ResponsiveContainer>
      </div>
    </Card>
  )
}

export function ComponentBars({ data }) {
  const rows = Object.entries(data).slice(0, 7)
  const max = Math.max(1, ...rows.map(([, v]) => v))
  return (
    <Card title="Firing alerts by component">
      <div className="space-y-3">
        {rows.map(([k, v]) => (
          <div key={k} className="flex items-center gap-3 text-xs">
            <span className="w-24 shrink-0 capitalize text-ink-2">{k.replace('-', ' ')}</span>
            <div className="h-2 flex-1 rounded-full bg-white/5"><div className="h-2 rounded-full bg-accent" style={{ width: `${(v / max) * 100}%` }} /></div>
            <span className="num w-6 text-right text-ink">{v}</span>
          </div>
        ))}
      </div>
    </Card>
  )
}

/* ---------- Triage ---------- */

export function Finding({ f, asOf, compact }) {
  const sev = SEV[f.severity]
  return (
    <article className="rounded-xl border border-line bg-surface-2/50 p-4" style={{ borderLeft: `3px solid ${sev.color}` }}>
      <div className="flex flex-wrap items-center gap-2">
        <Pill meta={sev} />
        <EnvTag env={f.environment} />
        <span className="font-mono text-xs text-ink-2">{f.cluster_id}</span>
        <span className="ml-auto text-xs text-ink-3">Confidence: <span className="text-ink-2">{f.confidence}</span></span>
      </div>
      <h3 className="mt-2.5 text-[15px] font-semibold leading-snug">{f.title}</h3>
      <p className="mt-1 text-sm text-ink-2">{f.impact}</p>
      {!compact && (
        <>
          <div className="mt-3 text-[11px] font-semibold uppercase tracking-wide text-ink-3">Likely cause</div>
          <p className="mt-1 text-sm text-ink">{f.likely_cause}</p>
          <div className="mt-3"><Collapse label={`Suggested next steps (${f.steps.length})`}>
            <ol className="list-decimal space-y-1.5 pl-5 text-sm text-ink-2">{f.steps.map((s, i) => <li key={i}>{s}</li>)}</ol>
          </Collapse></div>
        </>
      )}
      <div className="mt-3 flex flex-wrap items-center gap-2 text-xs">
        <span className="text-ink-3">First fired {timeAgo(f.first_fired, asOf)}</span>
        <span className="text-ink-3">·</span>
        <span className="text-ink-2">{f.alert_ids.length} alerts</span>
        {f.incident_numbers.map((n) => <span key={n} className="inline-flex items-center gap-1 rounded bg-white/5 px-1.5 py-0.5 font-mono text-[11px]"><Ticket size={11} />{n}</span>)}
        {f.related_changes.map((c) => <span key={c.change_id} title={c.short_description} className="inline-flex items-center gap-1 rounded bg-white/5 px-1.5 py-0.5 font-mono text-[11px] text-warn"><GitPullRequest size={11} />{c.change_id}</span>)}
      </div>
    </article>
  )
}

export function TriagePanel({ triage, loading, onRun, limit }) {
  const list = limit ? triage?.findings.slice(0, limit) : triage?.findings
  return (
    <Card title="Triage agent"
      right={<div className="flex items-center gap-2">
        {triage && <span className="inline-flex items-center gap-1 rounded bg-white/5 px-2 py-0.5 text-[11px] text-ink-2"><Bot size={12} />{triage.engine === 'claude' ? 'Claude' : 'Rules fallback'}</span>}
        <button onClick={onRun} disabled={loading} className="inline-flex items-center gap-1.5 rounded-lg bg-accent px-3 py-1.5 text-xs font-semibold text-white transition hover:brightness-110 disabled:opacity-60">
          {loading ? <Loader2 size={13} className="animate-spin" /> : <Play size={13} />}Run triage
        </button>
      </div>}>
      {triage && <p className="mb-4 text-sm text-ink-2">{triage.summary} <span className="text-ink-3">Read-only. {triage.alerts_considered} firing alerts considered.</span></p>}
      <div className="space-y-3">
        {list?.map((f) => <Finding key={f.id} f={f} asOf={triage.as_of} compact={!!limit} />)}
        {triage && !list?.length && <p className="text-sm text-ink-3">Nothing needs attention.</p>}
      </div>
    </Card>
  )
}

/* ---------- Tables ---------- */

const th = 'px-3 py-2 text-left text-[11px] font-semibold uppercase tracking-wide text-ink-3'
const td = 'px-3 py-2.5 text-sm'

export function AlertsTable({ rows, asOf }) {
  return (
    <Card>
      <div className="-mx-2 overflow-x-auto">
        <table className="w-full min-w-[760px]">
          <thead><tr className="border-b border-line"><th className={th}>Severity</th><th className={th}>Alert</th><th className={th}>Cluster</th><th className={th}>Namespace</th><th className={th}>Summary</th><th className={th}>Fired</th></tr></thead>
          <tbody>{rows.map((a) => (
            <tr key={a.alert_id} className="border-b border-line/60 last:border-0 hover:bg-white/[0.02]">
              <td className={td}><Pill meta={SEV[a.severity]} /></td>
              <td className={`${td} font-medium`}>{a.alertname}</td>
              <td className={`${td} font-mono text-xs text-ink-2`}>{a.cluster_id}</td>
              <td className={`${td} font-mono text-xs text-ink-2`}>{a.namespace}</td>
              <td className={`${td} max-w-sm text-ink-2`}>{a.summary}</td>
              <td className={`${td} num whitespace-nowrap text-ink-3`}>{timeAgo(a.fired_at, asOf)}</td>
            </tr>))}
          </tbody>
        </table>
        {!rows.length && <p className="p-4 text-sm text-ink-3">No alerts match.</p>}
      </div>
    </Card>
  )
}

const PRI = { 1: ['P1', 'var(--color-crit)'], 2: ['P2', 'var(--color-serious)'], 3: ['P3', 'var(--color-warn)'], 4: ['P4', 'var(--color-info)'] }

export function IncidentsTable({ rows, asOf }) {
  return (
    <Card>
      <div className="-mx-2 overflow-x-auto">
        <table className="w-full min-w-[760px]">
          <thead><tr className="border-b border-line"><th className={th}>Number</th><th className={th}>Priority</th><th className={th}>State</th><th className={th}>Description</th><th className={th}>Cluster</th><th className={th}>Assigned</th><th className={th}>Opened</th></tr></thead>
          <tbody>{rows.map((i) => {
            const [p, c] = PRI[i.priority] || ['P?', '#999']
            return (
              <tr key={i.incident_number} className="border-b border-line/60 last:border-0 hover:bg-white/[0.02]">
                <td className={`${td} font-mono text-xs`}>{i.incident_number}</td>
                <td className={td}><span className="rounded px-1.5 py-0.5 text-xs font-bold" style={{ color: c, background: `color-mix(in srgb, ${c} 15%, transparent)` }}>{p}</span></td>
                <td className={`${td} text-ink-2`}>{i.state}</td>
                <td className={`${td} max-w-sm`}>{i.short_description}</td>
                <td className={`${td} font-mono text-xs text-ink-2`}>{i.cluster_id}</td>
                <td className={`${td} text-ink-2`}>{i.assignment_group || <span className="text-ink-3">Unassigned</span>}</td>
                <td className={`${td} num whitespace-nowrap text-ink-3`}>{timeAgo(i.opened_at, asOf)}</td>
              </tr>)
          })}</tbody>
        </table>
        {!rows.length && <p className="p-4 text-sm text-ink-3">No open incidents.</p>}
      </div>
    </Card>
  )
}
