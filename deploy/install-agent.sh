#!/usr/bin/env bash
# Install the MIFTAH agent on a Linux host.  Run as root.
#   ./install-agent.sh <agent.json> <server_public.pem>
set -euo pipefail
[ "$(id -u)" = 0 ] || { echo "run as root"; exit 1; }
CFG="${1:?usage: install-agent.sh agent.json server_public.pem}"; PUB="${2:?server public key (PEM)}"
HERE="$(cd "$(dirname "$0")/.." && pwd)"
command -v visudo >/dev/null || { echo "sudo/visudo is required"; exit 1; }
python3 -c "import cryptography" 2>/dev/null || { echo "missing: apt install python3-cryptography"; exit 1; }

install -d -m 0755 /opt/miftah && rm -rf /opt/miftah/miftah_common /opt/miftah/miftah_agent
cp -r "$HERE/miftah_common" "$HERE/agent/miftah_agent" /opt/miftah/
find /opt/miftah -name __pycache__ -prune -exec rm -rf {} +
chown -R root:root /opt/miftah && chmod -R go-w /opt/miftah          # code that runs as root must not be writable by others

install -d -m 0750 /etc/miftah /var/lib/miftah
install -m 0640 "$PUB" /etc/miftah/server_public.pem
install -m 0600 "$CFG" /etc/miftah/agent.json
# point the config at the installed key
python3 - <<'PY'
import json; p="/etc/miftah/agent.json"; c=json.load(open(p)); c["server_public_key"]="/etc/miftah/server_public.pem"; json.dump(c,open(p,"w"),indent=2)
PY
grep -q '^@includedir /etc/sudoers.d\|^#includedir /etc/sudoers.d' /etc/sudoers || { echo "WARNING: /etc/sudoers does not include /etc/sudoers.d - grants will have no effect"; }

# record the legitimate sudo configuration as the drift-detection baseline
PYTHONPATH=/opt/miftah python3 -m miftah_agent baseline -c /etc/miftah/agent.json

if [ -d /run/systemd/system ]; then
  install -m 0644 "$HERE/deploy/miftah-agent.service" /etc/systemd/system/miftah-agent.service
  systemctl daemon-reload && systemctl enable --now miftah-agent
  systemctl --no-pager status miftah-agent | head -5
else
  echo "systemd is not running here: installed files only. Start manually with:"
  echo "  PYTHONPATH=/opt/miftah python3 -m miftah_agent run -c /etc/miftah/agent.json"
fi
