import { AlertOctagon, AlertTriangle, CheckCircle2, Info, ChevronDown } from 'lucide-react'
import { useState } from 'react'

export const SEV = {
  critical: { label: 'Critical', color: 'var(--color-crit)', Icon: AlertOctagon },
  warning: { label: 'Warning', color: 'var(--color-warn)', Icon: AlertTriangle },
  info: { label: 'Info', color: 'var(--color-info)', Icon: Info },
}
export const STATUS = {
  critical: { label: 'Critical', color: 'var(--color-crit)', Icon: AlertOctagon },
  degraded: { label: 'Degraded', color: 'var(--color-warn)', Icon: AlertTriangle },
  healthy: { label: 'Healthy', color: 'var(--color-good)', Icon: CheckCircle2 },
}

export function Pill({ meta, children }) {
  const { color, Icon } = meta
  return (
    <span className="inline-flex items-center gap-1.5 rounded-full px-2 py-0.5 text-xs font-medium"
      style={{ color, background: `color-mix(in srgb, ${color} 14%, transparent)` }}>
      <Icon size={13} strokeWidth={2.2} />{children ?? meta.label}
    </span>
  )
}

export function EnvTag({ env }) {
  const c = { prod: 'text-ink bg-white/10', test: 'text-ink-2 bg-white/5', dev: 'text-ink-3 bg-white/5' }[env]
  return <span className={`rounded px-1.5 py-0.5 text-[11px] font-semibold uppercase tracking-wide ${c}`}>{env}</span>
}

export function Card({ title, right, children, className = '' }) {
  return (
    <section className={`rounded-xl border border-line bg-surface ${className}`}>
      {(title || right) && (
        <header className="flex items-center justify-between px-5 pt-4 pb-3">
          <h2 className="text-sm font-semibold text-ink">{title}</h2>
          {right}
        </header>
      )}
      <div className={title || right ? 'px-5 pb-5' : 'p-5'}>{children}</div>
    </section>
  )
}

export function Kpi({ label, value, sub, tone }) {
  return (
    <div className="rounded-xl border border-line bg-surface px-5 py-4">
      <div className="text-xs font-medium text-ink-2">{label}</div>
      <div className="num mt-1.5 text-3xl font-semibold tracking-tight" style={tone ? { color: tone } : undefined}>{value}</div>
      {sub && <div className="mt-1 text-xs text-ink-3">{sub}</div>}
    </div>
  )
}

export function Meter({ label, value }) {
  const color = value > 85 ? 'var(--color-crit)' : value > 70 ? 'var(--color-warn)' : 'var(--color-info)'
  return (
    <div>
      <div className="flex justify-between text-[11px] text-ink-2"><span>{label}</span><span className="num">{Math.round(value)}%</span></div>
      <div className="mt-1 h-1 rounded-full bg-white/10"><div className="h-1 rounded-full" style={{ width: `${Math.min(value, 100)}%`, background: color }} /></div>
    </div>
  )
}

export function Collapse({ label, children }) {
  const [open, setOpen] = useState(false)
  return (
    <div>
      <button onClick={() => setOpen(!open)} className="flex items-center gap-1 text-xs font-medium text-accent hover:underline">
        <ChevronDown size={14} className={`transition-transform ${open ? 'rotate-180' : ''}`} />{label}
      </button>
      {open && <div className="mt-2">{children}</div>}
    </div>
  )
}

export const timeAgo = (iso, asOf) => {
  const m = Math.max(0, Math.round((new Date(asOf) - new Date(iso)) / 60000))
  if (m < 60) return `${m}m ago`
  if (m < 1440) return `${Math.floor(m / 60)}h ${m % 60}m ago`
  return `${Math.floor(m / 1440)}d ago`
}

export function Logo({ size = 56 }) {
  return <img src="/logo.svg" width={size} height={size} alt="OpsPilot logo" className="drop-shadow-[0_6px_18px_rgba(45,212,191,0.18)]" />
}
