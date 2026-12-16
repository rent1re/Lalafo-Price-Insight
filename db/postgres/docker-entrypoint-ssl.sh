#!/bin/sh
set -eu

SSL_DIR="/var/lib/postgresql/ssl"
mkdir -p "$SSL_DIR"

if [ ! -f "$SSL_DIR/server.crt" ] || [ ! -f "$SSL_DIR/server.key" ]; then
  openssl req -new -x509 -days 365 -nodes \
    -out "$SSL_DIR/server.crt" \
    -keyout "$SSL_DIR/server.key" \
    -subj "/CN=lalafo-postgres" \
    -addext "subjectAltName=DNS:db,DNS:localhost,IP:127.0.0.1"
fi

chown -R postgres:postgres "$SSL_DIR"
chmod 700 "$SSL_DIR"
chmod 600 "$SSL_DIR/server.key"
chmod 644 "$SSL_DIR/server.crt"

exec docker-entrypoint.sh "$@"
