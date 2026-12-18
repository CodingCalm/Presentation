"""Gradio front end for Stage 0.

Upload an audio file -> Gemini analyses it -> the report shows up here.
Shows a live log of each step, and gives up cleanly if Gemini times out.
Run with: python app.py
"""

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

    def log(msg):
        line = f"[{datetime.now():%H:%M:%S}] {msg}"
        log_lines.append(line)
        print(line, flush=True)  # mirror to app.log too
        return "\n".join(log_lines)

    if not audio_path:
        yield "Ingen fil vald.", log("Ingen fil vald."), None
        return

    yield "Arbetar ...", log(f"Tar emot ljudfil: {audio_path}"), None
    try:
        yield "Kopplar upp ...", log("Skapar klient mot Gemini ..."), None
        client = make_client()

        yield "Laddar upp ...", log("Laddar upp ljudet till Gemini ..."), None
        uploaded = upload_audio(client, audio_path)

        yield "Analyserar ...", log("Uppladdat. Ber modellen lyssna och analysera (kan ta en stund) ..."), None
        report = analyze_uploaded(client, uploaded)

        job_id, report_dict = save_report(report)
        yield (
            f"Klar. Sparad i runs/{job_id}/report.json",
            log(f"Klar! Betyg: {report_dict.get('score')}/10. Sparad i runs/{job_id}/report.json"),
            report_dict,
        )
    except Exception as exc:
        if _looks_like_timeout(exc):
            msg = "Tidsgräns nådd – modellen svarade inte i tid (troligen hög belastning). Försök igen om en stund."
        else:
            msg = f"Fel: {exc}"
        yield msg, log("FEL: " + msg), None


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
