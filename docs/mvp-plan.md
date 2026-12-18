# Presentation Analysis — MVP Plan

A tool that takes a recording of a presentation and returns feedback (structure,
strengths, improvements, pace, filler words, a score). Built in small stages so
each one teaches **one** new thing —  the app, then DevOps and Kubernetes,
then .NET + Blazor.

> **Guiding rule: keep every stage as simple as possible.**
> Don't add a tool until the current stage hurts without it. Each stage must run
> and be demoable on its own before moving on.

---

## The two tracks

This project runs on two tracks at the same time:

1. **Product track** — the app grows from a Python script into a multi-service
   system (Python worker + .NET API + Blazor UI).
2. **Learning track** — DevOps and Kubernetes skills, added one layer at a time
   on top of whatever the app currently is.

The stages below interleave them on purpose.

---

## Stage 0 — Python MVP, local only (no DevOps yet)

**Goal:** a working analyzer on your machine. Nothing else.

- `Gradio` app (`app.py`) — upload an audio file.
- `pipeline.py` — `run_pipeline()`, saves output to `runs/<jobId>/`.
- `gemini_analyzer.py` — uploads the audio to **Gemini 3.8 Flash**, which listens,
  transcribes (keeping "ehm"), and evaluates.
- `prompt.md` — the coaching prompt (role, criteria, Swedish).
- `schema.py` — a Pydantic model so the report has the **same fields every time**:
  `summary · structure · strengths(3) · improvements(3) · filler_words · pace ·
  tone · moments(time+comment) · score 1–10`.
- Output: `report.json`, shown back in Gradio.

**No** librosa, no video, no .NET, no containers, no queue.

**Done when:** a 20-minute file produces a report in ~2 min, the report always
has the same fields, and it flags the right problem in 4 of 5 test recordings
(good / monotone / ehm / too fast / long silence).

**Learning:** Python project layout, `uv`/`venv`, environment variables for the
API key, `.gitignore`. No DevOps yet — resist it.

---

## Stage 1 — Containerize it (first DevOps step)

**Goal:** the same app, now running inside Docker. Nothing about the app changes.

- Write a `Dockerfile` for the Python app.
- Build and run it locally: `docker build` → `docker run`.
- Pass the API key as an env var, not baked into the image.
- A `.dockerignore`.

**Done when:** `docker run` gives you the exact same Gradio app in the browser.

**Learning:** images vs. containers, layers, build cache, ports, env vars, why
secrets must not live in the image.

---

## Stage 2 — Continuous Integration (CI)

**Goal:** every push builds the image automatically.

- A GitHub Actions workflow: on push, build the Docker image (and run any tests).
- Push the image to a registry (GitHub Container Registry — `ghcr.io` — is free
  and simple).

**Done when:** pushing to `main` produces a tagged image in the registry with no
manual steps.

**Learning:** CI pipelines, build/test/publish, image tags, registry auth.

---

## Stage 3 — Kubernetes, locally

**Goal:** run the container in a real Kubernetes cluster on your own machine.

- Local cluster with **minikube**, started **multi-node** (`minikube start
  --nodes 3`) for a taste of scheduling across nodes. (Already installed; podman
  here, so a VM driver like `kvm2` rather than docker.) kubeadm — building a
  cluster by hand — is parked as a separate later exercise, not Stage 3.
- Write plain YAML manifests (keep it hand-written first — understand it before
  Helm):
  - `Deployment` — runs the container.
  - `Service` — reach it inside the cluster.
  - `Ingress` — reach it from the browser.
  - `Secret` — the Gemini API key.
  - `ConfigMap` — non-secret config.
- `kubectl apply -f k8s/`.

**Done when:** the Gradio app is reachable in the browser, served from a pod, and
you can `kubectl delete` + `apply` to redeploy.

**Learning:** pods, deployments, services, ingress, config vs. secrets, `kubectl`
basics, reading logs with `kubectl logs`.

---

## Stage 4 — Split the app: .NET API + Python worker

**Goal:** turn the single app into services — the point where .NET enters.

- **.NET (ASP.NET Core) API** becomes the front door: accepts an upload, creates a
  job, hands it off.
- **Python worker** keeps doing the Gemini analysis (its code barely changes).
- A simple **queue** between them (start with the simplest thing that works — even
  a shared volume or a lightweight queue — don't reach for Kafka).
- Each service gets its own `Dockerfile` and its own `Deployment` in Kubernetes.

**Done when:** you upload via the .NET API, the Python worker picks up the job and
produces `report.json`, and both run as separate pods in the cluster.

**Learning:** multi-service architecture, service-to-service communication inside
k8s, running two different runtimes in one cluster, scaling one service
independently (`kubectl scale`).

---

## Stage 5 — Blazor front end

**Goal:** replace Gradio with a real UI.

- **Blazor** app: upload a presentation, see job status, view the report nicely.
- Talks to the .NET API.
- Its own `Dockerfile` + `Deployment` + `Service` + `Ingress`.

**Done when:** the whole flow — upload → analyze → report — happens in the Blazor
UI, all served from Kubernetes.

**Learning:** Blazor basics, calling an API from the front end, serving a SPA/front
end from k8s, routing multiple apps behind one ingress.

---

## Stage 6 — DevOps polish (optional, when ready)

Add these only when the earlier stages are solid. Pick one at a time:

- **Helm** — package the YAML into a reusable chart instead of raw manifests.
- **Secrets management** — stop committing even encrypted secrets; use sealed
  secrets or an external store.
- **Observability** — health/readiness probes, then logs/metrics (e.g. Prometheus
  + Grafana).
- **GitOps** — Argo CD or Flux: the cluster syncs itself from this repo.
- **Managed cluster** — move from local k3d to a cheap managed cluster to see the
  real thing.

**Learning:** this is where "DevOps" stops being scripts and becomes a system.

---

## Later / Phase 2 of the product (not the MVP)

From the whiteboard, parked on purpose:

- **librosa** — measure pauses, volume, and pitch (semitones) locally and feed the
  numbers to Gemini; enables graphs and tracking progress over time.
- `audio.wav` (16 kHz mono via `ffmpeg`) as the **master clock** (t=0 at start).
- Shared event format: `{ "t_start_ms", "t_end_ms", "source", "type" }`.
- Green = your own local Python (free). Orange = cloud AI (costs money).

**Not in scope for the MVP at all:** video, KB-Whisper, a dedicated .NET queue
service beyond the simple one above, a coaching agent, RAG.

---

## Cost note

- Gemini 3.8 Flash: **0 kr** on the free tier, otherwise ≈ **0.6 kr per 20 min**.
- Everything else in this plan (Docker, k3d/kind, GitHub Actions, ghcr.io) is free
  for this scale.

---

## How to use this document

- Finish a stage completely — **running and demoable** — before starting the next.
- If a stage feels big, it's a sign to make the app simpler, not the plan bigger.
- Keep notes per stage (what broke, what you learned) alongside this file in
  `docs/`.
