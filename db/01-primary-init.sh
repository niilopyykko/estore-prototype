#!/bin/bash
# runs once on the first node of a region: replication setup
set -e
# "a","b" form, node names contain dashes
standbys=$(for h in $PRIMARY_HOSTS; do printf '"%s",' "$h"; done); standbys=${standbys%,}
psql -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d "$POSTGRES_DB" <<SQL
CREATE ROLE replicator WITH REPLICATION LOGIN PASSWORD '${REPL_PASSWORD}';
-- set here, not on the command line: the init server would wait for a standby that does not exist yet
ALTER SYSTEM SET synchronous_standby_names = 'ANY 1 (${standbys})';
ALTER SYSTEM SET wal_keep_size = '512MB';
-- logical is needed to publish the catalogue to other regions
ALTER SYSTEM SET wal_level = 'logical';
SQL
echo "host replication replicator all scram-sha-256" >> "$PGDATA/pg_hba.conf"
