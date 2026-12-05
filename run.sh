#!/usr/bin/env bash
# Fuelweek helper: ./run.sh setup | data | test | live | api | app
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
    echo "usage: ./run.sh setup | data | test | live | api | app"
    ;;
esac
