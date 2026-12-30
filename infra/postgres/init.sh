#!/bin/bash
# Creates one login per service, so that no running service owns tables or can bypass row-level security.
# Safe to run again: it adds what is missing and sets the passwords to the current values, which is also how
# passwords are changed. Needs a database administrator: locally POSTGRES_USER, elsewhere PGHOST, PGUSER and so on.
set -euo pipefail
export PGUSER="${POSTGRES_USER:-${PGUSER:-postgres}}"

sql() { psql -qX -v ON_ERROR_STOP=1 "$@"; }

role() { # name, password, attributes. Without a password the role is skipped.
  [ -n "$2" ] || return 0
  sql --dbname postgres -v name="$1" -v pass="$2" <<SQL
SELECT format('CREATE ROLE %I', :'name') WHERE NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = :'name') \gexec
ALTER ROLE :"name" LOGIN PASSWORD :'pass' NOSUPERUSER NOCREATEDB NOREPLICATION ${3:-NOCREATEROLE NOBYPASSRLS};
SQL
}

database() { # name, owner
  [ -n "$(sql --dbname postgres -Atc "SELECT 1 FROM pg_roles WHERE rolname = '$2'")" ] || return 0
  sql --dbname postgres -v name="$1" -v owner="$2" <<'SQL'
SELECT format('GRANT %I TO CURRENT_USER', :'owner') WHERE NOT pg_has_role(current_user, :'owner', 'MEMBER') \gexec
SELECT format('CREATE DATABASE %I OWNER %I', :'name', :'owner') WHERE NOT EXISTS (SELECT 1 FROM pg_database WHERE datname = :'name') \gexec
REVOKE CONNECT ON DATABASE :"name" FROM PUBLIC;
SQL
}

role iam_owner "$DB_OWNER_PASSWORD"
role iam_api "$DB_API_PASSWORD"
role iam_worker "$DB_WORKER_PASSWORD"
role iam_promoter "$DB_PROMOTER_PASSWORD"
role iam_maintenance "$DB_MAINTENANCE_PASSWORD"
# Reads every row for backups and can change nothing.
role iam_backup "${DB_BACKUP_PASSWORD:-}" "NOCREATEROLE BYPASSRLS"
role keycloak "${DB_KEYCLOAK_PASSWORD:-}"
# The migration grants rights to these two. Outside the lab they stay without a login.
sql --dbname postgres <<'SQL'
SELECT 'CREATE ROLE ' || r || ' NOLOGIN' FROM unnest(ARRAY['iam_lab', 'inventory_app']) r WHERE NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = r) \gexec
SQL

database iam iam_owner
database keycloak keycloak
sql --dbname postgres -c 'GRANT CONNECT ON DATABASE iam TO iam_owner, iam_api, iam_worker, iam_promoter, iam_maintenance, iam_lab, inventory_app;'
sql --dbname iam -c 'CREATE EXTENSION IF NOT EXISTS vector;'

if [ -n "${DB_BACKUP_PASSWORD:-}" ]; then
  sql --dbname postgres -c 'GRANT pg_read_all_data TO iam_backup;' -c 'GRANT CONNECT ON DATABASE iam TO iam_backup;'
  [ -z "${DB_KEYCLOAK_PASSWORD:-}" ] || sql --dbname postgres -c 'GRANT CONNECT ON DATABASE keycloak TO iam_backup;'
fi

if [ -n "${DB_LAB_PASSWORD:-}" ]; then
  role iam_lab "$DB_LAB_PASSWORD"
  # Vault uses this role only to create and drop short-lived accounts.
  role vault_admin "$DB_VAULT_PASSWORD" "CREATEROLE NOBYPASSRLS"
  database lab iam_lab
  sql --dbname postgres -c 'GRANT inventory_app TO vault_admin WITH ADMIN OPTION;' -c 'GRANT CONNECT ON DATABASE lab TO iam_lab, vault_admin, inventory_app;'
fi
echo "database logins are up to date"
