# MIFTAH — Verified Just‑In‑Time Access Control System
**Developed by HUSSEIN AMMAR** · مفتاح: نظام تحكّم بالصلاحيات المؤقتة الموثّقة على أجهزة Linux

An employee asks for **one specific privilege**, on **one host**, for a **limited time**. An approver signs the grant
(Ed25519). The agent on the target machine **verifies the signature and its own local policy**, writes a **restricted
sudoers rule**, and **removes it automatically** when time runs out or it is revoked. Unauthorized edits to sudo
configuration are detected and reported.

```
 Browser (React/TS)           MIFTAH server (FastAPI + PostgreSQL)              Target Linux host
 ┌──────────────┐  HTTPS/JWT  ┌─────────────────────────────────────┐  poll   ┌─────────────────────────────┐
 │ Live Keyring │────────────▶│ RBAC · policies · requests/approvals │◀───────│ miftah-agent (systemd, root) │
 │ Approvals …  │             │ Ed25519 signer (private key)         │ signed │ • verifies Ed25519 signature │
 └──────────────┘             │ hash‑chained audit log · drift alerts│ grants │ • LOCAL allow‑list + limits  │
                              └─────────────────────────────────────┘ & acks │ • visudo -cf → /etc/sudoers.d│
                                                                             │ • local expiry timer         │
                                                                             │ • tamper scan + self‑heal    │
                                                                             └─────────────────────────────┘
```

## Quick start (Ubuntu/Debian, as root)
```bash
cd MIFTAH
./scripts/dev-setup.sh                 # PostgreSQL, sudo, Python deps, builds the UI, creates Linux users omar, ali, noor, zainab
export PYTHONPATH=$PWD:$PWD/backend
python3 -m app.seed --agent-config /tmp/agent.json --pubkey-out /tmp/server_public.pem
./deploy/install-agent.sh /tmp/agent.json /tmp/server_public.pem   # installs /opt/miftah + systemd unit
./scripts/run-backend.sh               # UI + API on http://127.0.0.1:8000
```
Open **http://127.0.0.1:8000** — demo users (password `Miftah#Demo2026`): `admin`, `sara` (approver), `omar` (employee → Linux user `omar`; likewise ali, noor, zainab), `layla` (auditor).
Without systemd (containers): `PYTHONPATH=/opt/miftah python3 -m miftah_agent run -c /etc/miftah/agent.json`.
Developing the UI: `cd frontend && npm run dev` (port 5173, proxies to :8000).

## Tests (all real — PostgreSQL, real `sudo`, real `/etc/sudoers.d`)
```bash
./scripts/start-postgres.sh && python3 -m pytest        # 71 tests; sudo tests need root and are SKIPPED, never faked, otherwise
python3 scripts/demo_scenario.py [--revoke]              # narrated live demo; ./scripts/demo.sh starts everything
```
| File | What it proves |
|---|---|
| `test_crypto_sudoers.py` | signatures break on any tamper; shell/wildcard/relative/injection commands rejected |
| `test_api.py` | deny‑by‑default, self‑approval blocked, duration caps, RBAC, lockout, audit‑chain tamper detection, expiry sweep |
| `test_agent_real_sudo.py` | real sudo: exact‑command grants, revoke, local expiry, forged/over‑limit grants refused, tamper detected + restored, bad sudoers never reaches disk |
| `test_e2e.py` | live HTTP server + agent + sudo: request → approve → apply → use → revoke/expire → drift on dashboard |

## Layout
`miftah_common/` shared crypto + strict sudoers renderer · `backend/app/` FastAPI · `agent/miftah_agent/` the agent ·
`frontend/` React+TS · `deploy/` systemd unit + installer · `scripts/` setup, run, demo · `docs/` architecture, security, demo script.

## Known limits (honest list) — see `docs/ARCHITECTURE.md` §6
Processes already started via `sudo` keep running after revocation · dev setup uses plain HTTP (put TLS in front for real use) ·
one signing key, no rotation tooling yet · schema created with `create_all` (no Alembic migrations) ·
agent clocks must be NTP‑synced · UI was type‑checked and built but is a hand‑written design not covered by browser tests.

## Author
**Hussein Ammar** — designed and developed MIFTAH as a university cybersecurity project.
© 2026 Hussein Ammar — All rights reserved.
