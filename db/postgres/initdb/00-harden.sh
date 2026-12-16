#!/bin/sh
set -eu

# Replace default pg_hba.conf with strict TLS + SCRAM-SHA-256 policy
cp /etc/postgresql/pg_hba.conf "$PGDATA/pg_hba.conf"
chmod 600 "$PGDATA/pg_hba.conf"

# Append hardening config include if not already present
if ! grep -qF "/etc/postgresql/postgresql.hardening.conf" "$PGDATA/postgresql.conf"; then
  printf "\ninclude_if_exists = '/etc/postgresql/postgresql.hardening.conf'\n" >> "$PGDATA/postgresql.conf"
fi
