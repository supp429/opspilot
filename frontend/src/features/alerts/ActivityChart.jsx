import { Bar, BarChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { Card } from '../../components/Card.jsx'
import { Sev, SEV } from '../../components/Status.jsx'

export function ActivityChart({ data }) {
  const tick = { fill: 'var(--t-light)', fontSize: 11 }
  return (
    <Card eyebrow="Activity" title="Last 12 hours" caption="Currently firing alerts by start hour and severity"
      action={<div className="sev" style={{ gap: 14, fontSize: 12, color: 'var(--t-muted)' }}>{['critical', 'warning', 'info'].map((s) => <Sev key={s} meta={SEV[s]} />)}</div>}>
      <div className="chart-box">
        <ResponsiveContainer>
          <BarChart data={data} margin={{ top: 4, right: 0, left: -28, bottom: 0 }} barCategoryGap="30%">
            <XAxis dataKey="hour" tick={tick} axisLine={false} tickLine={false} interval={1} />
            <YAxis allowDecimals={false} tickCount={4} tick={tick} axisLine={{ stroke: 'var(--border)' }} tickLine={false} />
            <Tooltip cursor={{ fill: 'var(--bg-hover)' }} contentStyle={{ background: 'var(--bg-card)', border: '1px solid var(--border)', borderRadius: 10, fontSize: 12, color: 'var(--t-base)', boxShadow: 'var(--shadow-lg)' }} />
            <Bar dataKey="info" name="Info" stackId="a" fill="var(--t-light)" stroke="var(--bg-card)" strokeWidth={2} />
            <Bar dataKey="warning" name="Warning" stackId="a" fill="var(--warning)" stroke="var(--bg-card)" strokeWidth={2} />
            <Bar dataKey="critical" name="Critical" stackId="a" fill="var(--danger)" stroke="var(--bg-card)" strokeWidth={2} radius={[4, 4, 0, 0]} />
          </BarChart>
        </ResponsiveContainer>
      </div>
    </Card>
  )
}
