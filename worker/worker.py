"""The analysis worker: pull a job off the Redis queue, run Gemini, store the result.

This is the Python half of Stage 4. It has no UI anymore — the .NET API is the
front door now. The worker just loops forever:

    poll "jobs"  ->  analyse the audio  ->  write the report back to Redis

so the API (and later Blazor) can poll for the result. The actual Gemini call is
the SAME code as before (gemini_analyzer.analyze); only the plumbing around it is new.
"""

import os
import tempfile
import time
from pathlib import Path

import redis
from dotenv import load_dotenv
from prometheus_client import Counter, Gauge, start_http_server

from gemini_analyzer import analyze
from pipeline import RUNS_DIR

load_dotenv()  # read GEMINI_API_KEY etc. from .env, same as before

# Where to reach Redis. localhost for now (Stage A); in Kubernetes we'll point
# this at the Redis Service later by setting REDIS_URL in the environment.
REDIS_URL = os.environ.get("REDIS_URL", "redis://localhost:6379")

# The list the API pushes job ids onto, and we pop from.
QUEUE_KEY = "jobs"

# --- Prometheus-mätvärden -------------------------------------------------
# Två sorter: en Counter växer bara (fråga den med rate() i PromQL), en Gauge
# går upp och ner. Namnen och texten syns i /metrics; objekten registrerar sig
# själva och serveras av start_http_server() i main().
JOBS_PROCESSED = Counter("jobs_processed_total", "Antal jobb som analyserats klart (status=done)")
JOBS_FAILED = Counter("jobs_failed_total", "Antal jobb som misslyckades (status=error)")
QUEUE_DEPTH = Gauge("jobs_queue_depth", "Antal jobb som just nu väntar i Redis-kön")

# Porten workerns lilla metrics-server lyssnar på (Prometheus skrapar :8000/metrics).
METRICS_PORT = 8000


def _job_key(job_id: str) -> str:
    return f"job:{job_id}"


def _audio_key(job_id: str) -> str:
    return f"job:{job_id}:audio"


def process_one(r: redis.Redis, job_id: str) -> None:
    """Run the analysis for one job id and write the result back to Redis."""
    job_key = _job_key(job_id)
    r.hset(job_key, "status", "working")
    print(f"[worker] jobb {job_id}: börjar analysera", flush=True)

    # The API stored the raw audio bytes under this key. Gemini's SDK wants a file
    # path, so we drop the bytes into a temp file and hand that over.
    audio_bytes = r.get(_audio_key(job_id))
    if audio_bytes is None:
        raise RuntimeError("inget ljud hittades för jobbet (job:<id>:audio saknas)")

    filename = r.hget(job_key, "filename") or b""
    suffix = Path(filename.decode("utf-8", "ignore")).suffix  # keep .mp3 / .m4a ...

    with tempfile.NamedTemporaryFile(suffix=suffix, delete=False) as tmp:
        tmp.write(audio_bytes)
        tmp_path = tmp.name
    try:
        report = analyze(tmp_path)          # <-- unchanged Gemini analysis
    finally:
        os.unlink(tmp_path)

    report_json = report.model_dump_json(indent=2)

    # Keep a local copy on disk too (runs/<id>/report.json), like Stage 0 did.
    run_dir = RUNS_DIR / job_id
    run_dir.mkdir(parents=True, exist_ok=True)
    (run_dir / "report.json").write_text(report_json, encoding="utf-8")

    # Hand the result back to the API, then drop the (now useless) audio bytes.
    r.hset(job_key, mapping={"status": "done", "report": report_json})
    r.delete(_audio_key(job_id))
    print(f"[worker] jobb {job_id}: klar (betyg {report.score}/10)", flush=True)


def main() -> None:
    # NOTE: no decode_responses=True — the audio is binary, so we keep bytes and
    # decode the text fields ourselves where we need to.
    r = redis.Redis.from_url(REDIS_URL)
    r.ping()
    print(f"[worker] uppkopplad mot Redis ({REDIS_URL}). Väntar på jobb i '{QUEUE_KEY}' ...", flush=True)

    # Starta den lilla HTTP-servern som Prometheus skrapar. Den kör i en egen
    # bakgrundstråd, så while-loopen nedan blockeras inte — den serverar bara
    # /metrics på begäran med mätvärdena vi definierat ovan.
    start_http_server(METRICS_PORT)
    print(f"[worker] metrics-server på :{METRICS_PORT}/metrics", flush=True)

    while True:
        # Spegla köns längd just nu (antal väntande jobb) till gaugen. Billig
        # extra Redis-fråga per varv; uppdateras alltså ~1 gång/sekund.
        QUEUE_DEPTH.set(r.llen(QUEUE_KEY))

        # Poll the queue with RPOP (returns None at once if empty), then sleep a
        # second. We deliberately avoid BRPOP's *blocking* read: against rootless
        # podman a long blocking socket read times out and crashes the worker.
        # Polling once a second is simple, robust, and plenty fast here.
        job_id_bytes = r.rpop(QUEUE_KEY)
        if job_id_bytes is None:
            time.sleep(1)
            continue
        job_id = job_id_bytes.decode()
        try:
            process_one(r, job_id)
            JOBS_PROCESSED.inc()       # ett jobb till i mål (status=done)
        except Exception as exc:
            JOBS_FAILED.inc()          # ett jobb till som misslyckades (status=error)
            print(f"[worker] jobb {job_id}: FEL: {exc}", flush=True)
            r.hset(_job_key(job_id), mapping={"status": "error", "error": str(exc)})
            r.delete(_audio_key(job_id))


if __name__ == "__main__":
    main()
