#!/usr/bin/env bash
# MIFTAH one-command demo (Ubuntu/Debian, run as root, after ./scripts/dev-setup.sh once).
#   sudo ./scripts/demo.sh            start everything and print the URL + accounts
#   sudo ./scripts/demo.sh stop       stop the backend and the agent started by this script
set -euo pipefail
cd "$(dirname "$0")/.."
ROOT="$PWD"
[ "$(id -u)" = 0 ] || { echo "run as root (the agent writes /etc/sudoers.d)"; exit 1; }
RUN=/tmp/miftah-demo; mkdir -p "$RUN"
PORT="${MIFTAH_PORT:-8000}"

if [ "${1:-}" = "stop" ]; then
  for f in backend agent; do [ -f "$RUN/$f.pid" ] && kill "$(cat "$RUN/$f.pid")" 2>/dev/null || true; rm -f "$RUN/$f.pid"; done
  systemctl stop miftah-agent 2>/dev/null || true
  echo "stopped."; exit 0
fi

echo "▌ 1/6 PostgreSQL";            ./scripts/start-postgres.sh >/dev/null
echo "▌ 2/6 Linux accounts (omar ali noor zainab)";         for u in omar ali noor zainab; do id "$u" >/dev/null 2>&1 || useradd -m -s /bin/bash "$u"; done
echo "▌ 3/6 Frontend build";        [ -d frontend/dist ] || (cd frontend && npm install --no-audit --no-fund >/dev/null && npm run build >/dev/null)
export PYTHONPATH="$ROOT:$ROOT/backend"

echo "▌ 4/6 Seed demo data";        # idempotent; only a NEW host yields an agent config
python3 -m app.seed --agent-config "$RUN/agent.json" --pubkey-out "$RUN/server_public.pem" | grep -v '^host token' || true
if [ -f "$RUN/agent.json" ]; then ./deploy/install-agent.sh "$RUN/agent.json" "$RUN/server_public.pem" >/dev/null; rm -f "$RUN/agent.json"; fi
[ -f /etc/miftah/agent.json ] || { echo "agent is not installed and the host already existed in the DB: delete the DB or install the agent manually (README)"; exit 1; }

# older installs only allowed "demo_employee": make sure the agent accepts the per-employee accounts
python3 - <<'PY'
import json
p = "/etc/miftah/agent.json"; c = json.load(open(p)); u = c.get("allowed_users", [])
want = ["omar", "ali", "noor", "zainab"]
if any(x not in u for x in want):
    c["allowed_users"] = sorted(set(u) | set(want)); json.dump(c, open(p, "w"), indent=2)
    print("   agent.json: allowed_users ->", c["allowed_users"])
PY

echo "▌ 5/6 Backend (UI + API on :$PORT)"
[ -f "$RUN/backend.pid" ] && kill "$(cat "$RUN/backend.pid")" 2>/dev/null || true
nohup python3 -m uvicorn app.main:app --host 127.0.0.1 --port "$PORT" >"$RUN/backend.log" 2>&1 & echo $! >"$RUN/backend.pid"
for _ in $(seq 1 30); do curl -fs "http://127.0.0.1:$PORT/api/health" >/dev/null && break; sleep 1; done

echo "▌ 6/6 Agent"
if [ -d /run/systemd/system ]; then systemctl restart miftah-agent
else
  [ -f "$RUN/agent.pid" ] && kill "$(cat "$RUN/agent.pid")" 2>/dev/null || true
  PYTHONPATH=/opt/miftah nohup python3 -m miftah_agent run -c /etc/miftah/agent.json >"$RUN/agent.log" 2>&1 & echo $! >"$RUN/agent.pid"
fi

cat <<MSG

  ┌──────────────────────────────────────────────────────────┐
  │  MIFTAH is up →  http://127.0.0.1:$PORT
  │  password for all accounts:  Miftah#Demo2026
  │    admin   (admin)                 sara  (approver)
  │    omar    (employee, Web Admin)   ali   (employee, Network Admin)
  │    (each employee has the same-named Linux account: omar, ali, noor, zainab)
  │    noor    (employee, System Admin) zainab (employee, Regular)
  │    layla   (auditor)
  │  narrated terminal demo:  python3 scripts/demo_scenario.py
  │  logs: $RUN/backend.log  $RUN/agent.log   stop: ./scripts/demo.sh stop
  └──────────────────────────────────────────────────────────┘
MSG
