---
name: stop
description: Stop the Presentation Stage 0 Gradio app (app.py). Use whenever the user types /stop or wants to stop, kill, or shut down the local app.
---

# Stop the Presentation app

Stop the running Gradio server (`app.py`).

Do this with the Bash tool:

```bash
pkill -f "python.*app\.py" && echo "Stopped." || echo "Nothing was running."
```

Then tell the user whether it was stopped or nothing was running.

Notes:
- The match pattern is `python.*app\.py` (a regex), so it matches both
  `python app.py` and `python -u app.py`. The plain `"python app.py"` pattern
  misses the `-u` form.
- An exit code like 143/144 from the backgrounded app afterwards is just the process
  being terminated by this command — expected, not an error.
- To check if it is running without stopping it, run: `pgrep -af "python.*app\.py"`.
