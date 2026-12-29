export const environments = [
  { id: 'prod', label: 'Production', short: 'Prod' },
  { id: 'test', label: 'Test', short: 'Test' },
  { id: 'dev', label: 'Development', short: 'Dev' },
]

export function EnvironmentSwitch({ env, onChange }) {
  return <div className="env-switch" role="group" aria-label="Attention environment">
    {[{ id: 'all', short: 'All' }, ...environments].map(({ id, short }) =>
      <button key={id} type="button" aria-pressed={env === id} onClick={() => onChange(id)}>{short}</button>)}
  </div>
}
