import { useEffect, useRef, useState } from 'react'
import { api } from '../../services/api.js'
import { findingQuestion } from '../triage/question.js'
import { recordId, recordKind } from './queue.js'

export function useRecordActions({ begin, navigate, dashboard, route }) {
  const [panel, updatePanel] = useState(null)
  const [pending, setPending] = useState(null)
  const [error, setError] = useState('')
  const active = useRef(null)
  const findings = dashboard?.triage.findings || []
  useEffect(() => () => {
    active.current?.abort()
    active.current = null
  }, [dashboard, route])
  useEffect(() => {
    setPending(null)
    updatePanel(null)
    setError('')
  }, [dashboard, route])

  function setPanel(next) {
    // Dismissing a detail panel must not navigate away when a slow run finishes.
    if (active.current) {
      active.current.abort()
      active.current = null
      setPending(null)
    }
    setError('')
    updatePanel(next)
  }
  function onFinding(f) {
    navigate('triage', f.cluster_id, f.id, { runId: f.run_id, env: f.environment })
  }
  async function onRun(row) {
    if (active.current) return
    const request = new AbortController()
    active.current = request
    setPending(row.alert_id)
    setError('')
    try {
      const result = await api.investigate(row.record_id, row.environment, request.signal)
      if (!request.signal.aborted) onFinding(result.findings[0])
    } catch (e) {
      if (!request.signal.aborted) setError(e.message)
    } finally {
      if (active.current === request) {
        active.current = null
        setPending(null)
      }
    }
  }
  function onRecord(row, chatting = false, prompt = null) {
    if (chatting) {
      const id = recordId(row)
      const message = row.alertname === 'ImagePullBackOff'
        ? `Why is ImagePullBackOff happening for ${id} on ${row.cluster_id}?`
        : `Tell me about ${recordKind(row).toLowerCase()} ${id} on ${row.cluster_id}`
      begin(prompt || message, row.cluster_id, { id, title: row.alertname || row.short_description, cluster: row.cluster_id })
    }
    setPanel({ row, chatting })
  }
  function onChat(f) {
    begin(findingQuestion(f), f.cluster_id, { id: f.alert_ids[0], title: f.title, cluster: f.cluster_id,
      runId: f.run_id, findingId: f.id, env: f.environment })
    setPanel({ chatting: true })
  }
  function onReference(id, finding) {
    const { alerts, incidents } = dashboard
    const row = [...alerts, ...incidents].find(r => r.cluster_id === finding.cluster_id && recordId(r) === id)
    if (row) return onRecord(row)
    const change = finding.related_changes.find(c => c.change_id === id)
    if (change) return onRecord({ ...change, cluster_id: finding.cluster_id, environment: finding.environment })
    setError('This record is no longer in the active snapshot.')
  }
  return { panel, setPanel, error, actions: { findings, pending, onRecord, onRun, onFinding, onChat, onReference } }
}
