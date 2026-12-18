# Project rules

## What this project is

A presentation-analysis tool, **and** a learning project. The point is as much to
learn as to ship: **DevOps, Kubernetes, Python, and later .NET + Blazor**, one
layer at a time. See [docs/mvp-plan.md](docs/mvp-plan.md) for the staged plan.

Because this is for learning, the owner wants to **understand everything** — not
just end up with working code.

## Rules for Claude (how to help here)

1. **Ask before every new file.** Before creating any new file, say what the file
   is and why it's needed, then wait for a yes. No surprise files.
2. **Explain what and why, simply.** For any change, say in plain language what it
   does and why, before or as you do it. Prefer clarity over cleverness.
3. **One new thing at a time.** Follow the staged plan. Don't pull in a tool or
   concept before the current stage needs it.
4. **Keep it as simple as possible.** If something feels big, make the app
   simpler, not the plan bigger.
5. **Finish a stage before starting the next.** A stage is done only when it runs
   and can be demoed.
6. **Don't commit or push** unless asked.
7. **Secrets stay out of git** (`.env`, API keys). Pass them as env vars.

## Current status

- **Stage 0 (Python MVP)** — scaffolded. Files: `app.py`, `pipeline.py`,
  `gemini_analyzer.py`, `schema.py`, `prompt.md`, `requirements.txt`,
  `.env.example`, `.gitignore`. Not yet run end-to-end (needs a Gemini API key).
