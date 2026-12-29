import { useEffect, useRef, useState } from 'react'
import { api } from '../../services/api.js'
import { readChats, recentChats, saveChats } from './history.js'
import { createAssistantSession } from './session.js'

export function useConversations() {
  const [chats, setChats] = useState(readChats)
  const [unsaved, setUnsaved] = useState(false)
  const latest = useRef(chats)
  const [chat, setChat] = useState(null)
  function store(next) {
    latest.current = next
    setChats(next)
    setUnsaved(!saveChats(next))
  }
  const [session] = useState(() => createAssistantSession(api, setChat, 'all', state =>
    store(recentChats(latest.current, state))))
  useEffect(() => () => session.cancel(), [session])

  function begin(message, cluster = null, context = null) {
    const current = session.state
    if (current.loading || current.env !== 'all' || current.cluster_id !== cluster ||
        current.context?.id !== context?.id || current.context?.runId !== context?.runId) {
      session.reset('all', cluster, context)
    }
    session.send(message)
  }
  function remove(id) {
    if (session.state.id === id) session.reset('all')
    store(latest.current.filter(c => c.id !== id))
  }
  return { chats, chat: chat || session.state, session, begin, remove, unsaved }
}
