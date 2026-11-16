#!/bin/bash
# Start-up of every database node. Any node can be the primary or a replica, so all three run this.
#   empty data dir, a primary exists  -> clone it and run as a replica
#   empty data dir, none exists       -> the first node (BOOTSTRAP_PRIMARY=1) creates the database, the others wait
#   data dir exists                   -> start as before, except a stale primary (see below)
set -e

# Name of the other node that accepts writes right now, if there is one
find_primary() {
    for host in $PRIMARY_HOSTS; do
        [ "$host" = "$NODE_NAME" ] && continue
        in_recovery=$(PGPASSWORD=$POSTGRES_PASSWORD PGCONNECT_TIMEOUT=3 \
            psql -h "$host" -U "$POSTGRES_USER" -d "$POSTGRES_DB" -Atc "SELECT pg_is_in_recovery()" 2>/dev/null) || continue
        if [ "$in_recovery" = f ]; then echo "$host"; return; fi
    done
}

clone() {
    find "$PGDATA" -mindepth 1 -delete 2>/dev/null || true
    mkdir -p "$PGDATA" && chown postgres:postgres "$PGDATA" && chmod 700 "$PGDATA"
    gosu postgres env PGPASSWORD="$REPL_PASSWORD" pg_basebackup \
        -d "host=$1 user=replicator application_name=$NODE_NAME" -D "$PGDATA" -R -X stream
}

if [ -s "$PGDATA/PG_VERSION" ]; then
    # A node that thinks it is the primary while another one already is, was replaced while it was down.
    # Starting it would give two primaries, so throw its data away and clone the real one. Whatever it
    # still held that no replica got was never confirmed to a user (synchronous replication).
    if [ ! -e "$PGDATA/standby.signal" ]; then
        primary=$(find_primary)
        if [ -n "$primary" ]; then
            echo "$NODE_NAME was replaced by $primary while it was away, rebuilding it as a replica"
            clone "$primary"
        fi
    fi
else
    until primary=$(find_primary) && [ -n "$primary" ]; do
        [ "$BOOTSTRAP_PRIMARY" = 1 ] && break
        echo "waiting for a primary to clone"; sleep 2
    done
    [ -n "$primary" ] && clone "$primary"
fi

exec docker-entrypoint.sh postgres
