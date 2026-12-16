#!/bin/sh
# Container entry point: prepare the database, then serve on the host's PORT.
# preDeployCommand is not available on Render's free plan, so setup runs here.
set -eu
if [ -n "${DATABASE_URL:-}" ]; then
  alembic upgrade head          # the only way the PostgreSQL schema is created
  python -m app.seed_market     # idempotent: demo.csv and listings.csv into listings
fi
exec uvicorn app.main:app --host 0.0.0.0 --port "${PORT:-8000}" --proxy-headers --forwarded-allow-ips='*'
