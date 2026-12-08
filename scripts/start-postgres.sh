#!/usr/bin/env bash
# Start the local PostgreSQL cluster (Ubuntu/Debian) if it is not running.
set -e
pg_lsclusters | grep -q online || pg_ctlcluster "$(ls /usr/lib/postgresql | tail -1)" main start
sleep 2; pg_lsclusters
