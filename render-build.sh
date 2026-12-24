#!/usr/bin/env bash
# Render build command: bash render-build.sh
# Installs the backend and builds the interface, which FastAPI then serves (backend/app/core/frontend.py).
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")"

# Render's Python runtime includes Node.js. The version comes from .node-version.
for tool in python node npm; do
  command -v "$tool" >/dev/null || { echo "ERROR: $tool was not found. The service's runtime must be Python 3." >&2; exit 1; }
done
echo "==> $(python --version), Node $(node --version), npm $(npm --version)"

echo "==> Installing backend packages"
python -m pip install -r backend/requirements.txt

echo "==> Building the interface"
cd frontend
npm ci --include=dev --no-audit --no-fund      # the build tools are dev dependencies
npm run build
test -f dist/index.html || { echo "ERROR: the build did not create frontend/dist/index.html" >&2; exit 1; }
echo "==> Done"
