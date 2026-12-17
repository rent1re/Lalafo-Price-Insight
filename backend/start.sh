#!/bin/sh
# Container entry point: prepare the database, then serve on the host's PORT.
# preDeployCommand is not available on Render's free plan, so setup runs here.
set -eu
if [ -n "${DATABASE_URL:-}" ]; then
  alembic upgrade head          # the only way the PostgreSQL schema is created
  python -m app.seed_market     # idempotent: demo.csv and listings.csv into listings
  case "${PHOTO_SEARCH_ENABLED:-}" in
    1|true|TRUE|yes|on)         # vectors for photos uploaded before the switch; not blocking
      python -m app.backfill_photo_vectors &
      ;;
  esac
fi
exec uvicorn app.main:app --host 0.0.0.0 --port "${PORT:-8000}" --proxy-headers --forwarded-allow-ips='*'
