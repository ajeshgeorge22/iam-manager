#!/bin/bash
# Writes one encrypted file per database to BACKUP_DIR. Only the public key is needed here, so neither this job nor
# anyone who copies the files can read them. Connection: PGHOST, PGUSER, PGPASSWORD, PGSSLMODE, PGSSLROOTCERT.
set -euo pipefail
umask 077
: "${BACKUP_RECIPIENT:?the age public key is required, because backups contain designs and password hashes}"
DIR="${BACKUP_DIR:-/backups}" KEEP="${BACKUP_KEEP_DAYS:-14}" STAMP="$(date -u +%Y%m%dT%H%M%SZ)"

for database in ${BACKUP_DATABASES:-iam keycloak}; do
  file="$DIR/$database-$STAMP.dump.age"
  # A file gets its final name only when the whole pipeline succeeded.
  pg_dump --format=custom --compress=6 --dbname="$database" | age --recipient "$BACKUP_RECIPIENT" --output "$file.part"
  mv "$file.part" "$file"
  (cd "$DIR" && sha256sum "$(basename "$file")" > "$(basename "$file").sha256")
  echo "{\"event\": \"backup_written\", \"file\": \"$(basename "$file")\", \"bytes\": $(stat -c %s "$file")}"
done
# Old copies go only after the new ones exist.
find "$DIR" -maxdepth 1 -name '*.dump.age*' -mtime "+$KEEP" -delete
find "$DIR" -maxdepth 1 -name '*.part' -mmin +720 -delete
