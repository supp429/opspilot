import { Bell, ChevronRight, LayoutDashboard, Moon, Play, RefreshCw, Sparkles, Sun, Ticket } from 'lucide-react'
import { useEffect, useState } from 'react'
import { api } from './api.js'
import { createDashboardLoader } from './dashboard.js'
import { ActivityChart, AlertsTable, Clusters, IncidentsTable, KpiGrid, Triage } from './views.jsx'

const SECTIONS = [
  { label: 'Operations', items: [{ id: 'overview', label: 'Overview', Icon: LayoutDashboard }, { id: 'triage', label: 'Triage', Icon: Sparkles }] },
  { label: 'Monitoring', items: [{ id: 'alerts', label: 'Alerts', Icon: Bell }, { id: 'incidents', label: 'Incidents', Icon: Ticket }] },
]
const ENVS = [['all', 'All'], ['prod', 'Prod'], ['test', 'Test'], ['dev', 'Dev']]
const LABEL = { overview: 'Overview', triage: 'Triage', alerts: 'Alerts', incidents: 'Incidents' }

export default function App() {
  const [view, setView] = useState('overview')
  const [env, setEnv] = useState('all')
  const [cluster, setCluster] = useState(null)
  const [dashboard, setDashboard] = useState(null)
  const [loader] = useState(() => createDashboardLoader(api, setDashboard))
  const [theme, setTheme] = useState(() => document.documentElement.dataset.theme || 'light')

  const current = dashboard?.env === env ? dashboard : null
  const ov = current?.data?.overview
  const alerts = current?.data?.alerts ?? []
  const incidents = current?.data?.incidents ?? []
  const triage = current?.data?.triage
  const busy = current?.loading ?? true
  const error = current?.error

  useEffect(() => {
    document.documentElement.dataset.theme = theme
    try { localStorage.setItem('opspilot-theme', theme) } catch { /* storage unavailable */ }
  }, [theme])

  useEffect(() => {
    loader.load(env)
    return loader.cancel
  }, [env, loader])
  useEffect(() => { setCluster(null) }, [env])

  const load = () => loader.load(env)
  const runTriage = () => loader.load(env, { runTriage: true })

  const counts = { alerts: alerts.length, incidents: incidents.length }
  const shownAlerts = cluster ? alerts.filter((a) => a.cluster_id === cluster) : alerts
  const shownIncidents = cluster ? incidents.filter((i) => i.cluster_id === cluster) : incidents
  const asOf = ov?.as_of
  const k = ov?.kpis

  const title = {
    overview: k && (k.critical > 0 ? <><span className="accent">{k.critical} of {k.clusters}</span> clusters need attention</>
      : k.degraded > 0 ? <><span className="accent">{k.degraded} of {k.clusters}</span> clusters degraded</> : <>All clusters <span className="accent">healthy</span></>),
    triage: <>Triage <span className="accent">findings</span></>,
    alerts: cluster ? <>Active alerts for <span className="accent">{cluster}</span></> : <>Active <span className="accent">alerts</span></>,
    incidents: <>Open <span className="accent">incidents</span></>,
  }[view]
  const sub = {
    overview: k && <>There are <span className="crit">{k.critical_alerts} critical alerts</span>, {k.open_incidents} open incidents ({k.p1_p2_incidents} at P1 or P2) and {k.nodes_not_ready} nodes not ready.</>,
    triage: triage?.summary,
    alerts: 'Firing and acknowledged alerts across the selected environment.',
    incidents: 'Open incidents from ServiceNow data, highest priority first.',
  }[view]

  return (
    <div className="shell">
      <aside className="d-sidebar" id="sidebar" aria-label="Main navigation">
        <div className="brand">
          <div className="brand-logo opspilot"><img src="/logo.svg" alt="" /></div>
          <div className="brand-text">
            <div className="brand-name">OpsPilot</div>
            <div className="brand-tag">Agentic SRE Platform</div>
          </div>
        </div>
        {SECTIONS.map((s) => (
          <nav key={s.label} className="nav-section" aria-label={s.label}>
            <div className="nav-label">{s.label}</div>
            {s.items.map(({ id, label, Icon }) => (
              <a key={id} href={`#${id}`} className={`nav-link${view === id ? ' is-active' : ''}`} aria-current={view === id ? 'page' : undefined}
                onClick={(e) => { e.preventDefault(); setView(id); if (id !== 'alerts' && id !== 'incidents') setCluster(null) }}>
                <Icon size={18} strokeWidth={1.8} />
                <span>{label}</span>
                {counts[id] > 0 && <span className="nav-badge new">{counts[id]}</span>}
              </a>
            ))}
          </nav>
        ))}
        <div className="sidebar-footer">
          <div className="workspace">
            <div className="workspace-avatar">P1</div>
            <div className="workspace-text">
              <div className="workspace-name">Phase 1</div>
              <div className="workspace-role">Triage agent · CSV data</div>
            </div>
          </div>
        </div>
      </aside>

      <div className="main">
        <header className="d-topbar">
          <div className="crumbs">
            <span>OpsPilot</span>
            <ChevronRight className="sep" size={10} />
            <span className="current">{LABEL[view]}</span>
          </div>
          <div className="topbar-actions">
            <div className="env-switch" role="group" aria-label="Environment">
              {ENVS.map(([id, label]) => <button key={id} type="button" aria-pressed={env === id} onClick={() => setEnv(id)}>{label}</button>)}
            </div>
            <button type="button" className="icon-btn" aria-label={theme === 'dark' ? 'Switch to light mode' : 'Switch to dark mode'} onClick={() => setTheme(theme === 'dark' ? 'light' : 'dark')}>
              {theme === 'dark' ? <Sun size={18} /> : <Moon size={18} />}
            </button>
            <span className="avatar" aria-hidden>S</span>
          </div>
        </header>

        <main className="content">
          <section className="hero">
            <div className="hero-text">
              <div className="dash-meta"><span className="eyebrow">{asOf ? `Data as of ${asOf.replace('T', ' · ').slice(0, 18)}` : busy ? 'Loading' : 'Data unavailable'}</span></div>
              <h1 className="hero-title">{title}</h1>
              {sub && <p className="hero-sub">{sub}</p>}
            </div>
            <div className="hero-actions">
              {cluster && <button type="button" className="btn btn--ghost" onClick={() => setCluster(null)}>Clear {cluster}</button>}
              <button type="button" className="btn btn--ghost" onClick={load} disabled={busy}><RefreshCw size={16} />Reload CSVs</button>
              {(view === 'overview' || view === 'triage') && <button type="button" className="btn btn--primary" onClick={runTriage} disabled={busy}><Play size={16} />{current?.runningTriage ? 'Running…' : 'Run triage'}</button>}
            </div>
          </section>

          {busy && <p className="empty-note" role="status">{current?.runningTriage ? 'Running triage and refreshing dashboard…' : 'Loading dashboard…'}</p>}
          {error && <p className="error-note" role="alert">Could not load data: {error} Use Reload CSVs to try again.</p>}

          {ov && (
            <div className="grid">
              {view === 'overview' && <>
                <KpiGrid k={ov.kpis} onNav={setView} />
                <Clusters clusters={ov.clusters} onPick={(id) => { setCluster(id); setView('alerts') }} onAll={() => setView('alerts')} />
                <Triage triage={triage} limit={3} onMore={() => setView('triage')} />
              </>}
              {view === 'triage' && <Triage triage={triage} />}
              {view === 'alerts' && <>
                {!cluster && <ActivityChart data={ov.alert_timeline} />}
                <AlertsTable rows={shownAlerts} asOf={asOf} />
              </>}
              {view === 'incidents' && <IncidentsTable rows={shownIncidents} asOf={asOf} />}
            </div>
          )}
        </main>

        <footer className="d-footer" style={{ padding: '16px 28px', fontSize: 12, color: 'var(--t-light)' }}>
          <span>OpsPilot · UI theme based on <a href="https://github.com/puikinsh/Adminator-admin-dashboard" target="_blank" rel="noopener noreferrer">Adminator</a> by Colorlib (MIT)</span>
        </footer>
      </div>
    </div>
  )
}
