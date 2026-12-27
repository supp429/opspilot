import { AssistantLauncher } from '../assistant/AssistantLauncher.jsx'
import { Attention } from './Attention.jsx'
import { ClusterHealth, ClusterTable } from './Clusters.jsx'
import { IncidentSummary } from './IncidentSummary.jsx'
import { Vulnerabilities } from './Vulnerabilities.jsx'

export function Overview({ overview, incidents, triage, env, onEnv, onNav, onAsk }) {
  return <>
    <AssistantLauncher onAsk={onAsk} />
    <ClusterHealth k={overview.kpis} />
    <IncidentSummary incidents={incidents} onNav={onNav} onAsk={onAsk} />
    <Attention triage={triage} onAsk={onAsk} onNav={onNav} />
    <ClusterTable clusters={overview.clusters} env={env} onEnv={onEnv} onNav={onNav} onAsk={onAsk} />
    <Vulnerabilities rows={overview.vulnerabilities ?? []} onAsk={onAsk} />
  </>
}
