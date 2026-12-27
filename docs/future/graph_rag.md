# Graph RAG for OpsPilot

This is a proposal for a future week. The first question to test is whether four
workloads reporting the same error share the same dependency.

The [Week 2 hybrid search design](../week2/rag_database_architecture.md) retrieves
runbooks and past incident notes using semantic search and BM25. Graph RAG would add
another source of evidence. Starting with an alert, OpsPilot could follow recorded
links from the affected workload to its dependencies, recent changes and other
workloads that rely on them. GPT could then cite both the operational records and
the relevant guidance when explaining what to check next.

## Which questions need a graph?

| Operator question | Retrieval approach |
| --- | --- |
| How do I resolve `ImagePullBackOff`? | Hybrid search for runbooks and diagnostic steps |
| Have we resolved a similar failure before? | Hybrid search for past incidents and resolution notes |
| What changed on a dependency before the failure? | Graph traversal from the workload to its dependencies and change records |
| What do the failing applications have in common? | Graph traversal to find shared dependencies |
| Which other applications could be affected? | Reverse traversal from the dependency to its consumers |
| What is the likely cause and how should we respond? | Combine graph evidence with guidance from hybrid search |

## Example investigation on `aks-dev01`

In the sample data, change `CHG004033` scheduled a registry credential rotation
for December 15, 2026. Its planned window ended at 20:54. The record is marked
closed but gives no actual completion time. The first of four `ImagePullBackOff`
alerts fired at 21:05. The alerts in `payments`, `search`, `catalog`
and `orders` all report an unauthorized registry pull. Incident `INC0041169`
describes image pull failures across multiple namespaces.

The diagram adds **hypothetical inventory** to those records. The assignments to
credentials A and B and the alert-free `inventory` workload illustrate what a
future discovery step could reveal. The current CSVs do not establish these links.

```mermaid
flowchart TD
    CH[Change CHG004033] -->|Rotated| CA[Registry credential A]
    CA -->|Used by| C[catalog]
    CA -->|Used by| O[orders]
    CA -->|Used by| P[payments]
    CA -->|Used by| I[inventory]
    CB[Registry credential B] -->|Used by| S[search]
    C --> F[ImagePullBackOff]
    O --> F
    P --> F
    S --> F
    I --> N[No active alerts]
    F -->|Related incident| INC[INC0041169]
    style CA fill:#b45309,color:#fff
    style F fill:#b91c1c,color:#fff
    style N fill:#15803d,color:#fff
```

If inventory verified these links, the triage agent could recommend three checks.

1. **Investigate credential A** for `catalog`, `orders` and `payments`. Check
   which credential each failing pod used and compare registry authentication
   events with the rotation time. The timing alone cannot establish the cause.
2. **Check `search` separately.** It uses credential B. Look for an issue with B
   or a registry problem that could explain failures across both credentials.
3. **Flag `inventory` as potentially affected.** Its next image pull could fail
   even though it has no active alert. Keep it out of the confirmed failure count.

The first useful test is whether OpsPilot can make these distinctions and cite
the supporting records. If the credential mappings are missing, it should say
what remains unknown and ask for verification before grouping the failures.

## Where graph retrieval fits in triage

LangGraph coordinates the investigation. The infrastructure graph records which
resources depend on one another. The triage agent would retrieve relevant paths
and document passages before asking hosted GPT to assess the evidence.

```mermaid
flowchart TD
    M[Monitoring agent] --> T[Triage agent]
    T --> E[Collect evidence for the affected cluster]
    E --> H[Hybrid search]
    E --> G[Graph retrieval]
    subgraph Knowledge[Operational knowledge]
        R[Runbooks]
        I[Past incidents]
        N[Resolution notes]
    end
    subgraph Relationships[Infrastructure relationships]
        C[Cluster topology]
        D[Workload dependencies]
        A[Changes and alerts]
        V[Historical observations]
    end
    H --> Knowledge
    G --> Relationships
    Knowledge -->|Cited passages| L[Hosted GPT]
    Relationships -->|Paths with sources and timestamps| L
    L --> X[Root cause hypothesis]
    L --> Y[Impact assessment]
    L --> Z[Recommended resolution]
    X --> U[Human review]
    Y --> U
    Z --> U
```

### Keeping dependency evidence trustworthy

The knowledge agent would record the source and verification time for each
relationship. Inventory or configuration can confirm that a workload uses a
credential. Similar alerts and incident notes can suggest a connection to check.
Even a verified dependency needs separate evidence to establish why it failed.

For the sample investigation, apply the five-minute freshness rule.

- At triage start, recheck a dependency if its last verification predates the
  failure or is more than five minutes old.
- Reuse a verified observation for follow-up questions within that window unless
  a relevant change or conflicting evidence calls it into question.
- If verification fails, show the last known relationship and its timestamp.
  Mark its current state as unknown.
- Preserve earlier observations with the investigation so a later configuration
  change does not rewrite the evidence available at incident time.

## How the agents could use the graph

| Agent or interface | Example use |
| --- | --- |
| Monitoring agent | Group alerts that share a verified dependency. |
| Triage agent | Trace recent changes and identify other workloads at risk. |
| Knowledge agent | Refresh relationships and preserve their history and sources. |
| Change management agent | Estimate which clusters, namespaces and applications a planned upgrade could affect. |
| CVE agent | Find workloads that depend on a component named in an advisory and flag them for review. |
| Operator agent | Identify dependencies and risks before proposing a remediation for human approval. |
| Assistant | Answer questions such as “Which other applications use this credential?” with supporting records. |

## Suggested implementation sequence

1. Complete Week 2 hybrid retrieval with PostgreSQL in Docker, `pgvector`,
   `pg_textsearch` and cited answers from hosted GPT.
2. Model the example using sample inventory. Later, collect read-only inventory
   through the Kubernetes/OpenShift MCP server.
3. Have the knowledge agent maintain verified relationships and their history.
4. Add graph retrieval to triage and test the credential rotation scenario with
   verified, missing and stale observations.
5. Extend the same queries to change planning. Before a storage upgrade, an
   operator could ask which applications, namespaces and clusters depend on it.

**Open decision.** Once the inventory and queries are clear, evaluate whether
PostgreSQL relationship tables are sufficient or a dedicated graph database is
worth operating. The production knowledge store and retrieval software must
remain open source and self-hostable without a vendor subscription.
