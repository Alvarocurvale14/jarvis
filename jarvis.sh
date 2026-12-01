#!/usr/bin/env bash
# Arranca JARVIS (Mac y Linux). «./jarvis.sh» = tus carpetas (si ya está instalado) · «./jarvis.sh demo» = datos inventados.
set -euo pipefail
cd "$(dirname "$0")"
if [ "${1:-}" = "demo" ] || [ ! -f mi/config.json ]; then export JARVIS_DEMO=1; else export JARVIS_DEMO=0; fi
[ -f data/demo/meta.json ] || python3 data/generar_demo.py
[ -f .env ] && chmod 600 .env
PORT=$(python3 -c "import json;print(json.load(open('mi/config.json')).get('puerto',8791))" 2>/dev/null || echo 8791)
( sleep 2; command -v open >/dev/null && open "http://localhost:$PORT" || xdg-open "http://localhost:$PORT" ) >/dev/null 2>&1 &
exec python3 agent/main.py
