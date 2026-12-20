# Phase 2 — Ideas & concepts to maybe add later

A **parking lot**, not a commitment. These are things worth learning or building
*after* the MVP (Stages 0–5) and the DevOps polish (Stage 6) are solid. Nothing
here is scheduled yet — the point is just to **not forget** it. Pick one at a
time, keep the "one new thing at a time" rule.

See [mvp-plan.md](mvp-plan.md) for the committed stages.

---

## Alternative front end (a learning step on its own)

Stage 5 builds the UI as **React + TypeScript** (a static SPA + the stateless .NET
API, so both scale freely — and it exercises CORS). A natural follow-up is to
rebuild the same UI in **Blazor**, to feel the .NET/other model:

- **Blazor Server** — components run on the *server*, UI diffs stream to the
  browser over SignalR. No CORS (the server calls the API internally), but each
  user holds server-side state, so scaling out needs **sticky sessions**. The
  opposite trade-off from the React SPA — a good contrast to feel directly.
- **Blazor WebAssembly / Auto** — .NET compiled to run *in the browser* (add the
  `.Client` project). Like React it's a stateless client that needs CORS, but in
  C# instead of TypeScript.

**What this teaches:** the same API serves *any* front end; and the real axis is
not "framework X vs Y" but *where the code runs* (server vs browser) and what that
does to scaling, state and CORS.

---

## Grow the .NET API into a real application tier (EF Core + data)

Right now the .NET API is a thin front door (store bytes in Redis, push a job id,
read status). This is where .NET really earns its place later — **EF Core** (the
ORM) and **ASP.NET Core Identity** are among its strongest sides, so the Stage 4
choice to put .NET in the foundation pays off here.

The idea, which fits the current architecture without tearing anything down:

- **Add a real database** (e.g. **PostgreSQL**) as a new service, talked to via
  **EF Core**: models as C# classes, **migrations**, LINQ queries. The worker is
  untouched.
- **Clean split of responsibilities** — and this is the nice part:
  - **Redis** stays the *transient* queue (jobs in flight).
  - **The database** holds the *durable* data (users, job history, finished
    reports).
- **This may remove the need for "persistent Redis"** (the Stage 6 PVC idea): put
  whatever must survive a restart in the DB, and leave Redis as a simple
  in-memory queue — usually cleaner than forcing Redis to be a store it isn't
  meant to be.
- **Keep it stateless.** Don't undo the React/stateless decision by adding
  *in-memory server sessions* — that reintroduces the sticky-session problem we
  avoided. Use **token- or cookie-based auth** (see the Authentication section
  below) so the API still scales to any number of replicas.

**A sensible order when the time comes:**
1. DB + EF Core — just persist finished reports durably.
2. Users + login (Identity + tokens) — see the next section.
3. "My previous analyses" — job history per user.

**What this teaches:** ORMs and EF Core migrations, a `StatefulSet` + persistent
volume for the database, and the architectural habit of separating *transient*
state (queue) from *durable* state (DB).

---

## Authentication & security (a track of its own)

Right now the app has **no users and no login** — anyone who reaches it can use it.
A whole learning track is "who are you, and can I trust this?". Learn it one
concept at a time, probably in roughly this order:

1. **Password storage — hashing, salt.** Never store passwords in plain text.
   Learn **hashing** (one-way), why a **salt** (random per-password value) defeats
   rainbow tables, and modern password hashes (**bcrypt / argon2 / PBKDF2**).
2. **A database.** Users have to live somewhere — this is likely the project's
   first real database (e.g. PostgreSQL). Store users, hashed passwords, job
   history. New k8s object: a `StatefulSet` + persistent storage.
3. **Login & sessions.** How the server remembers you after login: **cookies vs
   tokens (JWT)**, session lifetime, logout.
4. **Encryption.** In transit (**TLS/HTTPS** — already terminated at the ingress)
   vs at rest (encrypting stored data). **Symmetric vs asymmetric** keys, and
   where certificates come from.
5. **OAuth 2.0.** Delegated *authorization* — "log in with Google/GitHub" without
   the app ever seeing the password. Access tokens, scopes, the redirect flow.
6. **OpenID Connect (OIDC).** An *identity* layer on top of OAuth 2.0 — how you
   actually get "who the user is" (the ID token), not just "what they can do".
7. **SAML.** The older, XML-based **enterprise SSO** standard. Still everywhere in
   corporate/B2B land; worth understanding even if OIDC is the modern default.

**Possible shortcut to try:** instead of hand-rolling all of the above, stand up an
**identity provider** — e.g. **Keycloak** (open source, speaks OAuth2 + OIDC +
SAML), **Auth0/Entra ID**, or **ASP.NET Core Identity** — and let it do the hard
parts. Good way to see the protocols in action before implementing them yourself.

---

## Other parked ideas

(Carried over from the whiteboard / MVP plan's "Later" section.)

- **librosa** — measure pauses, volume and pitch locally, feed the numbers to
  Gemini; enables graphs and tracking progress over time.
- `audio.wav` (16 kHz mono via `ffmpeg`) as a **master clock** (t=0 at start).
- **Observability** — probes, logs, metrics (Prometheus + Grafana).
- **Helm / GitOps / managed cluster** — see Stage 6 in the MVP plan.

**Still explicitly out of scope:** video, KB-Whisper, a coaching agent, RAG.
