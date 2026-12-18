"""Talks to Gemini. The only file that touches the cloud.

Split into small steps (make_client -> upload_audio -> analyze_uploaded) so the
UI can show progress between them. `analyze()` runs all steps in one go (used by
the command-line path in pipeline.py).
"""

import os
from pathlib import Path

from google import genai
from google.genai import types

from schema import Report

PROMPT_PATH = Path(__file__).parent / "prompt.md"

# Whiteboard wanted "Gemini 3.8 Flash" but the full flash models were overloaded
# (503/504). The lite models were free and fast, so using 3.5 Flash-Lite.
# Override with GEMINI_MODEL in .env to try another.
DEFAULT_MODEL = "gemini-3.5-flash-lite"

# Give up after this many seconds instead of hanging forever. Override with
# GEMINI_TIMEOUT_S in .env.
DEFAULT_TIMEOUT_S = 90


def _load_prompt() -> str:
    return PROMPT_PATH.read_text(encoding="utf-8")


def make_client() -> genai.Client:
    """Create a Gemini client with a request timeout."""
    api_key = os.environ.get("GEMINI_API_KEY")
    if not api_key:
        raise RuntimeError(
            "GEMINI_API_KEY är inte satt. Kopiera .env.example till .env och lägg in din nyckel."
        )
    timeout_s = float(os.environ.get("GEMINI_TIMEOUT_S", DEFAULT_TIMEOUT_S))
    # HttpOptions.timeout anges i millisekunder.
    return genai.Client(
        api_key=api_key,
        http_options=types.HttpOptions(timeout=int(timeout_s * 1000)),
    )


def upload_audio(client: genai.Client, audio_path: str):
    """Upload the audio file so Gemini can listen to the whole thing."""
    return client.files.upload(file=audio_path)


def analyze_uploaded(client: genai.Client, uploaded, model: str | None = None) -> Report:
    """Ask Gemini to grade the already-uploaded audio, return a validated Report."""
    model = model or os.environ.get("GEMINI_MODEL", DEFAULT_MODEL)
    response = client.models.generate_content(
        model=model,
        contents=[_load_prompt(), uploaded],
        config=types.GenerateContentConfig(
            response_mime_type="application/json",
            response_schema=Report,
        ),
    )
    report = response.parsed
    if report is None:
        report = Report.model_validate_json(response.text)
    return report


def analyze(audio_path: str, model: str | None = None) -> Report:
    """Run every step in one call (upload + analyse)."""
    client = make_client()
    uploaded = upload_audio(client, audio_path)
    return analyze_uploaded(client, uploaded, model)
