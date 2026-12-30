#!/bin/bash
# Runs once, when the database volume is empty. Creates one login per service so
# that no running service owns tables or can bypass row-level security.
set -euo pipefail

role() { # name, password
  psql -v ON_ERROR_STOP=1 -v name="$1" -v pass="$2" --username "$POSTGRES_USER" --dbname postgres <<'SQL'
CREATE ROLE :"name" LOGIN PASSWORD :'pass' NOSUPERUSER NOCREATEDB NOCREATEROLE NOBYPASSRLS;
SQL
}

role iam_owner "$DB_OWNER_PASSWORD"
role iam_api "$DB_API_PASSWORD"
role iam_worker "$DB_WORKER_PASSWORD"
role iam_promoter "$DB_PROMOTER_PASSWORD"
role iam_lab "$DB_LAB_PASSWORD"
role keycloak "$DB_KEYCLOAK_PASSWORD"

# Vault uses this role only to create and drop short-lived accounts.
psql -v ON_ERROR_STOP=1 -v pass="$DB_VAULT_PASSWORD" --username "$POSTGRES_USER" --dbname postgres <<'SQL'
CREATE ROLE vault_admin LOGIN PASSWORD :'pass' CREATEROLE NOSUPERUSER NOBYPASSRLS;
CREATE ROLE inventory_app NOLOGIN;
GRANT inventory_app TO vault_admin WITH ADMIN OPTION;
CREATE DATABASE iam OWNER iam_owner;
CREATE DATABASE keycloak OWNER keycloak;
CREATE DATABASE lab OWNER iam_lab;
REVOKE CONNECT ON DATABASE iam, keycloak, lab FROM PUBLIC;
GRANT CONNECT ON DATABASE iam TO iam_owner, iam_api, iam_worker, iam_promoter, iam_lab, inventory_app;
GRANT CONNECT ON DATABASE keycloak TO keycloak;
GRANT CONNECT ON DATABASE lab TO iam_lab, vault_admin, inventory_app;
SQL

psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname iam -c 'CREATE EXTENSION IF NOT EXISTS vector;'
