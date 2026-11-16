#!/bin/bash
# US subscribes to the EU catalogue (asynchronous, one way)
set -e
psql -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d "$POSTGRES_DB" <<SQL
CREATE SUBSCRIPTION catalog_from_eu
    CONNECTION 'host=eu-db1,eu-db2 port=5432 dbname=estore user=app password=${POSTGRES_PASSWORD} target_session_attrs=read-write'
    PUBLICATION catalog;
SQL
