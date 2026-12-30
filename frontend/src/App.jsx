import { ArrowLeft, Bell, BookOpen, Bot, Building2, ClipboardCheck, History, LayoutDashboard, Menu, MessageSquare, Moon, Play, RefreshCw, ScanSearch, Server, ShieldAlert, SquarePen, Sun, Ticket, UserRound, X } from 'lucide-react'
import { useCallback, useEffect, useEffectEvent, useState } from 'react'
import { Brand } from './components/Brand.jsx'
import { ActivityChart } from './features/alerts/ActivityChart.jsx'
import { Drawer } from './components/Drawer.jsx'
import { RecordQueue } from './features/records/RecordQueue.jsx'
import { RecordPanel } from './features/records/RecordPanel.jsx'
import { defaultQueue, recordId } from './features/records/queue.js'
import { useRecordActions } from './features/records/useRecordActions.js'
import { Activity } from './features/activity/Activity.jsx'
import { Knowledge, useKnowledge } from './features/knowledge/Knowledge.jsx'
import { InvestigationQueue } from './features/triage/InvestigationQueue.jsx'
import { SavedRun, useSavedRun } from './features/triage/SavedRun.jsx'
import { Assistant } from './features/assistant/Assistant.jsx'
import { AssistantLauncher, useAssistantShortcut } from './features/assistant/AssistantLauncher.jsx'
import { useConversations } from './features/assistant/useConversations.js'
import { ChatHistory } from './features/assistant/ChatHistory.jsx'
import { Overview } from './features/overview/Overview.jsx'
import { Triage } from './features/triage/Triage.jsx'
import { Clusters } from './features/overview/Clusters.jsx'
import { Vulnerabilities } from './features/overview/Vulnerabilities.jsx'
import { WorkQueue } from './features/overview/WorkQueue.jsx'
import { advisoryCount, operations } from './features/overview/operations.js'
import { useResource } from './services/useResource.js'
import { api } from './services/api.js'
import { liveCluster } from './services/fleet.js'
import { createDashboardLoader } from './services/dashboard.js'

const SECTIONS = [
  { label: 'Operations', items: [{ id: 'overview', label: 'Overview', Icon: LayoutDashboard }, { id: 'assistant', label: 'Assistant', Icon: MessageSquare }, { id: 'triage', label: 'Investigations', Icon: ScanSearch }, { id: 'approvals', label: 'Approvals', Icon: ClipboardCheck }] },
  { label: 'Infrastructure', items: [{ id: 'clusters', label: 'Clusters', Icon: Server }, { id: 'alerts', label: 'Alerts', Icon: Bell }, { id: 'incidents', label: 'Incidents', Icon: Ticket }, { id: 'vulnerabilities', label: 'Vulnerabilities', Icon: ShieldAlert }] },
  { label: 'Intelligence', items: [{ id: 'activity', label: 'Agent activity', Icon: Bot }, { id: 'knowledge', label: 'Knowledge', Icon: BookOpen }] },
]

function Coverage({ triage }) {
  const grouped = new Set(triage.findings.flatMap(f => f.alert_ids)).size
  const total = triage.alerts_considered
  const count = triage.findings.length
  const label = count === 1 ? '1 finding' : count + ' findings'
  return <>{total} firing {total === 1 ? 'alert' : 'alerts'} · {grouped} grouped into{' '}
    {label}
  </>
}

export default function App() {
  const [route, setRoute] = useState({ view: 'overview' })
  const { view, cluster, findingId, previous } = route
  const [assessment, setAssessment] = useState(null)
  const runId = assessment?.route === route ? assessment.runId : route.runId
  const [queues, setQueues] = useState(() => ({ alerts: defaultQueue(true), incidents: defaultQueue(false) }))
  const [showHistory, setShowHistory] = useState(false)
  const [attention, setAttention] = useState('all')
  const [mobileMenu, setMobileMenu] = useState(false)
  const [dashboard, setDashboard] = useState(null)
  const [loader] = useState(() => createDashboardLoader(api, setDashboard))
  const { chat, session, begin, chats, remove, unsaved } = useConversations()
  const [theme, setTheme] = useState(() => document.documentElement.dataset.theme || 'light')

  const isAssistant = view === 'assistant'
  const isOverview = view === 'overview'
  const quickAsk = !isOverview && !isAssistant
  useAssistantShortcut()
  const current = dashboard
  const ov = current?.data?.overview
  const live = current?.data?.live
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

  useEffect(() => {
    if (!ov?.live_enabled) return
    const timer = setInterval(() => loader.refreshLive(), 12000)
    return () => clearInterval(timer)
  }, [loader, ov?.live_enabled])

  const loadOps = useCallback(async signal => {
    if (!current?.refreshed || ov?.storage !== 'postgres') return null
    const requests = [api.operations(signal)]
    if (ov.live_enabled) requests.push(api.operations(signal, true))
    return operations(await Promise.all(requests))
  }, [current?.refreshed, ov?.storage, ov?.live_enabled])
  const { data: ops, error: opsError, retry: retryOps } = useResource(loadOps, 6000)
  const openQueue = view === 'approvals' || (view === 'triage' && !runId && !findingId && ov?.storage === 'postgres')
  const knowledge = useKnowledge(ov && (isOverview || view === 'knowledge'))
  const saved = useSavedRun(ov && runId, cluster, route.env)
  const focused = runId ? saved.finding : findingId && triage?.findings.find(f => f.id === findingId && f.cluster_id === cluster)
  const cves = ov?.vulnerabilities ?? []

  function navigate(next, scope = null, id = null, options = {}) {
    if ((next === 'alerts' || next === 'incidents') && (scope || options.filters)) {
      setQueues(old => ({ ...old, [next]: { ...defaultQueue(next === 'alerts'), cluster: scope || '', ...options.filters } }))
      scope = null
    }
    const finding = id && triage?.findings.find(f => f.id === id && f.cluster_id === scope)
    const detail = id || options.runId || options.citation || options.expand || (view === 'overview' && next !== 'overview')
    setRoute({ view: next, cluster: scope, findingId: id, runId: finding?.run_id, env: finding?.environment,
      previous: detail ? { route, scroll: window.scrollY } : null, ...options })
    setMobileMenu(false)
    window.scrollTo(0, 0)
  }
  function goBack() {
    setRoute(previous.route)
    requestAnimationFrame(() => window.scrollTo(0, previous.scroll))
  }
  const { panel, setPanel, error: recordError, actions } = useRecordActions({ begin, navigate, dashboard: current?.data, refreshed: current?.refreshed, route })
  // Follow a completed request in this investigation without closing its chat drawer.
  const followAssessment = useEffectEvent(fresh => {
    if (fresh.cluster === cluster && fresh.from === saved.data?.run_id) {
      setAssessment({ route, runId: fresh.to })
    }
  })
  useEffect(() => {
    if (chat.freshAssessment) followAssessment(chat.freshAssessment)
  }, [chat.freshAssessment])
  const ask = (message, id = null, context = null) => {
    begin(message, id, context)
    navigate('assistant')
  }
  function askInPanel(message) {
    if (focused) return actions.onChat(focused, message, saved.data?.evidence)
    begin(message)
    setPanel({ chatting: true })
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
  const assistant = { chat, session, onSource: openSource, leading: triage?.findings[0], lab: ov?.lab || chat.cluster_id === liveCluster }
  const openContext = context => {
    if (context.runId || context.findingId) return navigate('triage', context.cluster, context.findingId, { runId: context.runId, env: context.env })
    if (context.id.startsWith('CHG')) return setPanel({ change: context })
    const row = [...alerts, ...incidents].find(r => r.cluster_id === context.cluster && recordId(r) === context.id)
    if (row) actions.onRecord(row)
    else navigate(context.id.startsWith('INC') ? 'incidents' : 'alerts', context.cluster, null, { filters: { search: context.id } })
  }
  const back = previous && <button className="btn btn--ghost" onClick={goBack}><ArrowLeft/>Back</button>
  const load = () => loader.load('all')
  const refresh = <button type="button" className="btn btn--ghost" onClick={load} disabled={busy}><RefreshCw size={16}/>Refresh</button>
  const runTriage = () => loader.load('all', { runTriage: true })

  const openSection = id => navigate(id, null, null, id === 'triage' && ops ? { queue: true } : {})
  const counts = { alerts: alerts.length, incidents: incidents.length, triage: ops?.cases.length ?? triage?.findings.length,
    approvals: ops?.changes.filter(c => c.state === 'pending').length, clusters: ov?.kpis.clusters,
    vulnerabilities: advisoryCount(cves) }
  const queue = queues[view]
  const asOf = ov?.as_of
  const themeLabel = theme === 'dark' ? 'Switch to light mode' : 'Switch to dark mode'
  const title = {
    overview: 'Overview', clusters: 'Clusters', approvals: 'Approvals', vulnerabilities: 'Vulnerabilities',
    activity: 'Agent activity', knowledge: 'Knowledge',
    triage: findingId || runId ? 'Investigation' : 'Investigations',
    alerts: 'Active alerts',
    incidents: 'Open incidents',
  }[view]
  const sub = {
    clusters: 'Cluster health by environment',
    vulnerabilities: 'Kubernetes security advisories and cluster assessments',
    triage: !openQueue && !runId && (cluster || (triage && <Coverage triage={triage} />)),
    activity: 'Background scans, alert coverage and saved investigations.',
    knowledge: 'Reviewed runbooks and resolved incidents used by OpsPilot.',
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
                title={label} onClick={(e) => { e.preventDefault(); openSection(id) }}>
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
          <div className="tenant-name"><Building2 size={18} aria-hidden="true"/>OpsPilot Inc</div>
          {quickAsk && <AssistantLauncher key={[view, cluster, findingId, runId].join('/')} compact onAsk={askInPanel}
            disabled={Boolean((runId || findingId) && !focused)}
            scope={runId ? 'Ask about this case…' : findingId ? 'Ask OpsPilot about this finding' : undefined}/>}
          <div className="topbar-actions">
            {isOverview && <button type="button" className="icon-btn" aria-label="Refresh" title="Refresh" onClick={load} disabled={busy}><RefreshCw size={17}/></button>}
            <button type="button" className="icon-btn" aria-label={themeLabel} title={themeLabel} onClick={() => setTheme(theme === 'dark' ? 'light' : 'dark')}>
              {theme === 'dark' ? <Sun size={18} /> : <Moon size={18} />}
            </button>
            <div className="topbar-profile" title="Local profile">
              <span className="profile-icon"><UserRound size={17} aria-hidden="true"/></span>
              Satheesh U
            </div>
          </div>
        </header>

        {mobileMenu && <nav id="mobile-navigation" className="mobile-navigation" aria-label="Mobile navigation" onKeyDown={(e) => { if (e.key === 'Escape') { setMobileMenu(false); document.querySelector('.mobile-nav-toggle')?.focus() } }}>
          {SECTIONS.flatMap((s) => s.items).map(({ id, label, Icon }) => <button key={id} aria-current={view === id ? 'page' : undefined} onClick={() => openSection(id)}><Icon size={17} />{label}</button>)}
        </nav>}

        <main className="content">
          {isAssistant ? <>
            <div className="chat-tools" role="group" aria-label="Chat controls">
              {back}
              <button type="button" className="btn btn--ghost chat-history" aria-label="Chat history" onClick={() => setShowHistory(true)}>
                <History size={16}/>History
              </button>
              {chat.messages.length > 0 && (
                <button type="button" className="btn btn--ghost" onClick={() => session.reset('all')}>
                  <SquarePen size={16}/>New chat
                </button>
              )}
            </div>
            <Assistant key={chat.id} {...assistant} onContext={openContext} />
          </> : <>
            {isOverview && <h1 className="sr-only">Overview</h1>}
            {!isOverview && !runId && <section className="hero">
              <div className="hero-text">
                <h1 className="hero-title">{title}</h1>
                {sub && <p className="hero-sub">{sub}</p>}
              </div>
              <div className="hero-actions">
                {back}
                {cluster && <button type="button" className="btn btn--ghost" onClick={() => navigate(view)}>{view === 'triage' ? 'All investigations' : `Clear ${cluster}`}</button>}
                {refresh}
                {view === 'triage' && !runId && <button type="button" className="btn btn--ghost" onClick={runTriage} disabled={busy}><Play size={16} />{current?.runningTriage ? 'Running…' : 'Run fleet investigation'}</button>}
              </div>
            </section>}

            {busy && <p className="empty-note" role="status">{current?.runningTriage ? 'Investigating firing alerts across all environments…' : 'Loading dashboard…'}</p>}
            {error && <p className="error-note" role="alert">Could not load data. {error} Use Refresh to try again.</p>}

            {ov && (
              <div className={view === 'overview' ? 'grid overview-grid' : 'grid'}>
                {isOverview && <Overview overview={ov} live={live} ops={ops} chat={chat} knowledge={knowledge} incidents={incidents} triage={triage} attention={attention} onAttention={setAttention} onNav={navigate} onAsk={ask} />}
                {view === 'clusters' && <Clusters overview={ov} live={live} alerts={alerts} triage={triage} onRefreshLive={loader.refreshLive}
                  filters={route.filters} onNav={navigate} onAsk={ask}/>}
                {view === 'vulnerabilities' && <Vulnerabilities rows={cves} filters={route.filters} onNav={navigate} onAsk={ask}/>}
                {(openQueue || view === 'overview') && opsError && <p role="alert" className="error-note col-12">
                  Investigation status unavailable. <button onClick={retryOps}>Retry</button></p>}
                {openQueue && (ops ? (view === 'approvals' ? <WorkQueue route={route} ops={ops} onNav={navigate} /> :
                  <InvestigationQueue route={route} ops={ops} onNav={navigate} onRecord={actions.onRecord}
                    onUpdate={patch => setRoute(old => ({ ...old, ...patch }))}/>) :
                  !opsError && <p className="empty-note col-12">{ov.storage === 'csv' ? 'Saved investigations and approvals require PostgreSQL.' : 'Loading investigations…'}</p>)}
                {recordError && !panel && <p className="error-note col-12" role="alert">{recordError}</p>}
                {view === 'triage' && !openQueue && (runId ?
                  <SavedRun resource={saved} controls={<>{back}{refresh}</>} cluster={cluster} onVersion={id => setRoute({ ...route, runId: id })} chats={chats}
                    onReviewed={retryOps} onRecovered={load}
                    onResume={c => { session.resume(c); setPanel({ chatting: true }) }}
                    onKnowledge={onKnowledge} onRecord={actions.onRecord}/> :
                  <Triage triage={triage} cluster={cluster} findingId={findingId} onKnowledge={onKnowledge} {...actions}/>)}
                {queue && <>
                  {view === 'alerts' && <details className="timeline-panel col-12"><summary>Firing alerts by hour · {live ? 'Sample clusters' : 'All clusters'}</summary>
                    <ActivityChart data={ov.alert_timeline} /></details>}
                  <RecordQueue kind={view} rows={view === 'alerts' ? alerts : incidents} liveRecords={live?.records} ops={ops} asOf={asOf} filters={queue}
                    setFilters={filters => setQueues({ ...queues, [view]: filters })} {...actions} />
                </>}
                {view === 'activity' && <Activity triage={triage} refreshed={current.refreshed} overview={ov} live={live} onRefreshLive={loader.refreshLive}
                  onRun={r => navigate('triage', r.cluster_id, null, { runId: r.run_uid || r.run_id, env: r.environment })}
                  onOutside={() => navigate('alerts', null, null, { filters: { status: 'firing', coverage: 'outside' } })}/>}
                {view === 'knowledge' && <Knowledge key={route.citation || route.library || 'dashboard'} resource={knowledge} citation={route.citation} library={route.library} />}
              </div>
            )}
          </>}
        </main>

        {panel && <RecordPanel ops={ops} panel={panel} setPanel={setPanel} assistant={assistant} {...actions}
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
