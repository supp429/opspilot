import { Bell, ChevronRight, LayoutDashboard, Menu, MessageSquare, Moon, Play, RefreshCw, Sparkles, Sun, Ticket, X } from 'lucide-react'
import { useEffect, useState } from 'react'
import { api } from './api.js'
import { createDashboardLoader } from './dashboard.js'
import { ActivityChart, AlertsTable, IncidentsTable, Triage } from './views.jsx'
import { Overview } from './overview.jsx'
import { Assistant } from './assistant.jsx'
import { createAssistantSession } from './assistant-session.js'
import { Brand } from './brand.jsx'

const SECTIONS = [
  { label: 'Operations', items: [{ id: 'overview', label: 'Overview', Icon: LayoutDashboard }, { id: 'assistant', label: 'Assistant', Icon: MessageSquare }, { id: 'triage', label: 'Triage', Icon: Sparkles }] },
  { label: 'Monitoring', items: [{ id: 'alerts', label: 'Alerts', Icon: Bell }, { id: 'incidents', label: 'Incidents', Icon: Ticket }] },
]
const LABEL = { overview: 'Overview', assistant: 'Assistant', triage: 'Triage', alerts: 'Alerts', incidents: 'Incidents' }

export default function App() {
  const [view, setView] = useState('overview')
  const [clusterEnv, setClusterEnv] = useState('prod')
  const [cluster, setCluster] = useState(null)
  const [mobileMenu, setMobileMenu] = useState(false)
  const [dashboard, setDashboard] = useState(null)
  const [loader] = useState(() => createDashboardLoader(api, setDashboard))
  const [chat, setChat] = useState({ env: 'all', cluster_id: null, messages: [], loading: false, error: null })
  const [session] = useState(() => createAssistantSession(api, setChat, 'all'))
  const [theme, setTheme] = useState(() => document.documentElement.dataset.theme || 'light')

  const current = dashboard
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
    loader.load('all')
    return loader.cancel
  }, [loader])
  useEffect(() => () => session.cancel(), [session])

  const navigate = (next, id = null) => { setCluster(id); setView(next); setMobileMenu(false) }
  const ask = (message, id = null) => {
    if (session.state.loading || session.state.env !== 'all' || session.state.cluster_id !== id) session.reset('all', id)
    setView('assistant'); setCluster(null)
    session.send(message)
  }
  const openSource = (source) => {
    if (source.kind === 'change') { ask(`Explain change ${source.label}`, source.cluster_id); return }
    navigate({ cluster: 'alerts', alert: 'alerts', incident: 'incidents', triage: 'triage' }[source.kind] ?? 'overview', source.cluster_id)
  }

  const load = () => loader.load('all')
  const runTriage = () => loader.load('all', { runTriage: true })

  const counts = { alerts: alerts.length, incidents: incidents.length }
  const shownAlerts = cluster ? alerts.filter((a) => a.cluster_id === cluster) : alerts
  const shownIncidents = cluster ? incidents.filter((i) => i.cluster_id === cluster) : incidents
  const asOf = ov?.as_of
  const k = ov?.kpis

  const title = {
    overview: <>Your fleet, <span className="accent">at a glance</span></>,
    assistant: <>Your operations <span className="accent">assistant</span></>,
    triage: <>Triage <span className="accent">findings</span></>,
    alerts: cluster ? <>Active alerts for <span className="accent">{cluster}</span></> : <>Active <span className="accent">alerts</span></>,
    incidents: <>Open <span className="accent">incidents</span></>,
  }[view]
  const sub = {
    overview: k && <>All environments · {k.clusters} clusters · <span className="crit">{k.critical + k.degraded} need attention</span> · {k.open_incidents} open incidents</>,
    assistant: 'Investigate your environment with source-backed answers and read-only triage guidance.',
    triage: cluster ? `Triage findings for ${cluster}.` : triage?.summary,
    alerts: cluster ? `Firing and acknowledged alerts for ${cluster}.` : 'Firing and acknowledged alerts across all environments.',
    incidents: cluster ? `Open incidents for ${cluster}, highest priority first.` : 'Open incidents across all environments, highest priority first.',
  }[view]

  return (
    <div className="shell">
      <aside className="d-sidebar" id="sidebar" aria-label="Main navigation">
        <Brand onOverview={() => navigate('overview')} />
        {SECTIONS.map((s) => (
          <nav key={s.label} className="nav-section" aria-label={s.label}>
            <div className="nav-label">{s.label}</div>
            {s.items.map(({ id, label, Icon }) => (
              <a key={id} href={`#${id}`} className={`nav-link${view === id ? ' is-active' : ''}`} aria-current={view === id ? 'page' : undefined}
                title={label} onClick={(e) => { e.preventDefault(); navigate(id) }}>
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
          <button type="button" className="icon-btn mobile-nav-toggle" aria-label={mobileMenu ? 'Close navigation' : 'Open navigation'} aria-expanded={mobileMenu} aria-controls="mobile-navigation" onClick={() => setMobileMenu(!mobileMenu)}>{mobileMenu ? <X size={19} /> : <Menu size={19} />}</button>
          <Brand compact onOverview={() => navigate('overview')} />
          <div className="crumbs">
            <span>OpsPilot</span>
            <ChevronRight className="sep" size={10} />
            <span className="current">{LABEL[view]}</span>
          </div>
          <div className="topbar-actions">
            <button type="button" className="icon-btn" aria-label={theme === 'dark' ? 'Switch to light mode' : 'Switch to dark mode'} onClick={() => setTheme(theme === 'dark' ? 'light' : 'dark')}>
              {theme === 'dark' ? <Sun size={18} /> : <Moon size={18} />}
            </button>
            <span className="avatar" aria-hidden>S</span>
          </div>
        </header>

        {mobileMenu && <nav id="mobile-navigation" className="mobile-navigation" aria-label="Mobile navigation" onKeyDown={(e) => { if (e.key === 'Escape') { setMobileMenu(false); document.querySelector('.mobile-nav-toggle')?.focus() } }}>
          {SECTIONS.flatMap((s) => s.items).map(({ id, label, Icon }) => <button key={id} aria-current={view === id ? 'page' : undefined} onClick={() => navigate(id)}><Icon size={17} />{label}</button>)}
        </nav>}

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
              {view === 'overview' && <Overview overview={ov} incidents={incidents} triage={triage} env={clusterEnv} onEnv={setClusterEnv} onNav={navigate} onAsk={ask} />}
              {view === 'assistant' && <Assistant chat={chat} session={session} clusters={ov.clusters} onSource={openSource} />}
              {view === 'triage' && <Triage triage={cluster ? { ...triage, findings: triage.findings.filter((f) => f.cluster_id === cluster) } : triage} onAsk={ask} />}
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
