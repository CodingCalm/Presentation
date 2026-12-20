import { useState } from 'react'

// Var API:t finns. Läses i prioritetsordning:
//  1) window.__APP_CONFIG__.apiBaseUrl — RUNTIME-konfig från config.js, som
//     containern skriver vid start ur miljövariabeln API_BASE_URL (per miljö).
//  2) import.meta.env.VITE_API_BASE_URL — Vite-fallback satt vid BYGGTID (npm run dev).
//  3) localhost som sista utväg.
const API_BASE =
  window.__APP_CONFIG__?.apiBaseUrl ??
  import.meta.env.VITE_API_BASE_URL ??
  'http://localhost:8080'

// --- Typer som matchar JSON:en från API:t (samma fält som worker/schema.py) ---
type FillerWord = { word: string; count: number; times: string[] }
type Moment = { time: string; comment: string }
type Report = {
  summary: string
  structure: string
  strengths: string[]
  improvements: string[]
  filler_words: FillerWord[]
  pace: string
  tone: string
  moments: Moment[]
  score: number
}
type JobResponse = {
  id: string
  status: string // queued | working | done | error
  report: Report | null
  error: string | null
}

const statusText = (s: string): string =>
  ({ queued: 'i kö', working: 'analyserar…', done: 'klar', error: 'fel' }[s] ?? s)

export default function App() {
  const [file, setFile] = useState<File | null>(null)
  const [status, setStatus] = useState('')
  const [jobId, setJobId] = useState<string | null>(null)
  const [report, setReport] = useState<Report | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)

  function onFileChange(e: React.ChangeEvent<HTMLInputElement>) {
    setFile(e.target.files?.[0] ?? null)
    // Nollställ tidigare resultat när en ny fil väljs.
    setReport(null)
    setError(null)
    setStatus('')
    setJobId(null)
  }

  async function analyze() {
    if (!file) return
    setBusy(true)
    setError(null)
    setReport(null)
    try {
      // 1) Ladda upp filen som multipart/form-data under fältnamnet "file"
      //    (matchar 'IFormFile file' i API:ts POST /jobs).
      const form = new FormData()
      form.append('file', file)
      const res = await fetch(`${API_BASE}/jobs`, { method: 'POST', body: form })
      if (!res.ok) throw new Error(`Uppladdning misslyckades (${res.status})`)
      const created: JobResponse = await res.json()
      let current = created.status ?? 'queued'
      setJobId(created.id)
      setStatus(current)

      // 2) Polla status var 2:a sekund tills jobbet är klart eller fel.
      while (current === 'queued' || current === 'working') {
        await new Promise((r) => setTimeout(r, 2000))
        const poll = await fetch(`${API_BASE}/jobs/${created.id}`)
        if (!poll.ok) throw new Error(`Kunde inte hämta status (${poll.status})`)
        const job: JobResponse = await poll.json()
        current = job.status ?? current
        setStatus(current)
        setReport(job.report)
        setError(job.error)
      }
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e))
      setStatus('error')
    } finally {
      setBusy(false)
    }
  }

  return (
    <main>
      <h1>🎤 Presentationsanalys</h1>
      <p className="muted">Ladda upp en inspelning av din presentation så får du feedback.</p>

      <div className="card">
        <input type="file" accept="audio/*" onChange={onFileChange} />
        {file && (
          <p className="muted">
            Vald fil: <strong>{file.name}</strong>
          </p>
        )}
        <p>
          <button onClick={analyze} disabled={busy || !file}>
            {busy ? 'Analyserar…' : 'Analysera'}
          </button>
        </p>
      </div>

      {status && (
        <div className="card">
          <span className="label">Status: </span>
          <span className="pill">{statusText(status)}</span>
          {jobId && <span className="muted"> (jobb {jobId})</span>}
        </div>
      )}

      {error && (
        <div className="card err">
          <strong>Fel:</strong> {error}
        </div>
      )}

      {report && (
        <>
          <div className="card">
            <div className="score">Betyg: {report.score} / 10</div>
            <p>{report.summary}</p>
          </div>

          <div className="card">
            <h3>Struktur</h3>
            <p>{report.structure}</p>
            <h3>Tempo</h3>
            <p>{report.pace}</p>
            <h3>Ton &amp; energi</h3>
            <p>{report.tone}</p>
          </div>

          <div className="card">
            <h3>Styrkor</h3>
            <ul>
              {report.strengths.map((s, i) => (
                <li key={i}>{s}</li>
              ))}
            </ul>
            <h3>Att förbättra</h3>
            <ul>
              {report.improvements.map((s, i) => (
                <li key={i}>{s}</li>
              ))}
            </ul>
          </div>

          {report.filler_words.length > 0 && (
            <div className="card">
              <h3>Utfyllnadsord</h3>
              <ul>
                {report.filler_words.map((f, i) => (
                  <li key={i}>
                    <strong>{f.word}</strong> — {f.count} ggr{' '}
                    {f.times.length > 0 && <span className="muted">({f.times.join(', ')})</span>}
                  </li>
                ))}
              </ul>
            </div>
          )}

          {report.moments.length > 0 && (
            <div className="card">
              <h3>Noterbara ögonblick</h3>
              <ul>
                {report.moments.map((m, i) => (
                  <li key={i}>
                    <strong>{m.time}</strong> — {m.comment}
                  </li>
                ))}
              </ul>
            </div>
          )}
        </>
      )}
    </main>
  )
}
