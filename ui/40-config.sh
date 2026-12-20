#!/bin/sh
# Körs automatiskt av nginx-basbildens entrypoint: allt i /docker-entrypoint.d/*.sh
# körs INNAN nginx startar. Vi genererar config.js ur miljövariabeln API_BASE_URL,
# så att SAMMA image kan peka på olika API:er i olika miljöer utan ombyggnad.
set -eu

# Default = prod-hosten i klustret, om API_BASE_URL inte råkar vara satt.
API_BASE_URL="${API_BASE_URL:-http://api.presentation.local}"

cat > /usr/share/nginx/html/config.js <<EOF
window.__APP_CONFIG__ = { apiBaseUrl: "${API_BASE_URL}" };
EOF

echo "[40-config] skrev config.js med apiBaseUrl=${API_BASE_URL}"
