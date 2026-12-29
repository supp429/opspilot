# Week 2: Overview refactoring and assistant integration

We evolved the Overview into a fleet dashboard with a conversational entry point. The
goal was to make urgent issues visible immediately and let users ask follow-up questions
about cluster health, incidents and triage.

## Approach

We first discussed whether the Overview should become a chat-only page. We agreed to
retain the operational overview and add an assistant: users need to see problems before
they know which questions to ask. An "Ask OpsPilot" launcher and contextual Ask actions
connect the dashboard to a dedicated Assistant page.

We worked iteratively: discuss the layout, implement it, review the running site, then
refine it from the owner's feedback. Reviewing scrolling and environment selection in
the browser helped clarify which information should stay fleet-wide and which controls
should affect only one card.

## Overview changes

- Consolidated the top-level health indicators into one cluster total with a
  healthy/unhealthy graphic. Firing-alert and not-ready-node counts moved into the
  cluster table.
- Added a cluster table with firing alerts, unhealthy nodes and degraded operators,
  initially filtered to Prod. The final layout displays Production, Test and
  Development as three groups so engineers can compare them directly.
- Kept incidents across all environments, ordered by P1/P2/P3 priority.
- Added a CVE review card using a saved selection from the official Kubernetes CVE
  feed. Cluster matches and triage states are clearly marked as simulated.
- Kept one "Needs immediate attention" card with previous/next arrows and its own
  All/Prod/Test/Dev selector, defaulting to All.

Feedback led us to remove the top-right environment selector. The attention filter
uses already loaded data without reloading the page or resetting scroll. Cluster
totals, incidents and CVEs remain fleet-wide. The filter leaves chat scope unchanged.

## Assistant integration

We built on the existing React frontend and FastAPI/LangGraph backend. The triage
agent continues to produce prioritized findings; the assistant answers questions from
operational records and those findings. The API supplies the evidence and reuses cached
triage results.

General chat starts across all environments. Contextual Ask actions carry the selected
cluster or record into the conversation. A side panel lets engineers ask questions
without losing their place in the alert or incident queue. They can reopen saved
conversations in the same browser.

For image pull failures, the assistant combines alert evidence with cited passages
from the [reviewed knowledge base](rag_database_architecture.md). Engineers can
inspect the retrieved passages and open a saved investigation from the answer.

## Validation

We ran backend and frontend tests, built the frontend and checked filtering, chat
follow-ups, themes and mobile layouts in the browser. The [guided investigation](submission.md)
shows how to repeat the image pull example with the sample data.

The [early integration snapshot](project_analysis.md) documents the first version
of the assistant and triage agent.
