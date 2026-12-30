#!/bin/bash
# restore FILE DATABASE   Reads an encrypted backup into an empty database. Run database-logins first.
# AGE_KEY_FILE holds the private key, which belongs outside the cluster except during a restore.
set -euo pipefail
file="$1" database="$2"
: "${AGE_KEY_FILE:?the private key file is required}"
(cd "$(dirname "$file")" && sha256sum -c "$(basename "$file").sha256")
tables="$(psql -XAt -d "$database" -c "SELECT count(*) FROM pg_tables WHERE schemaname NOT IN ('pg_catalog', 'information_schema')")"
[ "$tables" = 0 ] || { echo "refusing: $database already contains $tables tables" >&2; exit 1; }
age --decrypt --identity "$AGE_KEY_FILE" "$file" | pg_restore --exit-on-error --no-comments --dbname="$database"
echo "{\"event\": \"restored\", \"database\": \"$database\"}"
