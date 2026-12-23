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
9. **Keep the knowledge base current.** Whenever we learn or build something new,
   update [docs/knowledge-db.md](docs/knowledge-db.md) (the running learning log) as
   part of the same work — not only `CLAUDE.md` and `docs/mvp-plan.md`. Capture the
   *why* and the gotchas, in the same plain, teaching tone. Do this unprompted.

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
  **Now 2 nodes** (`minikube`, `minikube-m02`): `m03` was drained and deleted to free
  ~2 GB RAM on the laptop. Don't delete `m02`: the Redis disk lives there.
  Hand-written manifests in `k8s/`: `configmap.yaml` (`GEMINI_MODEL`,
  `GEMINI_TIMEOUT_S`), `deployment.yaml` (runs `ghcr.io/codingcalm/presentation:latest`,
  1 replica, env from the ConfigMap + Secret), `service.yaml` (ClusterIP on 7860),
  `ingress.yaml` (host `presentation.local`, `proxy-body-size: "0"` for uploads).
  The Gemini key lives in a Secret created out-of-band (`kubectl create secret
  generic presentation-secrets --from-env-file=.env`), never in git. Reached in
  the browser via `presentation.local` mapped to `minikube ip` in `/etc/hosts`.
  Helper skills `/cluster-up` and `/cluster-down` print the run commands (owner
  still runs infra, per rule 8).
- **Stage 4 (split the app: .NET API + Python worker)** — done. The single Gradio
  app is now three services talking over a Redis queue.
  - **`api/`** — ASP.NET Core minimal API (.NET 10), the front door: `POST /jobs`
    stores the audio in Redis + pushes the job id onto the `jobs` list; `GET
    /jobs/{id}` returns status + report. Own multi-stage `Dockerfile`.
  - **`worker/`** — the Python code moved here. `worker.py` polls the queue with
    `RPOP` (not blocking `BRPOP` — that times out against rootless podman), runs
    the unchanged Gemini analysis, writes status + report back to Redis (and
    `runs/<id>/report.json`). Own `Dockerfile`. Old Gradio `app.py` kept for now
    (`/start` updated to `worker/`); still pulls in `gradio` — trimmed in Stage 5.
  - **Redis** — the queue, stock `redis:7` image.
  - `k8s/`: `redis.yaml` + `api.yaml` (Deployment+Service each), `worker.yaml`
    (Deployment only — nothing calls in to it), `configmap.yaml` adds
    `REDIS_URL=redis://redis:6379`, `ingress.yaml` now points at
    `presentation-api:8080`. Services find each other by name via cluster DNS.
    Old `deployment.yaml`/`service.yaml` removed.
  - CI (`build.yml`) now builds **two** images (`presentation-api`,
    `presentation-worker`) from `api/` and `worker/`; old root `Dockerfile` removed.
    The two new ghcr packages must be set **Public** once, after the first push.
  - Verified end-to-end in the cluster: upload via ingress → queue → worker →
    Gemini → `done` report, three pods over the multi-node cluster. Locally (path A)
    images are built with podman and `minikube image load`-ed (tar fallback since
    podman); path B is the CI images from ghcr.
- **Stage 5 (React front end)** — done. New `ui/` service: a hand-written
  **React + TypeScript** SPA (Vite), served by **nginx**. One page (`src/App.tsx`):
  upload audio → `POST /jobs` → poll `GET /jobs/{id}` → render the report.
  (Chose React over Blazor Server so the UI stays stateless and scales freely with
  the Redis queue; Blazor Server would need sticky sessions.) The browser calls the
  API **directly**, so the API got its **own host** and **CORS**: `api/Program.cs`
  adds `AddCors`/`UseCors` (origins from `CORS_ORIGINS`, default
  `http://presentation.local` + `http://localhost:7860`). React reads
  `VITE_API_BASE_URL` (baked at build: `.env.development` → localhost,
  `.env.production` → `api.presentation.local`). Own `Dockerfile` (node build →
  nginx) + `nginx.conf` (SPA fallback) + `.dockerignore`; `k8s/ui.yaml`
  (Deployment+Service, nginx on :80); `ingress.yaml` now has **two hosts** —
  `presentation.local` → UI, `api.presentation.local` → API (both need `/etc/hosts`
  entries). CI builds a third image, `ghcr.io/codingcalm/presentation-ui` (set
  Public once after first push). Gradio retired: `worker/app.py` deleted, `gradio`
  dropped from `worker/requirements.txt`; `/start` + `/stop` run the Vite dev
  server. Builds clean locally (`npm run build` in `ui/`, `dotnet build api/`).
  Deployed and verified end-to-end in the cluster via **path B (ghcr)**: pushed
  `main` → CI built & published all three images → `kubectl apply -f k8s/` on the
  3-node cluster, every pod pulled from ghcr and reached Running → upload through
  the React UI returned a `done` report. For the ghcr path the three Deployments
  (`api.yaml`, `worker.yaml`, `ui.yaml`) were switched from
  `imagePullPolicy: IfNotPresent` to **`Always`**, so each node pulls CI's current
  `:latest` instead of a stale side-loaded copy; all three ghcr packages
  (`presentation-api`, `-worker`, `-ui`) confirmed **Public**.

  **Runtime-config follow-up (dev/prod), done.** The UI no longer bakes the API
  URL into the bundle at build time (that froze one image to one environment).
  Now `ui/index.html` loads `/config.js`, which sets `window.__APP_CONFIG__`;
  `App.tsx` reads that first and falls back to Vite's `VITE_API_BASE_URL` (now
  just the local-dev default). In the nginx image, `ui/40-config.sh` (dropped in
  `/docker-entrypoint.d/`, so the base image runs it before nginx starts) writes
  `config.js` from `$API_BASE_URL` at container start; `ui/public/config.js` is
  the `npm run dev` default. So **one image serves any environment without a
  rebuild**: `k8s/ui.yaml` injects `API_BASE_URL` from the `presentation-config`
  ConfigMap, and changing that value + `kubectl rollout restart deployment/presentation-ui`
  repoints the UI (verified in-cluster by flipping to a staging host and back).
  Note: a plain ConfigMap/Secret-as-env change needs a `rollout restart` to take
  effect; a Deployment spec change rolls out on `apply` by itself. Parked ideas:
  [docs/phase-2-ideas.md](docs/phase-2-ideas.md). See [docs/mvp-plan.md](docs/mvp-plan.md).

- **Stage 6 (DevOps polish)** — in progress, one item at a time.
  - **Observability → step 1, health/readiness probes — done.** First step of the
    observability track (the goal is Prometheus + Grafana). The API exposes
    `/healthz` (liveness) and `/readyz` (readiness, PINGs Redis), wired into both
    `k8s/api.yaml` and `chart/templates/api.yaml` (`livenessProbe`/`readinessProbe`).
    Verified live: scaling `redis` to 0 took the API to `READY 0/1` while it stayed
    `Running` (readiness pauses traffic, no restart), and the **worker** fell into
    `CrashLoopBackOff` (it has no HTTP server and assumes Redis is always up —
    unguarded `r.ping()`/`r.rpop()` in `worker/worker.py`). Note: `/readyz` times
    out rather than returning 503 when Redis is gone (StackExchange.Redis hangs on
    reconnect). Next steps + parked follow-ups in [docs/mvp-plan.md](docs/mvp-plan.md)
    (Stage 6 → Observability). **UI probes — done, verified in-cluster:**
    liveness + readiness on `/` (:80) in `k8s/ui.yaml` + `chart/templates/ui.yaml`,
    checking nginx only (not the API). Tested by deleting `index.html` in the pod:
    `READY 0/1`, then a liveness restart ~10s later that healed it. The worker has no probe,
    **parked on purpose** (crashes already restart it; a bad liveness probe could
    kill a healthy job).
  - **Observability → step 2, metrics endpoints — done.** The API
    now serves Prometheus metrics on `/metrics` (:8080): added the
    `prometheus-net.AspNetCore` package to `api/Presentation.Api.csproj` and two
    lines in `api/Program.cs` (`app.UseHttpMetrics()` before the endpoints,
    `app.MapMetrics()` before `app.Run()`) — auto-collected HTTP request
    count/latency-histogram + .NET runtime metrics, no custom code. Shipped via the
    Helm-native path: `helm upgrade presentation ./chart --set imageTag=<sha>` (CI
    tags every build `:latest` AND `:<sha>`; bumping `imageTag` forces a
    deterministic rollout, so no `kubectl rollout restart` and no reliance on the
    moving `:latest`). Verified in-cluster with `kubectl port-forward` + `curl
    /metrics`. **Worker — done too:** it had no HTTP server, so we added
    `prometheus-client` and `prometheus_client.start_http_server(8000)` in a
    background thread (`worker/worker.py`), exposing our own metrics —
    `jobs_processed_total`, `jobs_failed_total` (incremented symmetrically in the
    loop) and a `jobs_queue_depth` gauge (set from `LLEN jobs` each poll). The worker
    had **no Service** (nothing calls into it), so we added one in `k8s/worker.yaml` +
    `chart/templates/worker.yaml` purely so Prometheus can reach
    `presentation-worker:8000` by DNS, plus a second static scrape target in
    `k8s/monitoring/prometheus.yaml`. Caveat baked into the comments: a ClusterIP
    Service load-balances, so a single static target is correct only while the worker
    runs **1 replica** — scaling it out is the trigger to move to Kubernetes service
    discovery (parked). Verified both targets `UP` (`up{job=...}` = 1).
  - **Observability → step 3, Prometheus — done.** Hand-wrote one file,
    `k8s/monitoring/prometheus.yaml` (new `k8s/monitoring/` folder, kept separate
    from the app `k8s/`/chart — monitoring is its own concern): a ConfigMap holding
    `prometheus.yml` with ONE static scrape target `presentation-api:8080` (Service
    DNS, like how the app finds `redis`; no k8s service discovery/RBAC yet), a
    `prom/prometheus` Deployment mounting that config at `/etc/prometheus`, and a
    Service (:9090). No Ingress and no PVC (metrics in memory) on purpose. Deployed
    with `kubectl apply -f k8s/monitoring/prometheus.yaml`; reached the Prometheus
    UI via `kubectl port-forward deployment/prometheus 9091:9090` (local 9090 was
    busy — the left port is just the laptop side, the right is the pod's). Verified:
    Status → Targets shows `presentation-api`, and the query
    `up{job="presentation-api"}` returns `1`. **Deliberately NOT in Helm** (same
    "understand it hand-written first" habit as `k8s/`; the real-world path later is
    the `kube-prometheus-stack` chart / Prometheus Operator with `ServiceMonitor`
    objects — parked). Full plan in
    [docs/mvp-plan.md](docs/mvp-plan.md) (Stage 6 → Observability).
  - **Observability → step 4, Grafana — done.** Hand-wrote
    `k8s/monitoring/grafana.yaml` (ConfigMap + Deployment + Service), same shape as
    `prometheus.yaml` — no Ingress (reached via `kubectl port-forward
    deployment/grafana 3000:3000`), no PVC. The Prometheus **data source is
    provisioned as code**: a ConfigMap mounted at
    `/etc/grafana/provisioning/datasources`, pointing at `http://prometheus:9090`
    with `access: proxy` (the Grafana *server*, not the browser, queries Prometheus
    over cluster DNS — so the internal `prometheus` name resolves; browser→Grafana is
    the port-forward tunnel). Login `admin`/`admin`. Built a first panel on
    `jobs_queue_depth` / `jobs_processed_total`. Completes the observability track's
    goal (Prometheus + Grafana, hand-wired to learn what Azure Managed Prometheus /
    Managed Grafana do under the hood — same tools; Azure's are push/App-Insights-
    style + managed, ours pull + self-hosted). **Parked:** persistence — without a
    PVC, UI-built Grafana dashboards and Prometheus TSDB data are lost on pod restart
    (`minikube stop/start`); fix later via a PVC and/or dashboards-as-code (provision
    dashboard JSON via ConfigMap, same pattern as the data source). Neither Grafana
    nor Prometheus is in Helm (same "hand-written first" habit).
  - **Persistent Redis (PVC) — done.** PVC
    `redis-data` (1Gi) on `/data`, AOF on, `strategy: Recreate`, in `k8s/redis.yaml` +
    `chart/templates/redis.yaml` (the chart keeps the PVC on `helm uninstall`).
    Storage class `csi-hostpath-sc` (chart value `redis.storageClass`): needs
    `minikube addons enable csi-hostpath-driver`, since minikube's default
    provisioner doesn't support multi-node clusters. Verified: a test key survived
    deleting the Redis pod twice. Gotcha: switching an existing Deployment to
    `Recreate` made `helm upgrade` fail (`rollingUpdate: Forbidden`); fixed by
    deleting the Deployment and upgrading again. Prometheus/Grafana still have no PVC.
    **Job TTL — done, verified in-cluster:** `api/Program.cs` expires each
    job's keys 7 days after upload; the worker's `HSET` keeps the TTL.
  - **Sealed Secrets — done.** The Gemini key is now in git *encrypted*, in
    `k8s/sealed-secret.yaml`; the controller (own Helm release `sealed-secrets` in
    `kube-system`, named `sealed-secrets-controller`) unlocks it into the Secret
    `presentation-secrets`. The worker and the chart are unchanged, and the file is
    not part of the chart. Verified: a deleted Secret was recreated within 5s. Keep
    `.env`: a new cluster has a new private key, so the file must be re-sealed.
  - **GitOps (Argo CD) — done.** v3.6.7 in namespace `argocd`;
    `argocd/application.yaml` tracks `chart/` on `main`. Synced once by hand; automated
    sync (`selfHeal` on, `prune` off) verified (manual scale reverted;
    `replicas.ui: 2` rolled out by push alone). `argocd/network-policy.yaml`
    (allow all ingress in `argocd`) is required: minikube's kernel lacks
    `NETFILTER_NETLINK_GLUE_CT`, so kindnet drops replies to any pod selected by a
    NetworkPolicy. Both files are applied by hand.
    **Tag per image (live in the cluster; the CI step has not run in Actions yet):** `images.<name>.{repository,tag}` in
    `chart/values.yaml` replaced the shared `imageTag`; `build.yml` step 7 commits the new
    SHA after a build, so Argo deploys code changes too. `git pull` after CI has run.
    Don't run `helm upgrade/uninstall presentation` once Argo has taken over.
  - **Helm — done.** The hand-written `k8s/` manifests are now also packaged as a
    Helm chart in `chart/` (one release installs the whole app). Kept deliberately
    simple ("enkelt först"): same per-service split as `k8s/`, Swedish comments
    preserved, only the values that actually vary lifted into `values.yaml` —
    the three `images.*` (repository + tag), `pullPolicy`, `replicas.{api,worker,ui}`,
    the `config.*` block (→ ConfigMap) and `hosts.{ui,api}` (→ Ingress). Resource
    **names are NOT templated** on purpose, so cross-service DNS (`redis`,
    `presentation-api`) keeps working. `redis:7` left hardcoded (external image,
    never varies per env). `Chart.yaml` is chart `apiVersion: v2` (Helm 3/4
    format). The Gemini key stays **out of the chart** — still the out-of-band
    Secret `presentation-secrets`. The old `k8s/` manifests are **kept** as the
    hand-written reference to compare against; the chart doesn't replace them.
    Gotcha learned: Go templating runs over the whole file text, so `{{ }}` even
    inside a YAML `#` comment is evaluated — don't write literal braces in chart
    comments. Verified on the (rebuilt) 3-node minikube with **Helm v4.2.2**:
    `helm lint ./chart` clean → `helm template` → `helm install presentation ./chart`
    (REVISION 1, `deployed`) → all four pods Running → upload through the UI
    returned a report. Everyday commands: `helm upgrade presentation ./chart`
    (e.g. `--set replicas.worker=3`), `helm uninstall presentation`.

Note: this machine has **podman**, not docker (same commands).
