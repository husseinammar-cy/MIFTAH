#!/usr/bin/env bash
# One-shot developer setup on Ubuntu/Debian (run as root).
set -euo pipefail
cd "$(dirname "$0")/.."
apt-get update -qq && DEBIAN_FRONTEND=noninteractive apt-get install -y postgresql sudo python3-pip nodejs npm
pg_lsclusters | grep -q online || pg_ctlcluster "$(ls /usr/lib/postgresql | tail -1)" main start
sleep 2
su postgres -c "psql -tc \"SELECT 1 FROM pg_roles WHERE rolname='miftah'\"" | grep -q 1 || su postgres -c "psql -c \"CREATE USER miftah WITH PASSWORD 'miftah_dev';\""
for db in miftah miftah_test; do
  su postgres -c "psql -tc \"SELECT 1 FROM pg_database WHERE datname='$db'\"" | grep -q 1 || su postgres -c "psql -c \"CREATE DATABASE $db OWNER miftah;\""
done
pip install --break-system-packages -r backend/requirements.txt
(cd frontend && npm install --no-audit --no-fund && npm run build)
for u in omar ali noor zainab; do id "$u" >/dev/null 2>&1 || useradd -m -s /bin/bash "$u"; done
echo "OK. Next: see README.md (seed, run backend, install agent)."
