#!/bin/bash
# Runs Sweeprr locally (built front + API) on http://localhost:8000. First run installs the dependencies.
set -euo pipefail
cd "$(dirname "$0")"
[ -f backend/.env ] && { set -a; . backend/.env; set +a; }
[ -d backend/.venv ] || { python3.12 -m venv backend/.venv && backend/.venv/bin/pip install -r backend/requirements-dev.txt; }
[ -d frontend/node_modules ] || npm --prefix frontend ci
npm --prefix frontend run build
mkdir -p config
export SWEEPRR_DB=../config/sweeprr.db SWEEPRR_STATIC=../frontend/dist
cd backend
(sleep 2; open http://localhost:8000) &
exec .venv/bin/uvicorn app.main:app --port 8000
