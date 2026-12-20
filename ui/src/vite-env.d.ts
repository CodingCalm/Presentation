/// <reference types="vite/client" />

// Runtime-konfig som laddas via public/config.js (se index.html). Sätts av
// containern vid start ur API_BASE_URL, annars standardvärdet för lokal dev.
interface Window {
  __APP_CONFIG__?: { apiBaseUrl?: string }
}
