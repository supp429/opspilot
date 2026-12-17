import { ArrowUp, MessageSquare, RotateCcw, Sparkles } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import { Badge } from './ui.jsx'

export function Assistant({ chat, session, clusters, onSource }) {
  const [draft, setDraft] = useState('')
  const end = useRef(null)
  const input = useRef(null)
  useEffect(() => { end.current?.scrollIntoView({ block: 'nearest', behavior: 'smooth' }) }, [chat.messages.length, chat.loading])
  useEffect(() => { setDraft('') }, [chat.env])
  const send = (message) => { if (message.trim() && !chat.loading) { session.send(message); setDraft(''); input.current?.focus() } }
  const prompts = ['Summarize cluster health', 'Which incidents are most urgent?', 'What needs triage?', 'Which CVEs need review?']
  const latest = chat.messages.at(-1)
  return <section className="card assistant-card col-12" aria-label="OpsPilot assistant">
    <div className="chat-toolbar"><div className="chat-identity"><Sparkles size={20} /><strong>OpsPilot assistant</strong><Badge kind="info">Read-only</Badge></div>
      <div className="chat-scope"><label htmlFor="chat-cluster">{chat.env === 'all' ? 'All environments' : chat.env.toUpperCase()}</label><select id="chat-cluster" value={chat.cluster_id ?? ''} onChange={(e) => session.reset('all', e.target.value || null)}><option value="">{chat.env === 'all' ? 'All clusters' : `All ${chat.env} clusters`}</option>{clusters.map((c) => <option key={c.cluster_id} value={c.cluster_id}>{c.cluster_id}</option>)}</select><button className="icon-btn" aria-label="New conversation" onClick={() => session.reset('all')}><RotateCcw size={16} /></button></div>
    </div>
    <div className="chat-transcript" role="log" aria-label="Conversation" aria-live="polite" aria-relevant="additions">
      {!chat.messages.length && <div className="chat-welcome"><span className="assistant-symbol"><MessageSquare size={28} /></span><h2>What would you like to investigate?</h2><p>Ask about your clusters, related incidents, triage findings or CVEs. Answers use the current sample data and include their sources.</p><div className="chat-prompts">{prompts.map((p) => <button key={p} onClick={() => send(p)}>{p}<ArrowUp size={15} /></button>)}</div></div>}
      {chat.messages.map((m, i) => <article key={i} className={`chat-message ${m.role}`}><div className="chat-message-label">{m.role === 'user' ? 'You' : 'OpsPilot'}{m.role === 'assistant' && <span>{m.engine === 'claude' ? 'Claude' : 'Data lookup'} · {m.cluster_id ?? m.env} · Data as of {m.as_of.replace('T', ' ')}</span>}</div><div className="chat-message-content">{m.content}</div>{m.sources?.length > 0 && <div className="chat-sources" aria-label="Answer sources"><span>Sources</span>{m.sources.map((s) => s.url ? <a key={s.id} href={s.url} target="_blank" rel="noopener noreferrer">{s.label} · {s.cluster_id}</a> : <button key={s.id} onClick={() => onSource(s)}>{s.label}</button>)}</div>}</article>)}
      {chat.loading && <div className="chat-pending" role="status"><Sparkles size={16} /> Reviewing the selected snapshot…</div>}
      <div ref={end} />
    </div>
    {chat.error && <div className="error-note" role="alert">{chat.error} <button className="text-action" onClick={session.retry}>Try again</button></div>}
    {!chat.loading && latest?.role === 'assistant' && <div className="chat-followups">{latest.suggestions.map((p) => <button key={p} onClick={() => send(p)}>{p}</button>)}</div>}
    <form className="chat-composer" onSubmit={(e) => { e.preventDefault(); send(draft) }}><label className="sr-only" htmlFor="chat-question">Message OpsPilot</label><textarea ref={input} id="chat-question" rows={2} maxLength={2000} value={draft} onChange={(e) => setDraft(e.target.value)} placeholder={`Ask about ${chat.cluster_id ?? `${chat.env} clusters`}…`} onKeyDown={(e) => { if (e.key === 'Enter' && !e.shiftKey && !e.nativeEvent.isComposing) { e.preventDefault(); send(draft) } }} /><button className="btn btn--primary" type="submit" aria-label="Send message" disabled={!draft.trim() || chat.loading}><ArrowUp size={18} /></button></form>
    <p className="chat-disclaimer">Sample operational data · No changes are executed · CVE cluster matches are simulated</p>
  </section>
}
