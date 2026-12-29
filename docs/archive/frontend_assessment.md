# OpsPilot frontend product assessment

**Archived assessment · 27 December 2026**

This review and its screenshots capture the dashboard before the redesign.
See the [Week 2 results](../week2/overview_and_assistant_summary.md) for what
shipped and the [enhancement tracker](../future/README.md) for open work.

## Start here

The strongest part of OpsPilot is the investigation itself. An engineer can see
affected workloads, a timeline, a likely cause and the evidence behind each check.
The biggest opportunity is to make that work visible as soon as the engineer opens
Overview. At laptop and phone widths, the highest-ranked finding is below the first
screen.

**First decision after the break.** Should the first screen lead with fleet health,
a conversation or the agent's most important finding? I recommend **Option C**.
The choice is open. Keep the fleet summary and assistant within reach.

| Direction | What the engineer sees first | Tradeoff |
| --- | --- | --- |
| A. Monitoring dashboard | Cluster health, alerts and incidents | Familiar to operators, but the agent's work is easy to miss. |
| B. AI operations workspace | A conversation and suggested questions | Good for exploration, but the operator has to know what to ask. |
| C. Autonomous SRE platform | Prioritized findings, agent activity and decisions that need attention | Gives the engineer a starting point. Requires clear evidence and reliable status indicators. |

**Proposed first iteration.** Keep React, Adminator, the compass branding and both
themes. Start with visual cleanup and the [Overview redesign](#overview-redesign).
Use existing data for this pass. Leave new pages and live agent status for later.

- Compare the current [laptop](screenshots/overview-laptop.png) and [phone](screenshots/overview-mobile.png) views with the layout below.
- Agree on the first-screen priority and how to distinguish incident priority from the agent's ranking.
- Compact the header and assistant launcher. Move the leading finding and its action into the first screen.
- Check the result at 1280 × 800, 1366 × 768, 1440 × 900 and 390 × 844 in both themes.
- Confirm that the two environment filters still work independently, without a reload or scroll reset.

The first pass succeeds if an engineer can identify the top finding, affected cluster
and next action without scrolling, then open the right investigation without losing
the selected context.

## Product assessment

These are product judgments from reviewing the running application with the local
operational dataset. They are subjective ratings. The screen measurements below
come from Chromium. The assistant review used local evidence and keyword retrieval
with hosted model calls disabled.

| Area | Rating | Assessment |
| --- | --- | --- |
| Branding and visual identity | 8/10 | The compass and wordmark are recognizable and consistent. |
| Dark mode | 9/10 | Strong foundation for an operations console. |
| Overview | 7/10 | Useful information, but the most urgent finding can be hard to reach. |
| AI assistant | 8/10 | Structured answers, timelines and citations are the clearest product differentiator. |
| Alert management | 5/10 | A long list makes it difficult to find and investigate a record. |
| Incident management | 5/10 | Limited actions from the incident table. |
| Agent visibility | 4/10 | Engineers cannot readily see what the background agent investigated. |
| Knowledge management | 3/10 | Reviewed knowledge is visible mainly through individual answers. |
| Mobile experience | 5/10 | The page requires extensive scrolling and some actions sit outside the visible table. |

## Overview redesign

The first screen should answer four questions.

1. Is the fleet healthy?
2. What needs my immediate attention?
3. What has OpsPilot already investigated?
4. What should I do next?

### Where the current layout gets in the way

| Viewport | Top of the immediate-attention card | Full Overview height |
| --- | ---: | ---: |
| 1440 × 900 | 396 px | 2,430 px |
| 1366 × 768 | 396 px | 2,430 px |
| 1280 × 800 | 934 px | 2,886 px |
| 390 × 844 | 1,371 px | 4,039 px |

At 1280 × 800 the assistant launcher grows taller and the attention card wraps
onto another row. The cluster table begins 1,348 pixels down the page. The incident
preview has its own scrollbar. On a phone, the cluster table is 690 pixels wide
inside a 320-pixel area, putting **Ask** off screen.

### Proposed layout

```text
┌──────────────────────────────────────────────────────────────────┐
│ Overview                                      Data as of …       │
├──────────────────────────────────────────────────────────────────┤
│ Ask OpsPilot …                                                →  │
├───────────────────────┬──────────────────────────────────────────┤
│ Fleet health          │ Needs immediate attention          ‹ ›   │
│                       │ All / Prod / Test / Dev                  │
│ Total clusters        │ Severity · Cluster · Environment         │
│ Healthy / Unhealthy   │ Finding and impact                       │
│ Critical / Degraded   │ Investigate                Ask OpsPilot  │
├───────────────────────┴─────────────────────┬────────────────────┤
│ Cluster health            Prod / Test / Dev │ Open incidents     │
│ Cluster · Status · Alerts · Nodes           │ Priority · Owner   │
│ Degraded operators · Ask                    │ View all           │
├─────────────────────────────────────────────┴────────────────────┤
│ Security and vulnerabilities                          View all   │
└──────────────────────────────────────────────────────────────────┘
```

- Keep one immediate-attention card with manual previous and next controls. On
  narrow screens, put the finding before the larger health and incident cards.
- Keep **All** as the attention default and **Prod** as the cluster table default.
  Keep the fleet totals, incident queue and CVE summary independent of both filters.
- Show the highest-priority incidents without a nested scrollbar. Surface ownership,
  especially for unassigned P1 incidents. Keep **View all** within reach.
- Label the two ranking systems clearly. In this snapshot the first incident was an
  unassigned P1, while the highest-ranked finding related to a P2. A short explanation
  of the affected scope and severity would clarify why the agent ranked it first.
- Summarize CVEs on Overview and move the full list to a dedicated view when available.
  Preserve the distinction between a possible match and confirmed exposure.
- Give mobile rows a compact layout that keeps status and primary actions visible.

## Make agent activity visible

The snapshot shows why investigation coverage matters. The following numbers
describe the dashboard analysis of firing alerts. The background monitor also
checks acknowledged alerts.

| Metric | Count |
| --- | ---: |
| Active alerts | 106 |
| Firing | 93 |
| Acknowledged | 13 |
| Firing alerts grouped into dashboard findings | 27 |
| Firing alerts outside those findings | 66 |
| Prioritized dashboard findings | 5 |

A compact **Agent activity** summary could show **93 firing alerts evaluated · 27
grouped into 5 findings**. Let engineers inspect the remaining alerts. Avoid implying
that the other 66 were resolved or that all 93 contributed to a finding.

Show worker status, last successful scan and recent investigations when the backend
can report them reliably. Keep the source data timestamp separate from the last scan
and the time the dashboard was refreshed.

## Investigation workflow

### Assistant

Keep the dedicated Assistant page, structured answers, workload table, timeline,
inline citations and expandable evidence. See the [current investigation](screenshots/assistant-investigation.png).

| Current experience | Recommendation |
| --- | --- |
| Fixed example prompt | Suggest questions based on the leading findings. |
| One conversation | Organize saved conversations by investigation. Explore **New investigation** as an entry point. |
| Small scope label | Keep the selected cluster and investigation visible near the conversation. |
| Actions below a long report | Make recovery steps, similar incidents and fresh triage easier to reach. |
| Navigating to chat leaves the record | Offer a contextual assistant panel beside an alert or incident. Keep full-page chat for longer work. |

The side panel would let an engineer inspect the incident, ask what changed and
check the evidence without losing their position in the queue. This adds scope and
navigation complexity, so schedule it after the Overview changes.

### Alerts and incidents

The [Alerts view](screenshots/alerts.png) contained 106 records and was about
10,000 pixels tall. Only four rows offered **Ask OpsPilot** directly. Opening
**View all triage findings** from a Dev finding returned the full list with a
production finding first.

- Add search by record ID, name, cluster and namespace. Support local filters for
  severity, environment, cluster and status, plus sorting and pagination.
- Offer consistent **Ask OpsPilot** and **Investigate** actions where supported.
  Make it clear when only a record summary is available.
- Open record details in a side panel. Link related incidents and changes to
  the exact records and preserve the originating filters when returning.
- Distinguish **Investigate this finding** from **View all findings**. The first
  should open the selected finding, including its cluster and evidence.

### Proposed investigation statuses

Keep investigation progress separate from alert and incident states. Introduce
each status only when the backend can support it.

| Status | Meaning |
| --- | --- |
| Pending | Awaiting investigation. |
| Investigating | An agent is examining the evidence. |
| Review required | An operator needs to provide input. |
| Recommendation ready | A proposed response is available. |
| Verified | Fresh evidence confirms recovery. |

The longer-term workflow is detection, investigation, recommendation, human approval,
remediation, verification and learning. See the [agent framework discussion](../future/deep_agents_framework_usage.md).

## Navigation and knowledge management

Rename **Triage** to **Investigations** as the workflow expands beyond initial
assessment. Introduce destinations as they become usable.

| Section | Proposed destinations |
| --- | --- |
| Operations | Overview, Assistant, Investigations |
| Monitoring | Clusters, Alerts, Incidents, Changes, Vulnerabilities |
| Intelligence | Agents, Knowledge Base |
| Administration | Integrations, Settings |

Start the **Knowledge Base** with search and browsing over reviewed runbooks and
resolved incidents. Let an engineer open a passage from a citation and see which
platforms and environments it applies to. Later, add suggested articles, a human
review queue, indexing status and freshness checks. Keep unreviewed findings out
of the published knowledge base.

## Visual cleanup

| Current element | Proposed change |
| --- | --- |
| Your fleet, at a glance | Use **Overview** and a compact fleet summary. |
| P1 / Phase 1 in the sidebar | Remove the development label. P1 already means incident priority. |
| Triage agent · PostgreSQL | Move storage details out of the main navigation. Show verified agent status when available. |
| Reload data | Use **Refresh**. |
| Run triage | Use **Run investigation** and make the scope clear. |
| OpenRouter, Rules-based analysis, Mixed analysis | Show the actual engine and source details inside each investigation. |
| Repeated capability and data notices | Consolidate them into a visible workspace indicator. Keep simulated CVE exposure clearly labeled. |
| Static S avatar | Remove it until there is a working user profile. |

## Recommended implementation order

Effort is relative and subject to design review.

| Order | Work | Effort |
| ---: | --- | --- |
| 1 | Branding, terminology and visual cleanup | Low |
| 2 | Overview layout and reduced scrolling | Medium |
| 3 | Alert and incident search, filters and actions | Medium |
| 4 | Investigation details and navigation | Medium |
| 5 | Agent activity and status visibility | Medium |
| 6 | Knowledge Base page | Medium |
| 7 | Contextual assistant panel | High |
| 8 | Conversation history and investigation workspace | High |
