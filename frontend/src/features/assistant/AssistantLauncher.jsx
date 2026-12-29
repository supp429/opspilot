import { ArrowRight, Sparkles } from 'lucide-react'
import { useState } from 'react'

const prompts = [
  ['Cluster health', 'Summarize cluster health'],
  ['Urgent incidents', 'Which incidents are most urgent?'],
  ['CVE triage', 'Which CVEs need review?'],
]

export function AssistantLauncher({ onAsk }) {
  const [question, setQuestion] = useState('')
  return <form className="assistant-launcher col-12" aria-label="Ask OpsPilot"
    onSubmit={e => { e.preventDefault(); if (question.trim()) onAsk(question.trim()) }}>
    <label htmlFor="overview-question"><Sparkles size={19} /><span>Ask OpsPilot</span></label>
    <input id="overview-question" value={question} onChange={e => setQuestion(e.target.value)}
      maxLength={2000} placeholder="Ask about a cluster, alert or incident…" />
    {!question && <div className="prompt-links">
      {prompts.map(([label, prompt]) => <button type="button" key={label} onClick={() => onAsk(prompt)}>{label}</button>)}
    </div>}
    <button className="btn btn--primary" aria-label="Send question" type="submit" disabled={!question.trim()}><ArrowRight size={17} /></button>
  </form>
}
