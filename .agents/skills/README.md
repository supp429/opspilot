# Project agent skills

Add reusable workflows for coding assistants in this folder, one directory per skill.
These files support development of OpsPilot; they are not loaded by its LangGraph triage agent.

## Layout for a future skill

```text
.agents/skills/
  <skill-name>/
    SKILL.md             Required: metadata and workflow instructions
    scripts/             Optional: executable helpers
    references/          Optional: supporting documentation
    assets/              Optional: templates and output resources
    agents/
      openai.yaml        Optional: Codex UI metadata and tool dependencies
```

Create the optional folders only when a skill needs them. No skills are installed yet.

## Add a skill

1. Create a folder with a descriptive lowercase, hyphenated name, such as `review-triage`.
2. Add `SKILL.md` using the starter below. Match `name` to the folder name and replace
   the example description and instructions with the actual workflow.
3. Link supporting files from `SKILL.md` and explain when to read or run them.
4. Try the skill on a representative task and check the result before relying on it.

```markdown
---
name: review-triage
description: Review changes to OpsPilot triage findings for evidence quality and read-only behavior.
---

# Review triage

Read the repository's AGENTS.md before starting.

Describe the inputs to inspect, the review steps, and the expected output here.
```

Repository conventions and approval requirements remain in [AGENTS.md](../../AGENTS.md).
Keep skill instructions focused on their workflow instead of duplicating those rules.

Codex discovers project skills from `.agents/skills/`. In Codex CLI or the IDE extension,
invoke a skill with `$skill-name` or find it with `/skills`. If a new skill does not appear,
restart Codex.

See the [official skills guide](https://learn.chatgpt.com/docs/build-skills) for the format
and discovery behavior.
