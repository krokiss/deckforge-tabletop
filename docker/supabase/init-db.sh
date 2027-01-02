#!/bin/sh
set -e
psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" \
  -v pw="$POSTGRES_PASSWORD" <<'EOSQL'
ALTER ROLE authenticator WITH LOGIN PASSWORD :'pw';
ALTER ROLE supabase_storage_admin WITH LOGIN PASSWORD :'pw';
EOSQL
