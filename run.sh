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
    (cd "$ROOT/mobile" && EXPO_PUBLIC_API_URL="$API" npx expo export --platform web --output-dir dist >/dev/null \
      && (python3 -m http.server 8081 --directory dist >/dev/null 2>&1 & echo $! > /tmp/fuelweek-web.pid) \
      && sleep 1 && APP_URL=http://localhost:8081 API_URL="$API" node tests/e2e/shop.e2e.mjs; \
      status=$?; kill "$(cat /tmp/fuelweek-web.pid)" 2>/dev/null; exit $status)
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
