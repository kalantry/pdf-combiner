#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"

if ! command -v python3 >/dev/null 2>&1; then
  echo "Error: python3 is not installed or not on PATH." >&2
  exit 1
fi

if [ ! -x ".venv/bin/python" ]; then
  echo "Creating virtual environment..."
  if ! python3 -m venv .venv; then
    echo "Failed to create .venv. On Debian/Ubuntu, install python3-venv and retry." >&2
    exit 1
  fi
fi

if ! .venv/bin/python -c "import pymupdf" >/dev/null 2>&1; then
  echo "Installing dependencies from requirements.txt..."
  .venv/bin/python -m pip install --disable-pip-version-check -r requirements.txt
fi

exec .venv/bin/python app.py
