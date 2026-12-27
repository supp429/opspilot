const engineNames = { gpt: 'OpenAI', openrouter: 'OpenRouter', claude: 'Claude', retrieval: 'Retrieved guidance', mixed: 'Mixed analysis' }

export function engineLabel(engine, model, fallback = 'Rules-based analysis') {
  const name = engineNames[engine] || fallback
  return model ? name + ' · ' + model : name
}

/* Severity and status map onto Adminator's semantic tokens. */
export const timeAgo = (iso, asOf) => {
  const m = Math.max(0, Math.round((new Date(asOf) - new Date(iso)) / 60000))
  if (m < 60) return `${m}m ago`
  if (m < 1440) return `${Math.floor(m / 60)}h ${m % 60}m ago`
  return `${Math.floor(m / 1440)}d ago`
}
