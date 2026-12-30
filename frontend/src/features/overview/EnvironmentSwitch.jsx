export const environments = [
  { id: 'prod', label: 'Production', short: 'Prod' },
  { id: 'test', label: 'Test', short: 'Test' },
  { id: 'dev', label: 'Development', short: 'Dev' },
]

export function EnvironmentSwitch({ env, onChange }) {
  return <select className="attention-select" value={env} aria-label="Attention environment"
    onChange={e => onChange(e.target.value)}>
    <option value="all">All</option>
    {environments.map(({ id, short }) => <option key={id} value={id}>{short}</option>)}
  </select>
}
