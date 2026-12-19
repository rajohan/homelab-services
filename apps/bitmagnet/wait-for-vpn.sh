#!/bin/sh
set -eu
# Docker restores containers without enforcing Compose health dependencies.
# DHT bootstrap must not run while Gluetun is still installing its VPN/DNS rules.
attempt=0
until curl --fail --silent --show-error --connect-timeout 1 --max-time 2 http://127.0.0.1:9999/ >/dev/null 2>&1; do
    if [ "$attempt" -eq 0 ]; then
        printf '%s\n' 'Waiting for Gluetun VPN readiness before starting Bitmagnet.'
    fi
    attempt=$((attempt + 1))
    if [ "$attempt" -ge 30 ]; then
        printf '%s\n' 'VPN readiness failed after bounded retries; Bitmagnet was not started.' >&2
        exit 1
    fi
    sleep 2
done
printf '%s\n' 'Gluetun VPN readiness confirmed; starting Bitmagnet.'
exec /usr/local/bin/bitmagnet "$@"
