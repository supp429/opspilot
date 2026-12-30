import { useState } from 'react'
import { Check, Copy } from 'lucide-react'
import { briefId } from '../features/triage/cases.js'

// The short label is visual only. Always copy the complete database UUID.
export function PublicId({ uid, prefix, name }) {
  const [result, setResult] = useState('')
  if (!uid) return null
  async function copy() {
    try {
      await navigator.clipboard.writeText(uid)
      setResult('Copied')
      setTimeout(() => setResult(''), 1800)
    } catch {
      setResult(uid)
    }
  }
  return <span className="public-id">
    <button type="button" title={uid} aria-label={'Copy ' + name + ' ID ' + uid} onClick={copy}>
      {briefId(uid, prefix)}{result === 'Copied' ? <Check size={13}/> : <Copy size={12}/>}
    </button>
    {result && <span key={uid} role="status">{result}</span>}
  </span>
}
