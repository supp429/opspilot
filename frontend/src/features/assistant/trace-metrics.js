const usd = new Intl.NumberFormat('en-US', {
  style: 'currency', currency: 'USD', minimumFractionDigits: 2, maximumFractionDigits: 10,
})

export function cost(value) {
  if (!Number.isFinite(value)) return 'Cost unavailable'
  return value > 0 && value < 1e-10 ? '< $0.0000000001' : usd.format(value)
}

export function duration(ms) {
  return ms < 1000 ? `${ms} ms` : `${(ms / 1000).toFixed(2)} s`
}

export function usageSummary(calls) {
  if (!calls.length) return 'No model calls'
  const tokens = calls.map(c => c.total_tokens).filter(Number.isFinite)
  const costs = calls.map(c => c.cost_usd).filter(Number.isFinite)
  const sum = values => values.reduce((a, b) => a + b, 0)
  const tokenLabel = tokens.length ? sum(tokens).toLocaleString('en-US') + ' tokens' : 'Tokens unavailable'
  const costLabel = costs.length ? cost(sum(costs)) : 'Cost unavailable'
  const partial = values => values.length && values.length < calls.length ? ' (partial)' : ''
  return tokenLabel + partial(tokens) + ' · ' + costLabel + partial(costs)
}

export function citationLabel(trace, id) {
  const index = trace.citations.indexOf(id)
  if (index < 0) return 'Uncited'
  return trace.search ? `Cited [${index + 1}]` : 'Source'
}
