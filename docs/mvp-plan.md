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

## Stage 0 — Python MVP, local only (no DevOps yet) ✅ Done

> The Python code (`pipeline.py`, `gemini_analyzer.py`, `schema.py`, `prompt.md`)
> now lives in `worker/` — it moved there in Stage 4. The old Gradio `app.py` is
> retired in Stage 5 (replaced by the React UI).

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

## Stage 1 — Containerize it (first DevOps step) ✅ Done

> This machine has **podman**, not docker (same commands). Built with
> `podman build -t presentation:stage1 .` and run with `podman run --rm -p
> 7860:7860 --env-file .env presentation:stage1`.

**Goal:** the same app, now running inside Docker. Nothing about the app changes.

- Write a `Dockerfile` for the Python app.
- Build and run it locally: `docker build` → `docker run`.
- Pass the API key as an env var, not baked into the image.
- A `.dockerignore`.

**Done when:** `docker run` gives you the exact same Gradio app in the browser.

**Learning:** images vs. containers, layers, build cache, ports, env vars, why
secrets must not live in the image.

---

## Stage 2 — Continuous Integration (CI) ✅ Done

> `.github/workflows/build.yml` runs on push to `main` and pushes to
> `ghcr.io/codingcalm/presentation-*`, tagged `:latest` and the commit `:<sha>`.
> (Since Stage 4 it builds two images — `-api` and `-worker`.)

**Goal:** every push builds the image automatically.

- A GitHub Actions workflow: on push, build the Docker image (and run any tests).
- Push the image to a registry (GitHub Container Registry — `ghcr.io` — is free
  and simple).

**Done when:** pushing to `main` produces a tagged image in the registry with no
manual steps.

**Learning:** CI pipelines, build/test/publish, image tags, registry auth.

---

## Stage 3 — Kubernetes, locally ✅ Done

> Multi-node **minikube** (`minikube start --nodes 3`, later cut to 2 nodes to save
> RAM; kvm2 driver) with the
> **ingress** addon. Hand-written manifests in `k8s/`. The Gemini key lives in a
> Secret created out-of-band (`kubectl create secret generic
> presentation-secrets --from-env-file=.env`), never in git. Reached via
> `presentation.local` mapped to `minikube ip` in `/etc/hosts`. Helper skills
> `/cluster-up` and `/cluster-down` print the commands (owner runs infra).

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

## Stage 4 — Split the app: .NET API + Python worker ✅ Done

> **The queue we chose: Redis** (stock `redis:7` image). The API `POST /jobs`
> stores the audio in Redis and pushes the job id onto a `jobs` list; the worker
> polls with `RPOP` (not blocking `BRPOP` — that times out against rootless
> podman) and writes status + report back to Redis. Code: `api/` (ASP.NET Core
> minimal API, .NET 10) and `worker/` (the moved Python). Services find each
> other by DNS name inside the cluster. `k8s/`: `redis.yaml`, `api.yaml`,
> `worker.yaml`; `configmap.yaml` adds `REDIS_URL`; `ingress.yaml` points at
> `presentation-api:8080`.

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

## Stage 5 — React front end ✅ Done

> Hand-written **React + TypeScript** SPA (Vite) in `ui/`, served by **nginx**.
> `ingress.yaml` now has two hosts (`presentation.local` → UI,
> `api.presentation.local` → API) and the API got **CORS**. CI builds a third
> image, `ghcr.io/codingcalm/presentation-ui`; Gradio retired. Verified
> end-to-end in the cluster (upload → report) on ghcr images.
> **Follow-up, also done — runtime-config (dev/prod):** one UI image now serves
> any environment. `config.js` is generated at container start from the
> `API_BASE_URL` env var (set via the `presentation-config` ConfigMap), so the
> API address is chosen at runtime instead of baked in at build time
> (`VITE_API_BASE_URL` is now just the local-dev fallback). See `CLAUDE.md` for
> the full detail.

**Goal:** replace Gradio with a real UI.

- **React + TypeScript** app (Vite) in a new `ui/` folder, hand-written so every
  file is understood. One page: pick an audio file, click Analysera, watch the
  status, then show the report.
- **Why React, not Blazor Server:** Blazor Server keeps each user's state in one
  pod's memory, so scaling out needs sticky sessions — which fights the whole
  point of the Redis queue (scale freely). A React SPA is **static files** and the
  .NET API is **stateless**, so both scale to any number of replicas. The heavy
  work is already in the worker.
- The browser calls the API **directly**, so the API gets its **own host**
  (`api.presentation.local`) and we turn on **CORS** in the API (a few lines,
  `AddCors` + `UseCors`) — a core web concept worth learning rather than routing
  around. React reads the API address from `VITE_API_BASE_URL` (baked in at build
  time: `.env.development` → localhost, `.env.production` → `api.presentation.local`).
- Served by **nginx** (static files) in its own image. Flow: `POST /jobs`, then
  poll `GET /jobs/{id}` until `done` / `error`.
- Its own `Dockerfile` (node build → nginx) + `nginx.conf` (SPA fallback) +
  `.dockerignore`; a `k8s/ui.yaml` (Deployment + Service, nginx on port 80);
  `ingress.yaml` now has **two hosts** — `presentation.local` → UI,
  `api.presentation.local` → API (add both to `/etc/hosts`). CI builds a third
  image, `ghcr.io/codingcalm/presentation-ui` (set Public once after first push).
- **Retire Gradio:** delete `worker/app.py` and drop `gradio` from
  `worker/requirements.txt` (only `app.py` used it). The `/start` and `/stop`
  skills now run the Vite dev server instead of the old Gradio app.

**Done when:** the whole flow — upload → analyze → report — happens in the React
UI, all served from Kubernetes.

**Learning:** React + TypeScript basics, calling an API from a browser SPA, CORS
and why it exists, building and serving static files with nginx, serving a front
end from k8s, routing two apps/hosts behind one ingress.

---

## Stage 6 — DevOps polish (optional, when ready)

Add these only when the earlier stages are solid. Pick one at a time:

- **Helm ✅ Done** — the `k8s/` manifests are now also packaged as a reusable
  chart in `chart/` (one `helm install` deploys the whole app). Kept simple:
  only the values that vary (images, tag, pullPolicy, replicas, config, hosts)
  live in `values.yaml`; resource names stay fixed so cross-service DNS works;
  the Gemini key stays out of the chart (out-of-band Secret). The hand-written
  `k8s/` manifests are kept as a reference to compare against. See `CLAUDE.md`
  for the full detail.
- **Secrets management ✅ Done** — Sealed Secrets: the Gemini key is committed
  *encrypted* in `k8s/sealed-secret.yaml`, and only the controller in the cluster can
  unlock it into the normal Secret `presentation-secrets`. Verified: the Secret was
  recreated within 5s of being deleted. Later option in the cloud: External Secrets.
- **Observability** — build this up in small steps, one at a time:
  1. **Health & readiness probes ✅ Done** — the API exposes `/healthz`
     (liveness → restart if the process stops answering) and `/readyz`
     (readiness → PING Redis; drop out of Service endpoints while Redis is
     unreachable, *without* a restart), wired into `k8s/api.yaml` and
     `chart/templates/api.yaml`. Tested live by scaling Redis to 0: the API went
     `READY 0/1` but stayed `Running` (no restart), and traffic paused. Learned:
     `replicas=0` (pod gone, empty endpoints, 503) ≠ readiness (pod up but out of
     endpoints) ≠ liveness (restart); `/readyz` currently *times out* rather than
     returning 503 because StackExchange.Redis hangs on reconnect; and the
     **worker crashes into `CrashLoopBackOff`** when Redis disappears (it assumes
     Redis is always there — `r.ping()` at startup and `r.rpop()` in the loop are
     unguarded). Open follow-ups parked below.
     - **UI probes ✅ Done** — liveness + readiness
       on `/` (:80) in `k8s/ui.yaml` and `chart/templates/ui.yaml`. They check nginx
       only, never the API, so an API outage can't take the UI down too.
       Verified by deleting `index.html` in the running pod: `READY 0/1`, then a
       liveness restart ~10s later, then `1/1` again.
     - **Worker probe: parked on purpose** — a crash already restarts the worker, we
       have never seen it hang, and a badly tuned liveness probe could kill a healthy
       job. If it is ever needed: a loop heartbeat, not `/metrics` (own thread).
  2. **Metrics endpoints** — expose `/metrics` in Prometheus text format.
     - **API ✅ Done** — added the `prometheus-net.AspNetCore` package and two
       lines in `Program.cs` (`app.UseHttpMetrics()` + `app.MapMetrics()`), so the
       API serves `/metrics` on :8080 with auto-collected HTTP stats
       (`http_requests_received_total`, `http_request_duration_seconds` histogram)
       plus .NET runtime metrics. Deployed the Helm way:
       `helm upgrade presentation ./chart --set imageTag=<commit-sha>` (CI tags each
       build `:latest` **and** `:<sha>`; bumping the tag forces a deterministic
       rollout — no `kubectl rollout restart` needed). Verified in-cluster via
       `kubectl port-forward deployment/presentation-api 8080:8080` + `curl /metrics`
       (the only traffic so far is the probes themselves hitting `/healthz`/`/readyz`).
     - **Worker ✅ Done** — the worker had no HTTP server, so we added
       `prometheus-client` and `start_http_server(8000)` in a background thread
       (`worker/worker.py`), exposing OUR OWN metrics: `jobs_processed_total`,
       `jobs_failed_total` (incremented symmetrically in the loop) and a
       `jobs_queue_depth` gauge (`LLEN jobs` each poll). The worker had **no
       Service** (nothing calls into it) → added one in `k8s/worker.yaml` +
       `chart/templates/worker.yaml` purely so Prometheus can reach
       `presentation-worker:8000` by DNS, plus a 2nd static scrape target in
       `prometheus.yaml`. Both targets verified `UP`. Caveat (in the file comments):
       a ClusterIP Service load-balances, so a single static target is correct only
       while the worker runs **1 replica** — scaling out is the trigger to move to
       Kubernetes service discovery (parked). (Bonus: that HTTP server is also what a
       future worker readiness probe would use.)
  3. **Prometheus ✅ Done** — deploy into the cluster and scrape
     the `/metrics` endpoints. **Approach taken:** hand-wrote it first (same
     "understand it before Helm" habit as `k8s/`), as ONE new file
     `k8s/monitoring/prometheus.yaml` holding three objects:
     (a) a **ConfigMap** with a minimal `prometheus.yml` whose scrape config points
     at the **static target** `presentation-api:8080` (Service DNS, like how the app
     finds `redis`) — deliberately skipping Kubernetes service discovery + RBAC for
     now; (b) a **Deployment** running the official `prom/prometheus` image, mounting
     that config; (c) a **Service**. Reach the Prometheus UI via `kubectl port-forward`
     (no ingress needed yet); confirm the API shows up as a target in state `UP`, then
     run a first PromQL query. Kept separate from the app chart/`k8s/` because
     monitoring is its own concern. The worker is added as a second scrape target
     once its `/metrics` exists.
     **Done (2026-12-22):** one file `k8s/monitoring/prometheus.yaml` (ConfigMap +
     `prom/prometheus` Deployment mounting it at `/etc/prometheus` + Service :9090),
     no Ingress and no PVC (metrics in memory) on purpose. `kubectl apply` →
     reached the UI via `kubectl port-forward deployment/prometheus 9091:9090`
     (local 9090 was busy; the left port is just the laptop side). Status → Targets
     shows `presentation-api`, and `up{job="presentation-api"}` returns `1`.
     **Deliberately NOT in Helm** (same "understand it hand-written first" habit;
     the real-world path later is the `kube-prometheus-stack` chart / Prometheus
     Operator with `ServiceMonitor` objects — parked as its own future step).
  4. **Grafana ✅ Done** — hand-wrote `k8s/monitoring/grafana.yaml` (ConfigMap +
     Deployment + Service), same shape as `prometheus.yaml`: no Ingress (reached via
     `kubectl port-forward deployment/grafana 3000:3000`), no PVC. The Prometheus
     data source is **provisioned as code** — a ConfigMap mounted at
     `/etc/grafana/provisioning/datasources`, pointing at `http://prometheus:9090`
     with `access: proxy` (the Grafana *server* queries Prometheus over cluster DNS,
     not the browser). Login `admin`/`admin`; built a first panel on
     `jobs_queue_depth` / `jobs_processed_total`. This is the goal of the
     observability track — and it's exactly what **Azure Managed Prometheus + Azure
     Managed Grafana** run under the hood (same tools; Azure = push/App-Insights +
     managed, here = pull + self-hosted, so you see the machinery).

  Parked follow-ups from step 1: make `/readyz` fail fast (short Redis command
  timeout → real 503 instead of a probe timeout); decide the worker's story
  ("let it crash" + k8s restart, vs. catch Redis errors and retry).
  Parked from step 4: **persistence** — no PVC means UI-built Grafana dashboards and
  Prometheus data vanish on pod restart (`minikube stop/start`); add a PVC and/or
  dashboards-as-code (provision dashboard JSON via ConfigMap, like the data source).
  Also parked: scaling the worker past 1 replica needs Prometheus service discovery
  (replace the static `presentation-worker` target).
- **Persistent Redis (PVC) ✅ Done** — a 1Gi PVC `redis-data` mounted at `/data`, AOF turned on
  (`--appendonly yes`) and `strategy: Recreate`, in `k8s/redis.yaml` and
  `chart/templates/redis.yaml`. Uses storage class `csi-hostpath-sc` (chart value
  `redis.storageClass`) because minikube's default provisioner doesn't support
  multi-node clusters; needs `minikube addons enable csi-hostpath-driver`. Verified: a
  test key survived deleting the Redis pod twice. Follow-up ✅ Done:
  jobs expire after 7 days (TTL set in `api/Program.cs`), verified with `redis-cli TTL`.
- **GitOps ✅ Done** — Argo CD v3.6.7 is installed (namespace `argocd`) and
  `argocd/application.yaml` points it at `chart/` on `main`. First manual sync done;
  automated sync (`selfHeal` on, `prune` off) verified live: a manual scale was
  reverted in ~1s, and a `replicas.ui` change rolled out by `git push` alone. Needs
  `argocd/network-policy.yaml`: minikube's kernel lacks `NETFILTER_NETLINK_GLUE_CT`, so
  kindnet drops replies to any pod selected by a NetworkPolicy.
- **A tag per image** — the cluster runs on per-image SHA tags (verified); the CI step that
  commits the tag has not run in GitHub Actions yet. Each image has its own
  SHA tag in `chart/values.yaml`; after a build, CI commits the new tag and Argo CD
  deploys it. No more `rollout restart`.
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
