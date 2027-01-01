#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"

if ! command -v python3 >/dev/null 2>&1; then
  echo "Error: python3 is not installed or not on PATH." >&2
  exit 1
fi

if ! python3 -c "import sys; raise SystemExit(0 if sys.version_info >= (3, 9) else 1)" >/dev/null 2>&1; then
  echo "Error: Python 3.9+ is required (found older version on PATH)." >&2
  exit 1
fi

if [ ! -x ".venv/bin/python" ]; then
  echo "Creating virtual environment..."
  if ! python3 -m venv .venv; then
    echo "Failed to create .venv. On Debian/Ubuntu, install python3-venv and retry." >&2
    exit 1
  fi
fi

if ! .venv/bin/python -c "import sys; raise SystemExit(0 if sys.version_info >= (3, 9) else 1)" >/dev/null 2>&1; then
  echo "Error: Existing .venv uses Python older than 3.9. Delete .venv and run this script again." >&2
  exit 1
fi

if ! .venv/bin/python -c "import hashlib, pathlib, pymupdf; h = hashlib.sha256(pathlib.Path('requirements.txt').read_bytes()).hexdigest(); s = pathlib.Path('.venv/.req_stamp'); raise SystemExit(0 if s.is_file() and s.read_text(encoding='utf-8').strip() == h else 1)" >/dev/null 2>&1; then
  echo "Installing dependencies from requirements.txt..."
  if ! .venv/bin/python -m pip install --disable-pip-version-check -r requirements.txt; then
    echo "Failed to install dependencies from requirements.txt. Check the error above, your internet or proxy settings, and the package index, then retry." >&2
    exit 1
  fi
  if ! .venv/bin/python -c "import hashlib, pathlib; pathlib.Path('.venv/.req_stamp').write_text(hashlib.sha256(pathlib.Path('requirements.txt').read_bytes()).hexdigest(), encoding='utf-8')"; then
    echo "Dependencies installed, but failed to write .venv/.req_stamp. Check write permissions and retry." >&2
    exit 1
  fi
fi

if ! .venv/bin/python app.py "$@"; then
  echo "pdf-combiner exited with an error. If the message above reports a port conflict, retry with: bash run.sh --port 9000" >&2
  exit 1
fi
