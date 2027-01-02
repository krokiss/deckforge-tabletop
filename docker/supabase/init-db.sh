#!/bin/sh
# Run in a subshell so set -eu does not leak if the entrypoint sources this
# script on a Windows bind mount without the execute bit set.
(
  set -eu
  admin_user="$POSTGRES_USER"
  if psql -tAc "SELECT 1 FROM pg_roles WHERE rolname = 'supabase_admin'" \
       --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" | grep -qx 1; then
    admin_user="supabase_admin"
  fi
  psql -v ON_ERROR_STOP=1 --username "$admin_user" --dbname "$POSTGRES_DB" \
    -v pw="$POSTGRES_PASSWORD" <<'EOSQL'
SET log_statement = 'none';
ALTER ROLE authenticator WITH LOGIN PASSWORD :'pw';
ALTER ROLE supabase_storage_admin WITH LOGIN PASSWORD :'pw';
EOSQL
)
