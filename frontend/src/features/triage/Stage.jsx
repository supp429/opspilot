import { CheckCircle2, CircleDashed, ClipboardCheck, ListChecks, TriangleAlert } from 'lucide-react'
import { stages } from '../overview/operations.js'

const icons = { review: TriangleAlert, approval: ClipboardCheck, resolved: CheckCircle2, triaged: ListChecks }
export function Stage({ stage, label }) {
  const Icon = icons[stage] || CircleDashed
  const [name, color] = stages[stage]
  return <span className={'case-stage badge ' + (stage === 'review' ? 'warning' : color)}><Icon size={14}/>{label || name}</span>
}
