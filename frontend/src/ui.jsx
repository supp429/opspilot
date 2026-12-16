/* Severity and status map onto Adminator's semantic tokens. */
export const SEV = {
  critical: { label: 'Critical', color: 'var(--danger)', badge: 'danger' },
  warning: { label: 'Warning', color: 'var(--warning)', badge: 'warning' },
  info: { label: 'Info', color: 'var(--t-light)', badge: 'info' },
}
export const STATUS = {
  critical: { label: 'Critical', color: 'var(--danger)', badge: 'danger' },
  degraded: { label: 'Degraded', color: 'var(--warning)', badge: 'warning' },
  healthy: { label: 'Healthy', color: 'var(--success)', badge: 'success' },
}

export const Marker = ({ color }) => <span className="marker" style={{ background: color }} aria-hidden />

/* Status is always marker + word, never color alone */
export const Sev = ({ meta }) => <span className="sev"><Marker color={meta.color} />{meta.label}</span>

export const Badge = ({ kind = 'primary', children, title }) => <span className={`badge ${kind}`} title={title}>{children}</span>

export function Card({ eyebrow, title, caption, action, className = 'col-12', children }) {
  return (
    <section className={`${className} card`}>
      {(title || action) && (
        <div className="card-head">
          <div className="card-title-wrap">
            {eyebrow && <span className="eyebrow">{eyebrow}</span>}
            <h2 className="card-title">{title}</h2>
            {caption && <p className="insight-caption">{caption}</p>}
          </div>
          {action}
        </div>
      )}
      {children}
    </section>
  )
}

export const CardAction = ({ children, onClick }) => (
  <button type="button" className="card-action" onClick={onClick}>{children}<Arrow /></button>
)

export const Arrow = () => <svg viewBox="0 0 24 24" width="14" height="14" fill="none" stroke="currentColor" strokeWidth="2"><path d="M5 12h14M13 6l6 6-6 6" /></svg>

export const timeAgo = (iso, asOf) => {
  const m = Math.max(0, Math.round((new Date(asOf) - new Date(iso)) / 60000))
  if (m < 60) return `${m}m ago`
  if (m < 1440) return `${Math.floor(m / 60)}h ${m % 60}m ago`
  return `${Math.floor(m / 1440)}d ago`
}
