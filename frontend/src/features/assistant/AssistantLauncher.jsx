import { ArrowRight, Sparkles } from 'lucide-react'
import { useState } from 'react'

export function AssistantLauncher({ onAsk }) {
  const [question, setQuestion] = useState('')
  return <section className="assistant-launcher col-12" aria-label="Ask OpsPilot">
    <div className="assistant-intro"><span className="assistant-symbol"><Sparkles size={22} /></span><div><h2>Ask OpsPilot</h2><p>Explore health, incidents and triage with your read-only assistant.</p></div></div>
    <form onSubmit={(e) => { e.preventDefault(); if (question.trim()) { onAsk(question.trim()); setQuestion('') } }}>
      <label className="sr-only" htmlFor="overview-question">Ask about your environment</label>
      <input id="overview-question" value={question} onChange={(e) => setQuestion(e.target.value)} maxLength={2000} placeholder="What needs my attention?" />
      <button className="btn btn--primary" type="submit" disabled={!question.trim()}><ArrowRight size={17} /><span className="sr-only">Send question</span></button>
    </form>
    <div className="prompt-links"><button onClick={() => onAsk('Summarize cluster health')}>Cluster health</button><button onClick={() => onAsk('Which incidents are most urgent?')}>Urgent incidents</button><button onClick={() => onAsk('Which CVEs need review?')}>CVE triage</button></div>
  </section>
}
