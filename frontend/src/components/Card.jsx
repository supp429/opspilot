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

const Arrow = () => <svg viewBox="0 0 24 24" width="14" height="14" fill="none" stroke="currentColor" strokeWidth="2"><path d="M5 12h14M13 6l6 6-6 6" /></svg>
