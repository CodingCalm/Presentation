---
name: start
description: Start the Presentation Stage 0 Gradio app (app.py) in the background, served at http://127.0.0.1:7860. Use whenever the user types /start or wants to launch, run, or start the local app.
---

# Start the Presentation app

Stage 0 is a Gradio web server in `app.py`, served at **http://127.0.0.1:7860**.
It does not exit on its own — running it in the background is expected.

Project dir: `/home/user/repos/Presentation/worker` (the Python lives here since Stage 4).

Do this with the Bash tool:

```bash
cd /home/user/repos/Presentation/worker && \
if pgrep -f "python.*app\.py" >/dev/null; then \
  echo "Already running — open http://127.0.0.1:7860"; \
else \
  nohup python -u app.py > app.log 2>&1 & \
  echo "Started (PID $!). Open http://127.0.0.1:7860 — log: worker/app.log"; \
fi
```

Then tell the user, in plain language:
- Open **http://127.0.0.1:7860** in the browser.
- **Turn off any VPN** while testing — a VPN has caused Gemini `503`/timeout issues here before.
- Stop it later with `/stop`.

Notes:
- `-u` keeps Python output unbuffered so `app.log` fills right away.
- The match pattern is `python.*app\.py` (with a regex), so it matches both
  `python app.py` and `python -u app.py`. Do not use the plain `"python app.py"`
  pattern — the `-u` flag makes it miss the process.
- Never start a second copy — the `pgrep` check above guards against it.
