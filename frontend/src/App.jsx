import { useCallback, useEffect, useState } from 'react'
import { Bell, LayoutDashboard, RefreshCw, Sparkles, Ticket } from 'lucide-react'
import { api } from './api.js'
import { Logo } from './ui.jsx'
import { AlertsTable, AlertTimeline, ClusterGrid, ComponentBars, IncidentsTable, KpiRow, TriagePanel } from './views.jsx'

const NAV = [
  { id: 'overview', label: 'Overview', Icon: LayoutDashboard },
  { id: 'triage', label: 'Triage', Icon: Sparkles },
  { id: 'alerts', label: 'Alerts', Icon: Bell },
  { id: 'incidents', label: 'Incidents', Icon: Ticket },
]
const ENVS = [['all', 'All'], ['prod', 'Prod'], ['test', 'Test'], ['dev', 'Dev']]

export default function App() {
  const [view, setView] = useState('overview')
  const [env, setEnv] = useState('all')
  const [cluster, setCluster] = useState(null)
  const [ov, setOv] = useState(null)
  const [alerts, setAlerts] = useState([])
  const [incidents, setIncidents] = useState([])
  const [triage, setTriage] = useState(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState(null)

  const load = useCallback(async () => {
    try {
      setError(null)
      const [o, a, i, t] = await Promise.all([api.overview(env), api.alerts(env), api.incidents(env), api.triage(env)])
      setOv(o); setAlerts(a); setIncidents(i); setTriage(t)
    } catch (e) { setError(e.message) }
  }, [env])

  useEffect(() => { load() }, [load])
  useEffect(() => { setCluster(null) }, [env])

  const runTriage = async () => {
    setBusy(true)
    try { setTriage(await api.runTriage(env)) } catch (e) { setError(e.message) } finally { setBusy(false) }
  }

  const pickCluster = (id) => { setCluster(id); setView('alerts') }
  const shownAlerts = cluster ? alerts.filter((a) => a.cluster_id === cluster) : alerts
  const asOf = ov?.as_of

  return (
    <div className="flex h-full">
      <aside className="hidden w-56 shrink-0 flex-col border-r border-line bg-surface/60 p-4 md:flex">
        <div className="mb-8 flex flex-col items-center gap-2.5 px-2 pt-2 text-center">
          <Logo size={60} />
          <div className="leading-tight"><div className="text-lg font-semibold tracking-tight">OpsPilot</div><div className="mt-0.5 text-[11px] text-ink-3">Platform SRE agent</div></div>
        </div>
        <nav className="space-y-1">
          {NAV.map(({ id, label, Icon }) => (
            <button key={id} onClick={() => setView(id)}
              className={`flex w-full items-center gap-2.5 rounded-lg px-3 py-2 text-sm transition ${view === id ? 'bg-white/10 font-medium text-ink' : 'text-ink-2 hover:bg-white/5 hover:text-ink'}`}>
              <Icon size={16} />{label}
              {id === 'alerts' && ov && <span className="num ml-auto text-xs text-ink-3">{alerts.length}</span>}
              {id === 'incidents' && ov && <span className="num ml-auto text-xs text-ink-3">{incidents.length}</span>}
            </button>
          ))}
        </nav>
        <div className="mt-auto rounded-lg border border-line p-3 text-xs text-ink-3">Phase 1 · single triage agent<br />Data source: CSV files</div>
      </aside>

      <main className="min-w-0 flex-1 overflow-y-auto">
        <header className="sticky top-0 z-10 flex flex-wrap items-center gap-3 border-b border-line bg-bg/85 px-6 py-3 backdrop-blur">
          <h1 className="text-lg font-semibold capitalize">{view}</h1>
          <div className="ml-2 inline-flex rounded-lg border border-line bg-surface p-0.5">
            {ENVS.map(([id, label]) => (
              <button key={id} onClick={() => setEnv(id)} className={`rounded-md px-3 py-1 text-xs font-medium transition ${env === id ? 'bg-white/12 text-ink' : 'text-ink-2 hover:text-ink'}`}>{label}</button>
            ))}
          </div>
          {cluster && <button onClick={() => setCluster(null)} className="rounded-md bg-accent/15 px-2.5 py-1 font-mono text-xs text-accent">{cluster} ✕</button>}
          <div className="ml-auto flex items-center gap-3 text-xs text-ink-3">
            {asOf && <span className="num">Data as of {asOf.replace('T', ' ').slice(0, 16)}</span>}
            <button onClick={load} className="inline-flex items-center gap-1.5 rounded-lg border border-line px-2.5 py-1.5 text-ink-2 hover:text-ink"><RefreshCw size={13} />Reload CSVs</button>
          </div>
        </header>

        <div className="space-y-5 p-6">
          {error && <div className="rounded-lg border border-crit/40 bg-crit/10 px-4 py-3 text-sm text-crit">Could not load data: {error}. Is the backend running on port 8000?</div>}
          {!ov && !error && <div className="text-sm text-ink-3">Loading…</div>}

          {ov && view === 'overview' && (<>
            <KpiRow k={ov.kpis} />
            <ClusterGrid clusters={ov.clusters} onPick={pickCluster} />
            <div className="grid gap-5 xl:grid-cols-5">
              <div className="space-y-5 xl:col-span-2">
                <AlertTimeline data={ov.alert_timeline} />
                <ComponentBars data={ov.alerts_by_component} />
              </div>
              <div className="xl:col-span-3"><TriagePanel triage={triage} loading={busy} onRun={runTriage} limit={3} /></div>
            </div>
          </>)}

          {ov && view === 'triage' && <TriagePanel triage={triage} loading={busy} onRun={runTriage} />}
          {ov && view === 'alerts' && <AlertsTable rows={shownAlerts} asOf={asOf} />}
          {ov && view === 'incidents' && <IncidentsTable rows={cluster ? incidents.filter((i) => i.cluster_id === cluster) : incidents} asOf={asOf} />}
        </div>
      </main>
    </div>
  )
}
