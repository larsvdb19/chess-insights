#!/usr/bin/env bash
# Start the chess tool (macOS / Linux). Creates a virtualenv (.venv) on first run.
# Extra options are passed through, e.g.  ./start.sh --every 3   or   ./start.sh --port 9000
set -euo pipefail
cd "$(dirname "$0")"

PY="${PYTHON:-python3}"
if [ ! -x .venv/bin/python ]; then
  echo "Eerste start: Python-omgeving aanmaken in .venv ..."
  "$PY" -m venv .venv
fi
if [ ! -f .venv/.installed ] || [ pyproject.toml -nt .venv/.installed ]; then
  echo "Afhankelijkheden installeren ..."
  .venv/bin/python -m pip install -q --upgrade pip
  .venv/bin/python -m pip install -q -e .
  touch .venv/.installed
fi
exec .venv/bin/chess-insights serve "$@"
