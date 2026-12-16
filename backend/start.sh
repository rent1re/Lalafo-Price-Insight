#!/bin/sh
# Production entry point: prepare the database, then serve on the host's PORT.
# Later steps (migrations, market data seed) are added here, so render.yaml stays the same.
set -eu
exec uvicorn app.main:app --host 0.0.0.0 --port "${PORT:-8000}" --proxy-headers --forwarded-allow-ips='*'
