#!/bin/sh
set -eu

: "${LALAFO_MIGRATOR_PASSWORD:?LALAFO_MIGRATOR_PASSWORD must be set}"
: "${LALAFO_APP_PASSWORD:?LALAFO_APP_PASSWORD must be set}"
: "${LALAFO_ML_READER_PASSWORD:?LALAFO_ML_READER_PASSWORD must be set}"

psql -v ON_ERROR_STOP=1 \
  --username "$POSTGRES_USER" \
  --dbname "$POSTGRES_DB" \
  -v db_name="$POSTGRES_DB" \
  -v pass_migrator="$LALAFO_MIGRATOR_PASSWORD" \
  -v pass_app="$LALAFO_APP_PASSWORD" \
  -v pass_ml="$LALAFO_ML_READER_PASSWORD" <<'EOSQL'
-- Lock down database & public schema from PUBLIC
SELECT format('REVOKE ALL ON DATABASE %I FROM PUBLIC;', :'db_name') \gexec
REVOKE ALL ON SCHEMA public FROM PUBLIC;

-- 1. Schema owner / migrator role (NOSUPERUSER)
SELECT format(
  'CREATE ROLE lalafo_migrator WITH LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT NOREPLICATION CONNECTION LIMIT 5 PASSWORD %L;',
  :'pass_migrator'
)
WHERE NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'lalafo_migrator')
\gexec

-- 2. Application & AI bot runtime role (least privilege)
SELECT format(
  'CREATE ROLE lalafo_app WITH LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT NOREPLICATION CONNECTION LIMIT 30 PASSWORD %L;',
  :'pass_app'
)
WHERE NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'lalafo_app')
\gexec

-- 3. Read-only ML training / analytics role
SELECT format(
  'CREATE ROLE lalafo_ml_reader WITH LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT NOREPLICATION CONNECTION LIMIT 10 PASSWORD %L;',
  :'pass_ml'
)
WHERE NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'lalafo_ml_reader')
\gexec

-- Tight per-role query timeouts to prevent slow-query DoS
ALTER ROLE lalafo_app SET statement_timeout = '15s';
ALTER ROLE lalafo_app SET lock_timeout = '3s';
ALTER ROLE lalafo_app SET idle_in_transaction_session_timeout = '15s';

ALTER ROLE lalafo_ml_reader SET statement_timeout = '30s';
ALTER ROLE lalafo_ml_reader SET idle_in_transaction_session_timeout = '15s';
ALTER ROLE lalafo_ml_reader SET default_transaction_read_only = on;

-- Transfer public schema ownership to lalafo_migrator so it can run Alembic migrations
SELECT format('GRANT CONNECT, TEMP ON DATABASE %I TO lalafo_migrator;', :'db_name') \gexec
SELECT format('GRANT CONNECT ON DATABASE %I TO lalafo_app;', :'db_name') \gexec
SELECT format('GRANT CONNECT ON DATABASE %I TO lalafo_ml_reader;', :'db_name') \gexec

ALTER SCHEMA public OWNER TO lalafo_migrator;
GRANT USAGE, CREATE ON SCHEMA public TO lalafo_migrator;
GRANT USAGE ON SCHEMA public TO lalafo_app;
GRANT USAGE ON SCHEMA public TO lalafo_ml_reader;
EOSQL
