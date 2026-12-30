import { combineFleet } from './fleet.js'

// Keep each dashboard update together and ignore requests replaced by a newer load.
export function createDashboardLoader(api, onState) {
  let active = null
  let poll = null
  let sample = null

  function cancel() {
    poll?.abort()
    poll = null
    sample = null
    active?.abort()
    active = null
  }

  async function refreshLive(force = false) {
    if (!sample?.data.overview.live_enabled) return
    poll?.abort()
    const request = new AbortController()
    poll = request
    let live
    try {
      live = await api.liveFleet(request.signal, force)
    } catch (error) {
      live = { error: error.message }
    }
    if (poll === request) {
      onState({ ...sample, data: combineFleet(sample.data, live) })
      poll = null
    }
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
        sample = { ...state, loading: false, runningTriage: false, refreshed: Date.now(), data: { overview, alerts, incidents, triage } }
        if (overview.live_enabled) await refreshLive(runTriage)
        else onState(sample)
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

  return { load, cancel, refreshLive }
}
