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
8. **Infra commands are the owner's to run.** For DevOps/infrastructure work —
   Docker/podman, Kubernetes/`kubectl`, Helm, registry/CI commands, etc. — don't
   run them yourself. Explain each command and what it does, then let the owner
   type it in their own terminal. Writing or editing files is fine when asked;
   executing the infra commands is theirs, so they learn by doing.

## Current status

- **Stage 0 (Python MVP)** — done. Files: `app.py`, `pipeline.py`,
  `gemini_analyzer.py`, `schema.py`, `prompt.md`, `requirements.txt`,
  `.env`, `.gitignore`. Runs locally (`/start` → http://127.0.0.1:7860).
- **Stage 1 (Containerize)** — done. `Dockerfile` + `.dockerignore`. Built and
  run locally with **podman** (`podman build -t presentation:stage1 .` →
  `podman run --rm -p 7860:7860 --env-file .env presentation:stage1`). API key
  passed in at run time, not baked into the image.
- **Stage 2 (CI)** — done. `.github/workflows/build.yml`: on push to `main`,
  GitHub Actions builds the image and pushes it to `ghcr.io/codingcalm/presentation`,
  tagged both `:latest` and the commit `:<sha>`.
- **Stage 3 (Kubernetes, locally)** — done. Multi-node **minikube** cluster
  (`minikube start --nodes 3`, kvm2 driver) with the **ingress** addon enabled.
  Hand-written manifests in `k8s/`: `configmap.yaml` (`GEMINI_MODEL`,
  `GEMINI_TIMEOUT_S`), `deployment.yaml` (runs `ghcr.io/codingcalm/presentation:latest`,
  1 replica, env from the ConfigMap + Secret), `service.yaml` (ClusterIP on 7860),
  `ingress.yaml` (host `presentation.local`, `proxy-body-size: "0"` for uploads).
  The Gemini key lives in a Secret created out-of-band (`kubectl create secret
  generic presentation-secrets --from-env-file=.env`), never in git. Reached in
  the browser via `presentation.local` mapped to `minikube ip` in `/etc/hosts`.
  Helper skills `/cluster-up` and `/cluster-down` print the run commands (owner
  still runs infra, per rule 8).
- **Next: Stage 4 (split the app: .NET API + Python worker)** — not started. See
  [docs/mvp-plan.md](docs/mvp-plan.md).

Note: this machine has **podman**, not docker (same commands).
