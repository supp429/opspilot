import { liveCluster } from '../../services/fleet.js'

// Keep only bounded display data on this browser. Traces stay in the live session.
export const historyKey = 'opspilot-chats-v1'
const liveKey = 'opspilot-kind-chats-v1'
const maxChats = 25
const maxMessages = 40

function readKey(key) {
  try {
    const chats = JSON.parse(localStorage.getItem(key) || '[]')
    return chats.filter(c => typeof c?.id === 'string' && typeof c.title === 'string' &&
      Array.isArray(c.messages) && c.messages.length && c.messages.every(m =>
        ['assistant','user'].includes(m?.role) && typeof m.content === 'string'))
  } catch { return [] }
}

export function readChats() {
  return [...readKey(historyKey), ...readKey(liveKey)]
    .sort((a, b) => Date.parse(b.updated) - Date.parse(a.updated)).slice(0, maxChats)
}

export function saveChats(chats) {
  try {
    localStorage.setItem(historyKey, JSON.stringify(chats.filter(c => c.cluster_id !== liveCluster)))
    localStorage.setItem(liveKey, JSON.stringify(chats.filter(c => c.cluster_id === liveCluster)))
    return true
  } catch { return false }
}

export function recentChats(previous, state) {
  const { id, context, env, cluster_id } = state
  const messages = state.messages.slice(-maxMessages).map(m => ({
    role: m.role, content: m.content, as_of: m.as_of, env: m.env, cluster_id: m.cluster_id,
    report: m.report, suggestions: m.suggestions, numbered: Boolean(m.retrieval || m.numbered),
    hasSummary: Boolean(m.model || m.hasSummary),
    sources: m.sources?.map(({ url, ...source }) => source),
  }))
  const title = previous.find(c => c.id === id)?.title || state.messages[0].content.slice(0, 90)
  const next = { id, title, updated: new Date().toISOString(), context, env, cluster_id, messages }
  return [next, ...previous.filter(c => c.id !== id)].slice(0, maxChats)
}
