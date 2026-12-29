import { AssistantLauncher } from '../assistant/AssistantLauncher.jsx'
import { Attention } from './Attention.jsx'
import { ClusterHealth, ClusterTable, groupClusters } from './Clusters.jsx'
import { IncidentSummary } from './IncidentSummary.jsx'
import { Vulnerabilities } from './Vulnerabilities.jsx'

export function Overview({ overview, incidents, triage, attention, onAttention, onNav, onAsk }) {
  const groups = groupClusters(overview.clusters)
  return <>
    <AssistantLauncher onAsk={onAsk} />
    <ClusterHealth k={overview.kpis} groups={groups} />
    <Attention triage={triage} selection={attention} onSelect={onAttention} onAsk={onAsk} onNav={onNav} />
    <ClusterTable groups={groups} onNav={onNav} onAsk={onAsk} />
    <div className="overview-queue">
      <IncidentSummary incidents={incidents} onNav={onNav} onAsk={onAsk} />
      <Vulnerabilities rows={overview.vulnerabilities ?? []} onAsk={onAsk} />
    </div>
  </>
}
