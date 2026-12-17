# Week 1: OpsPilot project brief

[All weeks](../README.md)

The project brief is available in three forms:

- [OpsPilot overview](OpsPilot-overview.pdf): the original two-page overview of the current prototype and its end goal.
- [Overview and approach](OpsPilot-overview-and-approach.pdf): the overview plus a third page on the owner's vibe coding approach.
- [Vibe coding approach](OpsPilot-vibe-coding-approach.pdf): the approach page on its own.

The overview includes genuine dark-mode screenshots from the running application using invented
CSV data. The approach page quotes `AGENTS.md`, describes the move from custom Tailwind styling
to Adminator recorded in Git, and explains the owner's choice of React with Node.js tooling over
Streamlit for a feature-rich frontend.

- `overview.html`: editable content and print layout.
- `architecture.svg`: vector architecture diagram for Phase 1.
- `screenshots/`: production overview and a rules-based triage finding.
- `render.mjs`: captures screenshots and exports the PDF with Playwright and Chromium.

The owner approved Playwright and Chromium as temporary document tooling. They are not
OpsPilot application dependencies. The renderer uses the project's existing self-hosted fonts.

To regenerate, build the frontend and run the backend locally with Claude disabled:

```sh
cd frontend
npm run build
cd ../backend
env -u ANTHROPIC_API_KEY .venv/bin/python -m uvicorn app.main:app --host 127.0.0.1 --port 8765
```

In another terminal, run the renderer from the repository root. Adjust the two temporary
tool paths if Playwright and Chromium are installed elsewhere:

```sh
OPSPILOT_PLAYWRIGHT_PATH=/tmp/opspilot-pdf-tools/node_modules/playwright/index.mjs \
PLAYWRIGHT_BROWSERS_PATH=/tmp/opspilot-pdf-browsers \
node docs/week1/render.mjs
```

Use `--pdf-only` to regenerate the PDF from the saved screenshots without starting OpsPilot.
The default application URL is `http://127.0.0.1:8765`; override it with `OPSPILOT_URL` if needed.
