#!/usr/bin/env bash
set -euo pipefail
cd ./server
exec uv run uvicorn gnosis.main:app --host 127.0.0.1 --port 8000 --reload
