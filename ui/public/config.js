// Standardvärde för lokal utveckling (npm run dev). Vite serverar filer i public/
// vid webbroten, så den här laddas av index.html på /config.js.
//
// OBS: i containern skrivs den här filen ÖVER vid start av
// /docker-entrypoint.d/40-config.sh, utifrån miljövariabeln API_BASE_URL.
// Det är hela poängen med runtime-konfig: samma image, olika API-adress per miljö.
window.__APP_CONFIG__ = { apiBaseUrl: "http://localhost:8080" };
