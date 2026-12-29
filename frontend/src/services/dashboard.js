// Keep each dashboard update together and ignore requests replaced by a newer load.
export function createDashboardLoader(api, onState) {
  let active = null

  function cancel() {
    active?.abort()
    active = null
  }

  async function load(env, { runTriage = false } = {}) {
    cancel()
    const request = new AbortController()
    active = request
    const state = { env, loading: true, runningTriage: runTriage, data: null, error: null }
    onState(state)
    try {
      const signal = request.signal
      const [overview, alerts, incidents, triage] = await Promise.all([
        api.overview(env, signal), api.alerts(env, signal), api.incidents(env, signal),
        runTriage ? api.runTriage(env, signal) : api.triage(env, signal),
      ])
      if (active === request) {
        onState({ ...state, loading: false, runningTriage: false, refreshed: Date.now(), data: { overview, alerts, incidents, triage } })
      }
    } catch (error) {
      if (active === request) {
        request.abort()
        onState({ ...state, loading: false, runningTriage: false, error: error.message })
      }
    } finally {
      if (active === request) active = null
    }
  }

  return { load, cancel }
}
