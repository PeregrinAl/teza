#!/bin/sh
set -eu
# Generated APP_PASSWORD is URL-safe and never printed or passed as a CLI argument.
case "$APP_PASSWORD" in *[!A-Za-z0-9_-]*|'') echo 'Invalid generated app password' >&2; exit 1;; esac
printf "CREATE ROLE teza LOGIN PASSWORD '%s';\nALTER DATABASE teza OWNER TO teza;\nALTER SCHEMA public OWNER TO teza;\n" "$APP_PASSWORD" | psql -v ON_ERROR_STOP=1 -U postgres -d teza
