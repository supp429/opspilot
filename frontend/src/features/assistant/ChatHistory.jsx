import { useState } from 'react'
import { MessageSquare, SquarePen, Trash2 } from 'lucide-react'

export function ChatHistory({ chats, active, onNew, onResume, onDelete, unsaved }) {
  const [search, setSearch] = useState('')
  const [confirm, setConfirm] = useState(null)
  const visible = chats.filter(c => [c.title, c.cluster_id, c.context?.title, c.context?.id].join(' ').toLowerCase().includes(search.trim().toLowerCase()))
  return <section className="chat-library">
    <button className="btn btn--ghost" onClick={onNew}><SquarePen size={15}/>New chat</button>
    <input type="search" placeholder="Search chats and records" aria-label="Search chats" value={search} onChange={e => setSearch(e.target.value)}/>
    <p className="cell-sub">{unsaved ? 'Browser storage unavailable or full. Changes are in memory only.' :
      'Saved on this browser · 25 recent chats · Up to 40 messages each. Answer traces stay in the active chat.'}</p>
    {visible.map(c => <div key={c.id} className="history-choice">
      <button aria-current={active === c.id ? 'true' : undefined} onClick={() => onResume(c)}>
        <MessageSquare size={15}/><span>{c.title}<small>{[c.context?.id, c.cluster_id || c.env.toUpperCase(), new Date(c.updated).toLocaleDateString()].filter(Boolean).join(' · ')}</small></span>
      </button>
      {confirm === c.id ? <span><button className="text-action critical-text" onClick={() => { onDelete(c.id); setConfirm(null) }}>Delete</button>
        <button className="text-action" onClick={() => setConfirm(null)}>Cancel</button></span> :
        <button className="icon-btn" aria-label={'Delete ' + c.title} onClick={() => setConfirm(c.id)}><Trash2/></button>}
    </div>)}
    {!visible.length && <p className="empty-note">{search ? 'No matching chats.' : 'Your conversations will appear here after the first reply.'}</p>}
  </section>
}
