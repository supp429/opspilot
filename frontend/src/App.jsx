import { ArrowLeft, Bell, BookOpen, Bot, Clock3, History, Layers, LayoutDashboard, Menu, MessageSquare, Moon, Play, RefreshCw, ScanSearch, SquarePen, Sun, Ticket, X } from 'lucide-react'
import { useEffect, useState } from 'react'
import { Brand } from './components/Brand.jsx'
import { ActivityChart } from './features/alerts/ActivityChart.jsx'
import { Drawer } from './components/Drawer.jsx'
import { RecordQueue } from './features/records/RecordQueue.jsx'
import { RecordPanel } from './features/records/RecordPanel.jsx'
import { defaultQueue, recordId } from './features/records/queue.js'
import { useRecordActions } from './features/records/useRecordActions.js'
import { Activity } from './features/activity/Activity.jsx'
import { Knowledge } from './features/knowledge/Knowledge.jsx'
import { SavedRun } from './features/triage/SavedRun.jsx'
import { Assistant } from './features/assistant/Assistant.jsx'
import { useConversations } from './features/assistant/useConversations.js'
import { ChatHistory } from './features/assistant/ChatHistory.jsx'
import { Overview } from './features/overview/Overview.jsx'
import { Triage } from './features/triage/Triage.jsx'
import { api } from './services/api.js'
import { createDashboardLoader } from './services/dashboard.js'

const SECTIONS = [
  { label: 'Operations', items: [{ id: 'overview', label: 'Overview', Icon: LayoutDashboard }, { id: 'assistant', label: 'Assistant', Icon: MessageSquare }, { id: 'triage', label: 'Investigations', Icon: ScanSearch }] },
  { label: 'Monitoring', items: [{ id: 'alerts', label: 'Alerts', Icon: Bell }, { id: 'incidents', label: 'Incidents', Icon: Ticket }] },
  { label: 'Intelligence', items: [{ id: 'activity', label: 'Agent activity', Icon: Bot }, { id: 'knowledge', label: 'Knowledge Base', Icon: BookOpen }] },
]

function Coverage({ triage, onAll }) {
  const grouped = new Set(triage.findings.flatMap(f => f.alert_ids)).size
  const total = triage.alerts_considered
  const count = triage.findings.length
  const label = count === 1 ? '1 finding' : count + ' findings'
  return <>{total} firing {total === 1 ? 'alert' : 'alerts'} · {grouped} grouped into{' '}
    {onAll && count > 0
      ? <button type="button" className="card-action" aria-label="View all findings" onClick={onAll}>{label}</button>
      : label}
  </>
}

export default function App() {
  const [route, setRoute] = useState({ view: 'overview' })
  const { view, cluster, findingId, runId, previous } = route
  const [queues, setQueues] = useState(() => ({ alerts: defaultQueue(true), incidents: defaultQueue(false) }))
  const [showHistory, setShowHistory] = useState(false)
  const [attention, setAttention] = useState({ env: 'all', id: null })
  const [mobileMenu, setMobileMenu] = useState(false)
  const [dashboard, setDashboard] = useState(null)
  const [loader] = useState(() => createDashboardLoader(api, setDashboard))
  const { chat, session, begin, chats, remove, unsaved } = useConversations()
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

  function navigate(next, scope = null, id = null, options = {}) {
    if ((next === 'alerts' || next === 'incidents') && (scope || options.filters)) {
      setQueues(old => ({ ...old, [next]: { ...defaultQueue(next === 'alerts'), cluster: scope || '', ...options.filters } }))
      scope = null
    }
    const finding = id && triage?.findings.find(f => f.id === id && f.cluster_id === scope)
    const detail = id || options.runId || options.citation || options.expand
    setRoute({ view: next, cluster: scope, findingId: id, runId: finding?.run_id, env: finding?.environment,
      previous: detail ? { route, scroll: window.scrollY } : null, ...options })
    setMobileMenu(false)
    window.scrollTo(0, 0)
  }
  function goBack() {
    setRoute(previous.route)
    requestAnimationFrame(() => window.scrollTo(0, previous.scroll))
  }
  const { panel, setPanel, error: recordError, actions } = useRecordActions({ begin, navigate, dashboard: current?.data, route })
  const ask = (message, id = null, context = null) => {
    begin(message, id, context)
    navigate('assistant')
  }
  const onKnowledge = citation => navigate('knowledge', null, null, { citation })
  const openSource = source => {
    if (source.kind === 'knowledge') return onKnowledge(source.id.replace(/^knowledge:/, ''))
    const row = [...alerts, ...incidents].find(r => recordId(r) === source.label && r.cluster_id === source.cluster_id)
    if (row) return actions.onRecord(row)
    if (source.kind === 'change') return setPanel({ change: { id: source.label, cluster: source.cluster_id } })
    if (source.kind === 'triage' && source.run_id) {
      return navigate('triage', source.cluster_id, null, { runId: source.run_id, env: chat.env })
    }
    navigate({ cluster: 'alerts', alert: 'alerts', incident: 'incidents', triage: 'triage' }[source.kind] ?? 'overview', source.cluster_id)
  }
  const assistant = { chat, session, onSource: openSource, leading: triage?.findings[0] }
  const openContext = context => {
    if (context.runId || context.findingId) return navigate('triage', context.cluster, context.findingId, { runId: context.runId, env: context.env })
    if (context.id.startsWith('CHG')) return setPanel({ change: context })
    const row = [...alerts, ...incidents].find(r => r.cluster_id === context.cluster && recordId(r) === context.id)
    if (row) actions.onRecord(row)
    else navigate(context.id.startsWith('INC') ? 'incidents' : 'alerts', context.cluster, null, { filters: { search: context.id } })
  }
  const back = previous && <button className="btn btn--ghost" onClick={goBack}><ArrowLeft/>Back</button>
  const load = () => loader.load('all')
  const runTriage = () => loader.load('all', { runTriage: true })

  const counts = { alerts: alerts.length, incidents: incidents.length, triage: triage?.findings.length }
  const queue = queues[view]
  const asOf = ov?.as_of
  const timestamp = asOf && 'Data as of ' + asOf.slice(0, 16).replace('T', ' · ')
  const title = {
    overview: 'Overview',
    activity: 'Agent activity', knowledge: 'Knowledge Base',
    triage: findingId || runId ? 'Investigation' : 'Investigations',
    alerts: 'Active alerts',
    incidents: 'Open incidents',
  }[view]
  const sub = {
    overview: triage && <Coverage triage={triage} onAll={() => navigate('triage')} />,
    triage: cluster || (triage && <Coverage triage={triage} />),
    activity: 'Background scans, alert coverage and saved investigations.',
    knowledge: 'Reviewed runbooks and resolved incidents. Filters include globally applicable passages.',
    alerts: queue?.cluster ? `Firing and acknowledged alerts for ${queue.cluster}.` : 'Firing and acknowledged alerts across all environments.',
    incidents: queue?.cluster ? `Open incidents for ${queue.cluster}.` : 'Open incidents across all environments.',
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
                {counts[id] > 0 && <span className="nav-badge">{counts[id]}</span>}
              </a>
            ))}
          </nav>
        ))}
      </aside>

      <div className="main">
        <header className="d-topbar">
          <button type="button" className="icon-btn mobile-nav-toggle" aria-label={mobileMenu ? 'Close navigation' : 'Open navigation'} aria-expanded={mobileMenu} aria-controls="mobile-navigation" onClick={() => setMobileMenu(!mobileMenu)}>{mobileMenu ? <X size={19} /> : <Menu size={19} />}</button>
          <Brand compact onOverview={() => navigate('overview')} />
          {isAssistant ? <div className="crumbs">{back}<span className="current">Assistant</span></div> :
            <div className="workspace-label"><Layers size={16} />Sample workspace<span>Read-only</span></div>}
          <div className="topbar-actions">
            {!isAssistant && asOf && <time className="snapshot-time" dateTime={asOf}>
              <Clock3 size={14} /> {timestamp}
            </time>}
            {isAssistant && <button className="btn btn--ghost chat-new" aria-label="Chat history" title="Chat history" onClick={() => setShowHistory(true)}>
              <History size={16}/><span>History</span>
            </button>}
            {isAssistant && chat.messages.length > 0 && (
              <button type="button" className="btn btn--ghost chat-new" onClick={() => session.reset('all')} aria-label="New chat" title="New chat">
                <SquarePen size={16} /><span>New chat</span>
              </button>
            )}
            <button type="button" className="icon-btn" aria-label={theme === 'dark' ? 'Switch to light mode' : 'Switch to dark mode'} onClick={() => setTheme(theme === 'dark' ? 'light' : 'dark')}>
              {theme === 'dark' ? <Sun size={18} /> : <Moon size={18} />}
            </button>
          </div>
        </header>

        {mobileMenu && <nav id="mobile-navigation" className="mobile-navigation" aria-label="Mobile navigation" onKeyDown={(e) => { if (e.key === 'Escape') { setMobileMenu(false); document.querySelector('.mobile-nav-toggle')?.focus() } }}>
          {SECTIONS.flatMap((s) => s.items).map(({ id, label, Icon }) => <button key={id} aria-current={view === id ? 'page' : undefined} onClick={() => navigate(id)}><Icon size={17} />{label}</button>)}
        </nav>}

        <main className="content">
          {isAssistant ? (
            <Assistant key={chat.id} {...assistant} onContext={openContext} />
          ) : <>
            <section className="hero">
              <div className="hero-text">
                <h1 className="hero-title">{title}</h1>
                {sub && <p className="hero-sub">{sub}</p>}
                {asOf && <time className="mobile-time" dateTime={asOf}>{timestamp}</time>}
              </div>
              <div className="hero-actions">
                {back}
                {cluster && <button type="button" className="btn btn--ghost" onClick={() => navigate(view)}>{view === 'triage' ? 'All findings' : `Clear ${cluster}`}</button>}
                <button type="button" className="btn btn--ghost" onClick={load} disabled={busy}><RefreshCw size={16} />Refresh</button>
                {(view === 'overview' || view === 'triage') && <button type="button" className="btn btn--ghost" onClick={runTriage} disabled={busy}><Play size={16} />{current?.runningTriage ? 'Running…' : 'Run fleet investigation'}</button>}
              </div>
            </section>

            {busy && <p className="empty-note" role="status">{current?.runningTriage ? 'Investigating firing alerts across all environments…' : 'Loading dashboard…'}</p>}
            {error && <p className="error-note" role="alert">Could not load data. {error} Use Refresh to try again.</p>}

            {ov && (
              <div className={view === 'overview' ? 'grid overview-grid' : 'grid'}>
                {view === 'overview' && <Overview overview={ov} incidents={incidents} triage={triage} attention={attention} onAttention={setAttention} onNav={navigate} onAsk={ask} />}
                {recordError && !panel && <p className="error-note col-12" role="alert">{recordError}</p>}
                {view === 'triage' && (runId ?
                  <SavedRun runId={runId} env={route.env || 'all'} onVersion={id => setRoute({ ...route, runId: id })} chats={chats}
                    onResume={c => { session.resume(c); setPanel({ chatting: true }) }}
                    onKnowledge={onKnowledge} onRecord={actions.onRecord} onChat={actions.onChat}/> :
                  <Triage triage={triage} cluster={cluster} findingId={findingId} onKnowledge={onKnowledge} {...actions}/>)}
                {queue && <>
                  {view === 'alerts' && <details className="timeline-panel col-12"><summary>Firing alerts by hour · All clusters</summary>
                    <ActivityChart data={ov.alert_timeline} /></details>}
                  <RecordQueue kind={view} rows={view === 'alerts' ? alerts : incidents} asOf={asOf} filters={queue}
                    setFilters={filters => setQueues({ ...queues, [view]: filters })} {...actions} />
                </>}
                {view === 'activity' && <Activity triage={triage} refreshed={current.refreshed}
                  onRun={r => navigate('triage', r.cluster_id, null, { runId: r.run_id, env: r.environment })}
                  onOutside={() => navigate('alerts', null, null, { filters: { status: 'firing', coverage: 'outside' } })}/>}
                {view === 'knowledge' && <Knowledge citation={route.citation} />}
              </div>
            )}
          </>}
        </main>

        {panel && <RecordPanel panel={panel} setPanel={setPanel} assistant={assistant} {...actions}
          error={recordError} onAsk={(r, prompt) => {
            actions.onRecord(r, true, prompt)
            if (isAssistant) setPanel(null)
          }}
          onExpand={() => isAssistant ? setPanel(null) : navigate('assistant', null, null, { expand: true })}/>}
        {showHistory && <Drawer title="Chat history" onClose={() => setShowHistory(false)}>
          <ChatHistory chats={chats} active={chat.id} unsaved={unsaved} onDelete={remove}
            onNew={() => { session.reset('all'); setShowHistory(false) }}
            onResume={c => { session.resume(c); setShowHistory(false) }}/>
        </Drawer>}
        <footer className="d-footer opspilot-footer">
          <span>OpsPilot · UI theme based on <a href="https://github.com/puikinsh/Adminator-admin-dashboard" target="_blank" rel="noopener noreferrer">Adminator</a> by Colorlib (MIT)</span>
        </footer>
      </div>
    </div>
  )
}
