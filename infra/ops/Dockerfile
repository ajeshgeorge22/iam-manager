# Backup, restore and database logins. Used by jobs, never by a running service.
FROM postgres:17-alpine@sha256:84962f84a57fd2e6333de040999ad81cb6497e10bbf428579955fec06c5db325
RUN apk upgrade --no-cache && apk add --no-cache age openssl && rm -f /usr/local/bin/gosu
COPY infra/postgres/init.sh /usr/local/bin/database-logins
COPY infra/ops/backup.sh /usr/local/bin/backup
COPY infra/ops/restore.sh /usr/local/bin/restore
RUN chmod 755 /usr/local/bin/database-logins /usr/local/bin/backup /usr/local/bin/restore
USER 10001
ENTRYPOINT []
CMD ["backup"]
