import { liveCluster } from '../../services/fleet.js'

function chatId() {
  // A plain HTTP connection over Wi-Fi exposes getRandomValues but may omit randomUUID.
  if (crypto.randomUUID) return crypto.randomUUID()
  const bytes = crypto.getRandomValues(new Uint8Array(16))
  return Array.from(bytes, byte => byte.toString(16).padStart(2, '0')).join('')
}

// Keep cancelled requests from adding replies to a different conversation or scope.
export function createAssistantSession(api, publish, initialEnv = 'prod', remember = () => {}) {
  const blank = (env, cluster_id, context) => ({
    id: chatId(), env, cluster_id, context, messages: [], loading: false, error: null,
  })
  let state = blank(initialEnv, null, null)
  let controller = null
  const update = (patch) => { state = { ...state, freshAssessment: null, ...patch }; publish(state) }
  const cancel = () => { controller?.abort(); controller = null }
  const reset = (env, cluster_id = null, context = null) => {
    cancel()
    update(blank(env, cluster_id, context))
  }
  const resume = chat => {
    if (chat.id === state.id) return
    cancel()
    update({ id: chat.id, env: chat.env, cluster_id: chat.cluster_id, context: chat.context,
      messages: chat.messages, loading: false, error: null })
  }
  const send = async (text) => {
    const message = text.trim()
    if (!message || state.loading) return
    // A conversation must never carry live history or numeric run IDs into the sample API.
    const live = state.cluster_id === liveCluster
    const namesLive = /\bkind-dev01\b|\bALR-3\d{6}\b/i.test(message)
    const namesSample = /\b(?:aks|eks|gke|ocp)-(?:dev|test|prod)\d+\b/i.test(message)
    if (namesLive && !live && ['dev', 'all'].includes(state.env)) reset(state.env, liveCluster)
    else if (live && namesSample && !namesLive) reset('all')
    const previous = state.messages
    const request = { env: state.env, cluster_id: state.cluster_id, message,
      history: previous.slice(-10).map((m) => ({ role: m.role, content: m.content.slice(0, 6000) })) }
    if (state.context?.id) request.focus_id = state.context.id
    if (state.context?.runId) request.focus_run_id = state.context.runId
    const active = new AbortController()
    controller = active
    update({ messages: [...previous, { role: 'user', content: message }], loading: true, error: null })
    try {
      const result = await api.askAssistant(request, active.signal)
      if (controller !== active) return
      const named = message.match(/\b(?:ALR-\d+|INC\d+|CHG\d+|CVE-\d{4}-\d+)\b/i)
      const changed = named && named[0].toUpperCase() !== state.context?.id
      const fresh = result.sources?.find(s => s.kind === 'triage' && s.triggered_now && s.run_id && s.cluster_id === request.cluster_id)
      let context = result.cluster_id === state.cluster_id && !changed ? state.context : null
      if (fresh && context) context = { ...context, runId: fresh.run_id }
      update({ env: result.env, cluster_id: request.cluster_id === liveCluster ? liveCluster : result.cluster_id,
        context, freshAssessment: fresh && context && request.focus_run_id
          ? { cluster: request.cluster_id, from: request.focus_run_id, to: fresh.run_id } : null,
        messages: [...state.messages, { role: 'assistant', content: result.answer, ...result }], loading: false })
      remember(state)
    } catch (error) {
      if (controller !== active) return
      update({ loading: false, error: error.message || 'Could not get a response.' })
    } finally {
      if (controller === active) controller = null
    }
  }
  const retry = () => {
    if (!state.error || state.loading) return
    const last = state.messages.at(-1)
    if (last?.role !== 'user') return
    update({ messages: state.messages.slice(0, -1), error: null })
    return send(last.content)
  }
  return { reset, resume, send, retry, cancel, get state() { return state } }
}
