---
name: start
description: Start the Presentation React UI (ui/) dev server in the background, served at http://127.0.0.1:7860. Use whenever the user types /start or wants to launch, run, or start the local UI.
---

# Start the Presentation UI

Since Stage 5 the front end is a **React + TypeScript** app (Vite) in `ui/` (the
old Gradio `app.py` is gone). This skill runs the Vite dev server locally, served
at **http://127.0.0.1:7860**.

**Prerequisite:** the UI only shows results if the **.NET API is reachable at
`http://localhost:8080`** — so Redis + the API + the worker must be running too.
For the *full* app, run everything in Kubernetes with `/cluster-up` instead; this
skill is just for working on the UI itself. Node is loaded via nvm.

Do this with the Bash tool:

```bash
export NVM_DIR="$HOME/.nvm"; [ -s "$NVM_DIR/nvm.sh" ] && . "$NVM_DIR/nvm.sh"
cd /home/user/repos/Presentation/ui
if ! command -v npm >/dev/null 2>&1; then
  echo "No node/npm found. Install Node (e.g. nvm install 22), or run the full app in Kubernetes with /cluster-up."
elif pgrep -f "vite" >/dev/null; then
  echo "Already running — open http://127.0.0.1:7860"
else
  [ -d node_modules ] || npm install
  nohup npm run dev > ../ui.log 2>&1 &
  echo "Started (PID $!). Open http://127.0.0.1:7860 — log: ui.log"
fi
```

Then tell the user, in plain language:
- Open **http://127.0.0.1:7860** in the browser.
- It needs the API (and Redis + worker) up, else uploads won't get analysed.
- **Turn off any VPN** while testing — a VPN has caused Gemini `503`/timeout issues here before.
- Stop it later with `/stop`.

Notes:
- The dev server reads `.env.development`, so it calls the API at
  `http://localhost:8080`. (CORS on that API allows `http://localhost:7860`.)
- `npm install` runs only the first time (when `node_modules` is missing).
- The match pattern is `vite`, which matches the running dev server.
- Never start a second copy — the `pgrep` check above guards against it.
