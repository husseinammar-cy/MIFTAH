#!/usr/bin/env bash
cd "$(dirname "$0")/.." && export PYTHONPATH="$PWD:$PWD/backend"
exec python3 -m uvicorn app.main:app --host "${MIFTAH_HOST:-127.0.0.1}" --port "${MIFTAH_PORT:-8000}"
