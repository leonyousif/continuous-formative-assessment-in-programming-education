#!/bin/sh
set -eu

# Check the shared settings before creating the database or its password.
case "$MOODLE_PORT" in
    ''|0*|*[!0-9]*) echo "Invalid MOODLE_PORT" >&2; exit 2 ;;
esac
if [ "$MOODLE_PORT" -lt 1024 ] || [ "$MOODLE_PORT" -gt 65535 ]; then
    echo "MOODLE_PORT must be between 1024 and 65535" >&2
    exit 2
fi
case "$MOODLE_TIMEZONE" in
    *..*|/*|*[!a-zA-Z0-9_+/-]*) echo "Invalid MOODLE_TIMEZONE" >&2; exit 2 ;;
esac
test -f "/usr/share/zoneinfo/$MOODLE_TIMEZONE" || { echo "Unknown MOODLE_TIMEZONE" >&2; exit 2; }
for name in "$POSTGRES_DB" "$POSTGRES_USER"; do
    echo "$name" | grep -Eq '^[a-z][a-z0-9_]{0,62}$' || {
        echo "Use simple lowercase PostgreSQL identifiers" >&2
        exit 2
    }
done

if [ ! -s "$POSTGRES_PASSWORD_FILE" ]; then
    if [ -f "$PGDATA/PG_VERSION" ]; then
        echo "Missing password for existing database. Restore the original volumes." >&2
        exit 1
    fi
    umask 077
    od -An -N32 -tx1 /dev/urandom | tr -d ' \n' > "$POSTGRES_PASSWORD_FILE"
    # The database and web containers read this volume as different users.
    chmod 0444 "$POSTGRES_PASSWORD_FILE"
    umask 022
fi
exec docker-entrypoint.sh postgres
