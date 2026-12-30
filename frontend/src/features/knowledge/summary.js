// One reviewed file can produce several passages. Only the latter are indexed.
export function knowledgeSummary({ passages, storage, obsolete }) {
  const documents = new Map()
  const categories = new Map()
  let indexed = 0
  let embedded = 0
  for (const p of passages) {
    documents.set(p.document, p.kind)
    if (!categories.has(p.category)) categories.set(p.category, new Set())
    categories.get(p.category).add(p.document)
    if (p.indexed) {
      indexed++
      if (p.embedded) embedded++
    }
  }
  const kinds = [...documents.values()]
  return {
    documents: documents.size,
    runbooks: kinds.filter(k => k === 'runbook').length,
    cases: kinds.filter(k => k === 'case').length,
    categories: Array.from(categories, ([key, docs]) => ({ key, count: docs.size }))
      .sort((a, b) => b.count - a.count || a.key.localeCompare(b.key)),
    passages: passages.length,
    index: storage === 'postgres' ? { indexed, embedded, obsolete, pending: passages.length - indexed } : null,
  }
}

export function categoryLabel(key) {
  const labels = { access: 'Registry access', manifest: 'Image manifests', operator: 'Cluster operators', dns: 'DNS' }
  return labels[key] ?? key.replaceAll('_', ' ').replace(/^./, c => c.toUpperCase())
}
