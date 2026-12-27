// Keep cancelled requests from adding replies to a different conversation or scope.
export function createAssistantSession(api, publish, initialEnv = 'prod') {
  let state = { env: initialEnv, cluster_id: null, messages: [], loading: false, error: null }
  let controller = null
  const update = (patch) => { state = { ...state, ...patch }; publish(state) }
  const cancel = () => { controller?.abort(); controller = null }
  const reset = (env, cluster_id = null) => {
    cancel()
    update({ env, cluster_id, messages: [], loading: false, error: null })
  }
  const send = async (text) => {
    const message = text.trim()
    if (!message || state.loading) return
    const previous = state.messages
    const request = { env: state.env, cluster_id: state.cluster_id, message,
      history: previous.slice(-10).map((m) => ({ role: m.role, content: m.content.slice(0, 6000) })) }
    const active = new AbortController()
    controller = active
    update({ messages: [...previous, { role: 'user', content: message }], loading: true, error: null })
    try {
      const result = await api.askAssistant(request, active.signal)
      if (controller !== active) return
      update({ env: result.env, cluster_id: result.cluster_id, messages: [...state.messages, { role: 'assistant', content: result.answer, ...result }], loading: false })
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
  return { reset, send, retry, cancel, get state() { return state } }
}
