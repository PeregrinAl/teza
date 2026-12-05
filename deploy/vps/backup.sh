#!/bin/sh
set -eu
umask 077
install -d -m 700 /var/backups/teza
name="/var/backups/teza/teza-$(date -u +%Y%m%dT%H%M%SZ).dump"
/usr/local/bin/teza-compose exec -T db pg_dump -U postgres --role=teza -d teza --format=custom --no-owner --no-acl > "$name.partial"
test -s "$name.partial"
mv "$name.partial" "$name"
find /var/backups/teza -name 'teza-*.dump' -type f -mtime +7 -delete
printf 'Backup ready: %s\n' "$name"
