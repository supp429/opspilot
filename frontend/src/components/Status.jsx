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
