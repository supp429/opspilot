import { Activity, ArrowUp, MessageSquare, ShieldAlert, Ticket } from 'lucide-react'
import { useEffect, useState } from 'react'

const prompts = [
  [Activity, 'Cluster health', 'Summarize cluster health'],
  [Ticket, 'Urgent incidents', 'Which incidents are most urgent?'],
  [ShieldAlert, 'CVE triage', 'Which CVEs need review?'],
]

export function useAssistantShortcut() {
  useEffect(() => {
    function focusQuestion(event) {
      if (!(event.ctrlKey || event.metaKey) || event.altKey || event.shiftKey ||
          event.isComposing || event.key.toLowerCase() !== 'k') return
      const scope = document.querySelector('dialog[open]') || document
      const input = scope.querySelector('#chat-question, #quick-question, #overview-question')
      if (!input || input.disabled) return
      event.preventDefault()
      input.focus()
    }
    window.addEventListener('keydown', focusQuestion)
    return () => window.removeEventListener('keydown', focusQuestion)
  }, [])
}

export function AssistantLauncher({ onAsk, lab, compact = false, scope, disabled }) {
  const [question, setQuestion] = useState('')
  const id = compact ? 'quick-question' : 'overview-question'
  const shortcut = /Mac|iPad|iPhone/.test(globalThis.navigator?.platform) ? '⌘ K' : 'Ctrl K'
  const choices = lab ? [
    [Activity, 'Image pull alerts', 'Show ImagePullBackOff alerts on kind-dev01'],
    [MessageSquare, 'Investigate', 'Why is ImagePullBackOff happening in kind-dev01?'],
  ] : prompts
  function submit(event) {
    event.preventDefault()
    if (!question.trim() || disabled) return
    onAsk(question.trim())
    setQuestion('')
  }
  return <form className={compact ? 'quick-ask' : 'assistant-launcher col-12'} aria-label="Ask OpsPilot" onSubmit={submit}>
    {!compact && <label htmlFor={id}><span className="brand-mark" aria-hidden/>Ask OpsPilot</label>}
    <div className="ask-field">
      {compact && <span className="brand-mark" aria-hidden/>}
      <input id={id} value={question} onChange={e => setQuestion(e.target.value)}
        aria-label={compact ? scope || 'Ask OpsPilot' : undefined} aria-keyshortcuts="Control+k Meta+k"
        maxLength={2000} disabled={disabled} autoComplete="off"
        placeholder={compact ? scope || 'Ask OpsPilot…' : 'Ask about a cluster, alert or incident…'} />
      {!question && <kbd aria-hidden>{shortcut}</kbd>}
      {(!compact || question) && <button className="btn btn--primary" aria-label="Send question" type="submit"
        disabled={disabled || !question.trim()}><ArrowUp size={18}/></button>}
    </div>
    {!compact && <div className="prompt-links">
      {choices.map(([Icon, label, prompt]) => <button type="button" key={label} onClick={() => onAsk(prompt)}>
        <Icon size={14}/>{label}
      </button>)}
    </div>}
  </form>
}
