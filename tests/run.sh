#!/usr/bin/env bash
# Offline tests. Uses uv to provide astral; falls back to the system python if astral is installed there.
set -euo pipefail
cd "$(dirname "$0")/.."
if command -v uv >/dev/null 2>&1; then
  exec uv run --quiet --no-project --with "astral>=3.2,<4" python -m unittest discover -s tests -v
fi
exec python3 -m unittest discover -s tests -v
