export const Badge = ({ kind = 'primary', children, title }) => <span className={`badge ${kind}`} title={title}>{children}</span>
