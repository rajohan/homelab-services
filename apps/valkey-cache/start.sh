#!/bin/sh
set -eu
: "${REDIS_PASSWORD:?Valkey password missing}"
# Never place the password in argv or write a config/export file. Escape Valkey
# quoted-string syntax, then feed the nonsecret config plus password on stdin.
escaped=$(printf '%s' "$REDIS_PASSWORD" | sed 's/\\/\\\\/g; s/"/\\"/g')
{
    cat /config/valkey.conf
    printf '\nrequirepass "%s"\n' "$escaped"
} | /usr/local/bin/docker-entrypoint.sh valkey-server - &
valkey_pid=$!
trap 'trap - TERM INT; kill -TERM "$valkey_pid" 2>/dev/null || true; wait "$valkey_pid" || true; exit 0' TERM INT
wait "$valkey_pid"
