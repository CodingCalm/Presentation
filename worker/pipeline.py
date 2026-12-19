"""The pipeline: take an audio file, run the analysis, save the result.

Keeps one job = one folder under runs/<jobId>/ so every run is reproducible.
`save_report` is split out so the app can call it after showing progress.
"""

import json
from datetime import datetime
from pathlib import Path
from uuid import uuid4

from gemini_analyzer import analyze

RUNS_DIR = Path(__file__).parent / "runs"


def _new_job_id() -> str:
    """A sortable, unique id like 2026-12-18_143305_a1b2c3."""
    stamp = datetime.now().strftime("%Y-%m-%d_%H%M%S")
    return f"{stamp}_{uuid4().hex[:6]}"


def save_report(report) -> tuple[str, dict]:
    """Save a Report to runs/<jobId>/report.json. Returns (job_id, report_as_dict)."""
    job_id = _new_job_id()
    run_dir = RUNS_DIR / job_id
    run_dir.mkdir(parents=True, exist_ok=True)

    report_dict = report.model_dump()
    (run_dir / "report.json").write_text(
        json.dumps(report_dict, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    return job_id, report_dict


def run_pipeline(audio_path: str) -> tuple[str, dict]:
    """Analyse one audio file and save it. Returns (job_id, report_as_dict)."""
    report = analyze(audio_path)
    return save_report(report)


if __name__ == "__main__":
    import sys

    if len(sys.argv) != 2:
        print("Usage: python pipeline.py <path-to-audio>")
        raise SystemExit(1)

    job_id, report = run_pipeline(sys.argv[1])
    print(f"Done. Saved to runs/{job_id}/report.json")
    print(json.dumps(report, ensure_ascii=False, indent=2))
