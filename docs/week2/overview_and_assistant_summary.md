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
  with Prod/Test/Dev selection defaulting to Prod.
- Kept incidents across all environments, ordered by P1/P2/P3 priority.
- Added a CVE review card using a saved selection from the official Kubernetes CVE
  feed. Cluster matches and triage states are clearly marked as simulated.
- Kept one "Needs immediate attention" card with previous/next arrows and its own
  All/Prod/Test/Dev selector, defaulting to All.

Feedback led us to remove the top-right environment selector. Each card filter now
uses already loaded data without reloading the page or resetting scroll. Cluster
totals, incidents and CVEs remain fleet-wide, and card filters do not change chat scope.

## Assistant integration

We built on the existing React frontend and FastAPI/LangGraph backend. The triage
agent continues to produce prioritized findings; the assistant answers questions from
operational records and those findings. The API supplies the evidence and reuses cached
triage results.

General chat starts across all environments. Contextual Ask actions carry the selected
cluster into the conversation. Replies include sources and data timestamps, with optional
Claude responses and a data-based fallback. The assistant remains read-only.

## Validation and next steps

Before merging the implementation into `main`, we checked backend and frontend tests,
the production build, and browser behavior for filtering, chat follow-ups, themes and
mobile layouts. Live cluster integrations, RAG and automated CVE updates remain future
work. This iteration established the dashboard and conversation flow using sample data.

See [Project analysis: agent and assistant](project_analysis.md) for the backend details.
