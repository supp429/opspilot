const ENVIRONMENTS = [['prod', 'Prod'], ['test', 'Test'], ['dev', 'Dev']]

export function EnvironmentSwitch({ env, onChange, includeAll = false, label = 'Environment' }) {
  const choices = includeAll ? [['all', 'All'], ...ENVIRONMENTS] : ENVIRONMENTS
  return <div className="env-switch" role="group" aria-label={label}>
    {choices.map(([id, name]) => <button key={id} type="button" aria-pressed={env === id} onClick={() => onChange(id)}>{name}</button>)}
  </div>
}
