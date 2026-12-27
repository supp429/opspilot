export function Brand({ compact = false, onOverview }) {
  return (
    <a className={`brand opspilot-brand${compact ? ' brand--compact' : ''}`} href="#overview"
      aria-label="OpsPilot overview" title="OpsPilot overview"
      onClick={(event) => { event.preventDefault(); onOverview() }}>
      <span className="brand-logo opspilot" aria-hidden="true"><span className="brand-mark" /></span>
      <span className="brand-text">
        <span className="brand-name">Ops<span className="brand-accent">Pilot</span></span>
        {!compact && <span className="brand-tag">Agentic SRE</span>}
      </span>
    </a>
  )
}
