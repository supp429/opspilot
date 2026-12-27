import { Bell, ChevronRight, LayoutDashboard, Menu, MessageSquare, Moon, Play, RefreshCw, Sparkles, SquarePen, Sun, Ticket, X } from 'lucide-react'
import { useEffect, useState } from 'react'
import { Brand } from './components/Brand.jsx'
import { ActivityChart } from './features/alerts/ActivityChart.jsx'
import { AlertsTable } from './features/alerts/AlertsTable.jsx'
import { Assistant } from './features/assistant/Assistant.jsx'
import { createAssistantSession } from './features/assistant/session.js'
import { IncidentsTable } from './features/incidents/IncidentsTable.jsx'
import { Overview } from './features/overview/Overview.jsx'
import { Triage } from './features/triage/Triage.jsx'
import { api } from './services/api.js'
import { createDashboardLoader } from './services/dashboard.js'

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

  const isAssistant = view === 'assistant'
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
    triage: <>Triage <span className="accent">findings</span></>,
    alerts: cluster ? <>Active alerts for <span className="accent">{cluster}</span></> : <>Active <span className="accent">alerts</span></>,
    incidents: <>Open <span className="accent">incidents</span></>,
  }[view]
  const sub = {
    overview: k && <>All environments · {k.clusters} clusters · <span className="crit">{k.critical + k.degraded} need attention</span> · {k.open_incidents} open incidents</>,
    triage: cluster ? `Triage findings for ${cluster}.` : triage?.summary,
    alerts: cluster ? `Firing and acknowledged alerts for ${cluster}.` : 'Firing and acknowledged alerts across all environments.',
    incidents: cluster ? `Open incidents for ${cluster}, highest priority first.` : 'Open incidents across all environments, highest priority first.',
  }[view]

  return (
    <div className={isAssistant ? 'shell assistant-view' : 'shell'}>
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
        {!isAssistant && (
          <div className="sidebar-footer">
            <div className="workspace">
              <div className="workspace-avatar">P1</div>
              <div className="workspace-text">
                <div className="workspace-name">Phase 1</div>
                <div className="workspace-role">Triage agent · {ov?.storage === 'postgres' ? 'PostgreSQL' : ov ? 'CSV data' : 'Sample data'}</div>
              </div>
            </div>
          </div>
        )}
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
            {isAssistant && chat.messages.length > 0 && (
              <button type="button" className="btn btn--ghost chat-new" onClick={() => session.reset('all')} aria-label="New chat" title="New chat">
                <SquarePen size={16} /><span>New chat</span>
              </button>
            )}
            <button type="button" className="icon-btn" aria-label={theme === 'dark' ? 'Switch to light mode' : 'Switch to dark mode'} onClick={() => setTheme(theme === 'dark' ? 'light' : 'dark')}>
              {theme === 'dark' ? <Sun size={18} /> : <Moon size={18} />}
            </button>
            {!isAssistant && <span className="avatar" aria-hidden>S</span>}
          </div>
        </header>

        {mobileMenu && <nav id="mobile-navigation" className="mobile-navigation" aria-label="Mobile navigation" onKeyDown={(e) => { if (e.key === 'Escape') { setMobileMenu(false); document.querySelector('.mobile-nav-toggle')?.focus() } }}>
          {SECTIONS.flatMap((s) => s.items).map(({ id, label, Icon }) => <button key={id} aria-current={view === id ? 'page' : undefined} onClick={() => navigate(id)}><Icon size={17} />{label}</button>)}
        </nav>}

        <main className="content">
          {isAssistant ? (
            <Assistant chat={chat} session={session} onSource={openSource} />
          ) : <>
            <section className="hero">
              <div className="hero-text">
                <div className="dash-meta"><span className="eyebrow">{asOf ? `Data as of ${asOf.replace('T', ' · ').slice(0, 18)}` : busy ? 'Loading' : 'Data unavailable'}</span></div>
                <h1 className="hero-title">{title}</h1>
                {sub && <p className="hero-sub">{sub}</p>}
              </div>
              <div className="hero-actions">
                {cluster && <button type="button" className="btn btn--ghost" onClick={() => setCluster(null)}>Clear {cluster}</button>}
                <button type="button" className="btn btn--ghost" onClick={load} disabled={busy}><RefreshCw size={16} />Reload data</button>
                {(view === 'overview' || view === 'triage') && <button type="button" className="btn btn--primary" onClick={runTriage} disabled={busy}><Play size={16} />{current?.runningTriage ? 'Running…' : 'Run triage'}</button>}
              </div>
            </section>

            {busy && <p className="empty-note" role="status">{current?.runningTriage ? 'Running triage and refreshing dashboard…' : 'Loading dashboard…'}</p>}
            {error && <p className="error-note" role="alert">Could not load data: {error} Use Reload data to try again.</p>}

            {ov && (
              <div className="grid">
                {view === 'overview' && <Overview overview={ov} incidents={incidents} triage={triage} env={clusterEnv} onEnv={setClusterEnv} onNav={navigate} onAsk={ask} />}
                {view === 'triage' && <Triage triage={cluster ? { ...triage, findings: triage.findings.filter((f) => f.cluster_id === cluster) } : triage} onAsk={ask} />}
                {view === 'alerts' && <>
                  {!cluster && <ActivityChart data={ov.alert_timeline} />}
                  <AlertsTable rows={shownAlerts} asOf={asOf} onAsk={ask} />
                </>}
                {view === 'incidents' && <IncidentsTable rows={shownIncidents} asOf={asOf} />}
              </div>
            )}
          </>}
        </main>

        <footer className="d-footer opspilot-footer">
          <span>OpsPilot · UI theme based on <a href="https://github.com/puikinsh/Adminator-admin-dashboard" target="_blank" rel="noopener noreferrer">Adminator</a> by Colorlib (MIT)</span>
        </footer>
      </div>
    </div>
  )
}
