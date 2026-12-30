import { Activity, ArrowUp, Box, Crosshair, ShieldCheck, Sparkles, Ticket } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import { AnswerTrace } from './AnswerTrace.jsx'
import { Investigation } from './Investigation.jsx'
import { RecordAnswer } from './RecordAnswer.jsx'
import { findingQuestion } from '../triage/question.js'

const prompts = [
  [Box, 'Why is ImagePullBackOff happening on aks-dev01?'],
  [Activity, 'Summarize cluster health'],
  [Ticket, 'Which incidents are most urgent?'],
  [ShieldCheck, 'Which CVEs need review?'],
]

function AnswerSources({ message, onSource }) {
  const [selected, setSelected] = useState(null)
  const sources = message.sources
  if (!sources?.length) return null
  return <>
    <div className="chat-sources" aria-label="Answer sources">
      <span>Sources</span>
      {sources.map((source, index) => {
        const number = message.retrieval || message.numbered ? `[${index + 1}] ` : ''
        if (source.url) return <a key={source.id} href={source.url} target="_blank" rel="noopener noreferrer">{source.label} · {source.cluster_id}</a>
        if (source.kind === 'knowledge') return (
          <button key={source.id} aria-expanded={selected === source}
            onClick={() => setSelected(selected === source ? null : source)}>
            {number}{source.label} · {source.section}
          </button>
        )
        return <button key={source.id} onClick={() => onSource(source)}>{number}{source.label}</button>
      })}
    </div>
    {selected && <section className="knowledge-excerpt" aria-label="Source passage">
      <strong>{selected.document} · {selected.section}</strong>
      <p>{selected.excerpt}</p>
      {onSource && <button className="text-action" onClick={() => onSource(selected)}>Open in Library</button>}
    </section>}
  </>
}

function Message({ message, onSource }) {
  const bot = message.role === 'assistant'
  const sources = <AnswerSources message={message} onSource={onSource} />
  const Report = ['history', 'alert', 'cluster', 'incident'].includes(message.report?.kind) ? RecordAnswer : Investigation
  return <article className={`chat-message ${message.role}`}>
    {bot ? <div className="chat-message-label"><span className="brand-mark" aria-hidden />OpsPilot</div>
      : <span className="sr-only">You</span>}
    {bot && message.report ? <Report message={message} onSource={onSource} /> :
      <div className="chat-message-content">{message.content}</div>}
    {bot && (message.trace ? <AnswerTrace message={message}>{sources}</AnswerTrace> : sources)}
    {bot && !message.trace && message.as_of && <p className="cell-sub">Saved answer · Data as of {message.as_of.replace('T', ' ')}</p>}
  </article>
}

export function Assistant({ chat, session, onSource, leading, onContext, lab }) {
  const [draft, setDraft] = useState('')
  const transcript = useRef(null)
  const lastMessage = useRef(null)
  const input = useRef(null)
  const empty = !chat.messages.length
  const latest = chat.messages.at(-1)
  const scope = chat.cluster_id || (chat.env !== 'all' && chat.env.toUpperCase())
  const choices = lab ? [
    [Box, 'Show ImagePullBackOff alerts on kind-dev01'],
    [Activity, 'Summarize cluster health'],
    ...(leading ? [[Crosshair, findingQuestion(leading)]] : []),
  ] : leading ? [[Box, findingQuestion(leading)], ...prompts.slice(1)] : prompts

  useEffect(() => {
    if (empty) {
      setDraft('')
      return
    }
    // Keep the start of long answers readable without scrolling the whole page.
    const log = transcript.current
    const last = lastMessage.current
    if (log && last) log.scrollTop = Math.min(last.offsetTop, log.scrollHeight - log.clientHeight)
  }, [empty, chat.messages.length, chat.loading])

  const send = (text) => {
    if (!text.trim() || chat.loading) return
    session.send(text)
    setDraft('')
    input.current?.focus({ preventScroll: true })
  }

  return <section className={`assistant-chat${empty ? ' is-empty' : ''}`} aria-label="OpsPilot assistant">
    {chat.context && <div className="chat-context">
      <Crosshair size={15}/><strong>{chat.context.id}</strong><span>{chat.context.title}</span>
      {onContext && <button className="text-action" onClick={() => onContext(chat.context)}>Open</button>}
    </div>}
    {empty ? <div className="chat-welcome">
      <span className="brand-mark" aria-hidden />
      <h1>What would you like to investigate?</h1>
    </div> : <>
      <h1 className="sr-only">OpsPilot assistant</h1>
      <div className="chat-transcript" ref={transcript} role="log" aria-label="Conversation" aria-live="polite" aria-relevant="additions">
        {chat.messages.map((message, index) => <div key={index} ref={message === latest ? lastMessage : null}>
          <Message message={message} onSource={onSource} />
        </div>)}
        {chat.loading && <div className="chat-pending" role="status"><Sparkles size={16} /> Checking the evidence…</div>}
      </div>
      {!chat.loading && latest.role === 'assistant' && latest.suggestions?.length > 0 && (
        <div className="chat-followups" role="group" aria-label="Follow-up questions">
          {latest.suggestions.map(p => <button key={p} title={p} onClick={() => send(p)}>
            {actionLabel(p)}
          </button>)}
        </div>
      )}
    </>}
    {chat.error && <div className="error-note" role="alert">{chat.error} <button className="text-action" onClick={session.retry}>Try again</button></div>}
    <form className="chat-composer" onSubmit={e => { e.preventDefault(); send(draft) }}>
      <label className="sr-only" htmlFor="chat-question">Message OpsPilot</label>
      <textarea ref={input} id="chat-question" rows={1} maxLength={2000} value={draft}
        onChange={e => setDraft(e.target.value)}
        placeholder={empty ? 'Ask about a cluster, alert or incident…' : 'Ask a follow-up…'}
        onKeyDown={e => {
          if (e.key === 'Enter' && !e.shiftKey && !e.nativeEvent.isComposing) {
            e.preventDefault()
            send(draft)
          }
        }} />
      <button className="btn btn--primary" type="submit" aria-label="Send message" disabled={!draft.trim() || chat.loading}>
        <ArrowUp size={19} />
      </button>
    </form>
    {empty && <div className="chat-prompts" role="group" aria-label="Suggested questions">
      {choices.map(([Icon, text]) => <button key={text} onClick={() => send(text)}>
        <Icon size={18} aria-hidden />{text}
      </button>)}
    </div>}
    <div className="chat-disclaimer">
      {scope && <span className="chat-scope" role="status"><Crosshair size={13} aria-hidden />{scope}</span>}
      <span>{lab ? 'Read-only · Kubernetes lab · opspilot-lab' : 'Read-only · Sample data · Simulated CVE matches'}</span>
    </div>
  </section>
}

function actionLabel(question) {
  if (question === 'How can we resolve this?') return 'Show recovery steps'
  if (question === 'Have we seen this before?') return 'View similar incidents'
  if (question.startsWith('Run fresh triage for ')) return 'Run fresh triage'
  return question
}
