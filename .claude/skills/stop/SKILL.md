---
name: stop
description: Stop the locally-running Presentation React UI (ui/) dev server. Use whenever the user types /stop or wants to stop, kill, or shut down the local UI.
---

# Stop the Presentation UI

Stop the locally-running Vite dev server (started with `/start`).

Do this with the Bash tool:

```bash
pkill -f "vite" && echo "Stopped." || echo "Nothing was running."
```

Then tell the user whether it was stopped or nothing was running.

Notes:
- The match pattern is `vite`, which matches the running dev server.
- An exit code like 143/144 from the backgrounded process afterwards is just it
  being terminated by this command — expected, not an error.
- To check if it is running without stopping it, run: `pgrep -af "vite"`.
- This only stops the local UI. Services running in Kubernetes are managed with
  `/cluster-down`, not here.
