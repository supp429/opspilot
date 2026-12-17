import { ArrowLeft, ArrowRight, MessageSquare, ShieldCheck, Sparkles } from 'lucide-react'
import { useState } from 'react'
import { Badge, Card, CardAction, Sev, SEV, STATUS } from './ui.jsx'

const ENVIRONMENTS = [['prod', 'Prod'], ['test', 'Test'], ['dev', 'Dev']]
function EnvironmentSwitch({ env, onChange, includeAll = false, label = 'Environment' }) {
  const choices = includeAll ? [['all', 'All'], ...ENVIRONMENTS] : ENVIRONMENTS
  return <div className="env-switch" role="group" aria-label={label}>
    {choices.map(([id, name]) => <button key={id} type="button" aria-pressed={env === id} onClick={() => onChange(id)}>{name}</button>)}
  </div>
}

export function AssistantLauncher({ onAsk }) {
  const [question, setQuestion] = useState('')
  return <section className="assistant-launcher col-12" aria-label="Ask OpsPilot">
    <div className="assistant-intro"><span className="assistant-symbol"><Sparkles size={22} /></span><div><h2>Ask OpsPilot</h2><p>Explore health, incidents and triage with your read-only assistant.</p></div></div>
    <form onSubmit={(e) => { e.preventDefault(); if (question.trim()) { onAsk(question.trim()); setQuestion('') } }}>
      <label className="sr-only" htmlFor="overview-question">Ask about your environment</label>
      <input id="overview-question" value={question} onChange={(e) => setQuestion(e.target.value)} maxLength={2000} placeholder="What needs my attention?" />
      <button className="btn btn--primary" type="submit" disabled={!question.trim()}><ArrowRight size={17} /><span className="sr-only">Send question</span></button>
    </form>
    <div className="prompt-links"><button onClick={() => onAsk('Summarize cluster health')}>Cluster health</button><button onClick={() => onAsk('Which incidents are most urgent?')}>Urgent incidents</button><button onClick={() => onAsk('Which CVEs need review?')}>CVE triage</button></div>
  </section>
}

function ClusterHealth({ k }) {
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

function IncidentSummary({ incidents, onNav, onAsk }) {
  const rows = [...incidents].sort((a, b) => a.priority - b.priority || a.opened_at.localeCompare(b.opened_at))
  return <Card className="overview-incidents" eyebrow="Incident queue · All environments" title="Open incidents" action={<CardAction onClick={() => onNav('incidents')}>View all</CardAction>}>
    <div className="incident-total"><strong className={rows.some((r) => r.priority <= 2) ? 'critical-text' : ''}>{rows.length}</strong><span>{rows.filter((r) => r.priority <= 2).length} at P1 / P2</span></div>
    <ol className="incident-preview" aria-label="Incidents by priority">
      {rows.slice(0, 4).map((r) => <li key={r.incident_number}>
        <Badge kind={r.priority <= 2 ? 'danger' : 'warning'}>P{r.priority}</Badge>
        <button onClick={() => onAsk(`Tell me about incident ${r.incident_number}`, r.cluster_id)}><span>{r.short_description}</span><small>{r.incident_number} · {r.cluster_id}</small></button>
      </li>)}
    </ol>
    {!rows.length && <p className="empty-note">No open incidents.</p>}
    {rows.length > 4 && <p className="card-footnote">Showing the 4 highest priority incidents.</p>}
  </Card>
}

function Attention({ triage, onAsk, onNav }) {
  const [index, setIndex] = useState(0)
  const [env, setEnv] = useState('all')
  const findings = (triage?.findings ?? []).filter((f) => env === 'all' || f.environment === env)
  const current = Math.min(index, Math.max(0, findings.length - 1))
  const f = findings[current]
  const controls = <div className="attention-controls">
    <button type="button" className="icon-btn" aria-label="Previous finding" disabled={findings.length < 2} onClick={() => setIndex((current - 1 + findings.length) % findings.length)}><ArrowLeft size={16} /></button>
    <span>{findings.length ? current + 1 : 0} / {findings.length}</span>
    <button type="button" className="icon-btn" aria-label="Next finding" disabled={findings.length < 2} onClick={() => setIndex((current + 1) % findings.length)}><ArrowRight size={16} /></button>
  </div>
  return <Card className="overview-attention" eyebrow="Triage agent" title="Needs immediate attention" action={controls}>
    <div className="attention-scope"><EnvironmentSwitch env={env} onChange={(next) => { setEnv(next); setIndex(0) }} includeAll label="Attention environment" /></div>
    <div className="attention-body" aria-live="polite" aria-atomic="true">
      {f ? <><div className="attention-meta"><Badge kind={SEV[f.severity].badge}>{SEV[f.severity].label}</Badge><span className="cell-mono">{f.cluster_id}</span></div><h3>{f.title}</h3><p>{f.impact}</p><div className="card-footnote">{f.alert_ids.length} related alerts · {f.confidence} confidence</div></> : <p className="empty-note">No findings need attention.</p>}
    </div>
    <div className="attention-footer"><span className="cell-sub">{triage?.engine === 'claude' ? 'Claude analysis' : 'Rules-based analysis'}</span>{f && <button className="card-action" onClick={() => onAsk(`Explain triage and next steps for ${f.cluster_id}`, f.cluster_id)}><MessageSquare size={15} /> Ask about this</button>}</div>
    <button className="text-action" onClick={() => onNav('triage')}>View all triage findings <ArrowRight size={14} /></button>
  </Card>
}

function ClusterTable({ clusters, env, onEnv, onNav, onAsk }) {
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

const CVE_SEVERITY = { critical: SEV.critical, high: { label: 'High', color: 'var(--danger)' }, medium: { label: 'Medium', color: 'var(--warning)' }, low: { label: 'Low', color: 'var(--primary)' } }

export function Vulnerabilities({ rows, onAsk }) {
  const count = new Set(rows.map((r) => r.advisory_id)).size
  return <Card eyebrow="Security watch · All environments" title="CVEs to review" caption={`${count} advisories · ${rows.length} simulated cluster matches`} action={<Badge kind="info"><ShieldCheck size={13} /> Official feed snapshot</Badge>}>
    <p className="cve-notice">Real Kubernetes advisories. Cluster matches and triage statuses are simulated; exposure is unverified. <a href="https://kubernetes.io/docs/reference/issues-security/official-cve-feed/" target="_blank" rel="noopener noreferrer">View official feed</a></p>
    <div className="cve-list">{rows.map((r) => <article className="cve-item" key={`${r.advisory_id}-${r.cluster_id}`}>
      <div className="cve-heading"><a href={r.source_url} target="_blank" rel="noopener noreferrer" className="cell-mono">{r.advisory_id}</a><Sev meta={CVE_SEVERITY[r.severity]} /></div>
      <div><h3>{r.title}</h3><p className="cell-sub">{r.component} · {r.cluster_id}</p><p className="cve-step">{r.next_step}</p></div>
      <div className="cve-triage"><Badge kind={r.triage_status === 'Needs triage' ? 'warning' : 'primary'}>{r.triage_status}</Badge><button className="text-action" onClick={() => onAsk(`Triage ${r.advisory_id} for ${r.cluster_id}`, r.cluster_id)}>Ask about impact <ArrowRight size={14} /></button></div>
    </article>)}</div>
    {!rows.length && <p className="empty-note">No sample CVE matches in this environment. This is not a vulnerability scan.</p>}
    {!!rows.length && <p className="card-footnote">Feed timestamp: {rows[0].feed_updated_at} · Saved selection, automatic updates planned.</p>}
  </Card>
}

export function Overview({ overview, incidents, triage, env, onEnv, onNav, onAsk }) {
  return <>
    <AssistantLauncher onAsk={onAsk} />
    <ClusterHealth k={overview.kpis} />
    <IncidentSummary incidents={incidents} onNav={onNav} onAsk={onAsk} />
    <Attention triage={triage} onAsk={onAsk} onNav={onNav} />
    <ClusterTable clusters={overview.clusters} env={env} onEnv={onEnv} onNav={onNav} onAsk={onAsk} />
    <Vulnerabilities rows={overview.vulnerabilities ?? []} onAsk={onAsk} />
  </>
}
