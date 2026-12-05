#!/usr/bin/env bash
# Fuelweek helper: ./run.sh setup | data | test | live | api | app | e2e
set -euo pipefail
ROOT="$(cd "$(dirname "$0")" && pwd)"
PY="$ROOT/.venv/bin/python"

case "${1:-help}" in
  setup)
    python3 -m venv "$ROOT/.venv"
    "$PY" -m pip install -q --upgrade pip
    "$PY" -m pip install -q -r "$ROOT/backend/requirements.txt"
    (cd "$ROOT/mobile" && npm install)
    "$0" data
    ;;
  data)
    (cd "$ROOT/backend" && "$PY" -m fuelweek.data_import all)
    ;;
  test)
    (cd "$ROOT/backend" && "$PY" -m pytest -q)
    (cd "$ROOT/mobile" && npm test --silent)
    ;;
  e2e)
    # browser test of the Shop tab against a running API: ./run.sh api in another terminal first
    API="${API_URL:-http://localhost:${PORT:-8000}}"
    WEB_PORT="${WEB_PORT:-8081}"
    if lsof -ti tcp:"$WEB_PORT" >/dev/null 2>&1; then
      echo "Port $WEB_PORT is in use (an earlier run?). Stop it or set WEB_PORT." >&2; exit 1
    fi
    cd "$ROOT/mobile"
    EXPO_PUBLIC_API_URL="$API" npx expo export --platform web --output-dir dist >/dev/null
    python3 -m http.server "$WEB_PORT" --directory dist >/dev/null 2>&1 &
    WEB_PID=$!
    trap 'kill $WEB_PID 2>/dev/null' EXIT
    sleep 1
    APP_URL="http://localhost:$WEB_PORT" API_URL="$API" node tests/e2e/shop.e2e.mjs
    ;;
  live)
    (cd "$ROOT/backend" && FUELWEEK_LIVE=1 "$PY" -m pytest -q tests/test_live.py -s)
    ;;
  api)
    (cd "$ROOT/backend" && "$PY" -m uvicorn fuelweek.api:app --host 0.0.0.0 --port "${PORT:-8000}")
    ;;
  app)
    (cd "$ROOT/mobile" && npx expo start)
    ;;
  *)
    echo "usage: ./run.sh setup | data | test | live | api | app | e2e"
    ;;
esac
