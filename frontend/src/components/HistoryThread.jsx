import { Box, CheckCircle2, ChevronDown, GitPullRequest, Network, Radar, ScanSearch, UserRound } from 'lucide-react'
import { applied, clock, countLabel, day, eventLabels, supervisorMode } from '../features/triage/timeline.js'

const icons = { supervisor: Network, detected: Radar, triage: ScanSearch, proposal: GitPullRequest, human: UserRound, applied: Box, verified: CheckCircle2 }

// Only append an extra history entry when coordination went beyond routine assignment.
export function supervisorEvents(run, review) {
  if (!review?.reason) return []
  return [{
    key: 'supervision-' + run.run_uid, at: run.recorded_at, kind: 'supervisor', actor: review.owner,
    title: review.outcome === 'review' ? 'Referred for human review' : 'Reviewed related evidence',
    tag: supervisorMode(review), summary: review.summary,
    body: <>
      <div className="case-pair">
        <strong>{review.reason}</strong><span>{countLabel(review.calls, 'supervisor model call')}</span>
      </div>
      {review.fallback && <p>{review.fallback}. Continued with scoped checks.</p>}
      {review.checks.map(step => <div className="supervisor-check" key={step.check}>
        <strong>{step.objective}</strong>
        <p>{step.detail}</p>
        <small>{step.selected_by === 'deepagents' ? 'Deep Agents' : step.selected_by === 'Local operator' ? 'Local operator' : 'Rules'} · {step.sources.join(' · ')}</small>
      </div>)}
      {review.model && <p className="cell-sub">Planner · {review.model}</p>}
    </>,
  }]
}

export function changeEvents(changes) {
  // Keep the executor's preflight inside a successful apply event. A
  // standalone preflight stays visible if the write failed or was interrupted.
  return changes.flatMap((c, i) => {
    const next = changes[i + 1]
    if (c.event === 'executing' && next?.change_id === c.change_id && applied(next)) return []
    const previous = changes[i - 1]
    const preflight = applied(c) && previous?.event === 'executing' && previous.change_id === c.change_id
    const human = c.actor === 'Local operator'
    return { key: 'change-' + c.id, at: c.recorded_at, actor: c.actor,
      kind: human ? 'human' : applied(c) ? 'applied' : c.event === 'verified' ? 'verified' : 'proposal',
      title: eventLabels[c.event] || (applied(c) ? 'Applied the approved change' : 'Rechecked recovery'),
      summary: c.detail,
      body: <dl className="change-facts">
        {preflight && <><dt>{clock(previous.recorded_at)} UTC</dt><dd>{previous.actor} · {previous.detail}</dd></>}
        <dt>Workload</dt><dd>Deployment/{c.workload}</dd>
        <dt>Before</dt><dd><code>{c.before_image}</code></dd>
        <dt>After</dt><dd><code>{c.after_image}</code></dd>
        <dt>Proposal</dt><dd>{c.change_id}</dd>
      </dl> }
  })
}

export function HistoryThread({ events }) {
  const ordered = [...events].sort((a, b) => Date.parse(a.at) - Date.parse(b.at))
  const showDay = ordered.length && day(ordered[0].at) !== day(ordered.at(-1).at)
  return <ol className="history-thread">
    {ordered.map(event => {
      const Icon = icons[event.kind]
      return <li className={'thread-' + event.kind} key={event.key}>
        <time dateTime={event.at} title={day(event.at) + ' · ' + clock(event.at) + ' UTC'}>
          {showDay && <span>{day(event.at).slice(0, -5)}</span>}{clock(event.at)}
        </time>
        <span className="thread-icon"><Icon size={16}/></span>
        <details open={event.expanded}>
          <summary>
            <span className="thread-heading"><strong>{event.title}</strong><span>{event.actor}</span>
              {event.tag && <small>{event.tag}</small>}</span>
            <span className="thread-description">{event.summary}</span>
            <ChevronDown size={15}/>
          </summary>
          <div className="thread-body">{event.body}</div>
        </details>
      </li>
    })}
  </ol>
}
