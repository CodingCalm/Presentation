"""Gradio front end for Stage 0.

Upload an audio file -> Gemini analyses it -> the report shows up here.
Shows a live log + a ticking timer while waiting, and gives up cleanly on timeout.
Run with: python app.py
"""

import os
import time
import threading
from datetime import datetime

import gradio as gr
from dotenv import load_dotenv

from gemini_analyzer import make_client, upload_audio, analyze_uploaded
from pipeline import save_report

load_dotenv()  # read GEMINI_API_KEY (and optional GEMINI_MODEL / GEMINI_TIMEOUT_S)


def _looks_like_timeout(exc: Exception) -> bool:
    text = str(exc).lower()
    return "timeout" in text or "timed out" in text or "deadline" in text


def analyze_audio(audio_path):
    """A generator: yields (status, log, report) so the UI updates live."""
    log_lines = []

    def add(msg):
        line = f"[{datetime.now():%H:%M:%S}] {msg}"
        log_lines.append(line)
        print(line, flush=True)  # mirror to app.log too

    def logtext():
        return "\n".join(log_lines)

    if not audio_path:
        add("Ingen fil vald.")
        yield "Ingen fil vald.", logtext(), None
        return

    add(f"Tar emot ljudfil: {os.path.basename(audio_path)}")
    yield "Arbetar ...", logtext(), None
    try:
        add("Skapar klient mot Gemini ...")
        yield "Kopplar upp ...", logtext(), None
        client = make_client()

        add("Laddar upp ljudet till Gemini ...")
        yield "Laddar upp ...", logtext(), None
        uploaded = upload_audio(client, audio_path)

        add("Uppladdat. Ber modellen lyssna och analysera ...")

        # Run the (blocking) analysis in a background thread so we can show a
        # ticking timer here while we wait for it to finish.
        result = {}

        def work():
            try:
                result["report"] = analyze_uploaded(client, uploaded)
            except Exception as exc:  # carried back to the main thread below
                result["error"] = exc

        thread = threading.Thread(target=work, daemon=True)
        thread.start()

        started = time.time()
        while thread.is_alive():
            elapsed = int(time.time() - started)
            yield f"⏳ Analyserar ... {elapsed}s", logtext(), None
            time.sleep(1)
        thread.join()

        if "error" in result:
            raise result["error"]

        job_id, report_dict = save_report(result["report"])
        add(f"✅ Klar! Betyg: {report_dict.get('score')}/10. Sparad i runs/{job_id}/report.json")
        yield f"✅ Klar – betyg {report_dict.get('score')}/10", logtext(), report_dict

    except Exception as exc:
        if _looks_like_timeout(exc):
            msg = "⏱️ Tidsgräns nådd – modellen svarade inte i tid (troligen hög belastning). Försök igen om en stund."
        else:
            msg = f"❌ Fel: {exc}"
        add(msg)
        yield msg, logtext(), None


with gr.Blocks(title="Presentationsanalys") as demo:
    gr.Markdown(
        "# Presentationsanalys\n"
        "Ladda upp en inspelning av en presentation. "
        "Gemini lyssnar och ger en rapport."
    )
    audio_in = gr.Audio(type="filepath", label="Ljudfil (mp3, m4a, wav ...)")
    run_btn = gr.Button("Analysera", variant="primary")
    status = gr.Textbox(label="Status", interactive=False)
    log_out = gr.Textbox(label="Logg (vad som händer)", interactive=False, lines=10, max_lines=20)
    report_out = gr.JSON(label="Rapport")

    run_btn.click(analyze_audio, inputs=audio_in, outputs=[status, log_out, report_out])


if __name__ == "__main__":
    demo.launch()
