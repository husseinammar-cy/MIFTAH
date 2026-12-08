# MIFTAH — Architecture & Security Design

## 1. Components
| Component | Tech | Responsibility |
|---|---|---|
| `miftah_common` | Python, `cryptography` | Ed25519 sign/verify (domain‑separated, canonical JSON) and the **only** sudoers renderer/validator, shared by server and agent so they cannot disagree. |
| Backend | FastAPI, SQLAlchemy, PostgreSQL | Auth (bcrypt + JWT, lockout), RBAC matrix, catalogue/policies, requests & approvals, grant signing, expiry sweeper (3 s), agent sync endpoint, drift alerts, hash‑chained audit log. |
| Agent | stdlib + `cryptography`, systemd service (root) | Pulls work, verifies, writes `/etc/sudoers.d/miftah-<id>`, enforces expiry locally, scans for tampering, reports. |
| Frontend | React 18 + TypeScript + Vite | Live Keyring (cylinder‑dial countdowns), Ask for a key, Approvals, Grant history, Fleet & Drift, Catalog & Policies, Security Ledger. |

## 2. Data model (PostgreSQL)
`users` · `hosts` (agent token stored as SHA‑256) · `templates` (catalogue: fixed argv lists) · `policies` (role × template × host/tag × max minutes) ·
`requests` · `grants` (signed payload + signature, revoke payload + signature) · `drift_alerts` · `audit_events` (hash chain).

## 3. Lifecycle
```
request ──policy? no → 403 + audit (deny by default)
   │ yes
pending ──(30 min TTL)→ expired      ├─ reject / cancel
   │ approve (different person, role approver/admin; may shorten, never extend; policy re‑evaluated)
grant: pending_apply ──agent verifies+applies, acks→ active ──┬─ manual revoke ─┐
                                                              ├─ expiry sweep ───┤→ revoke_pending (signed revoke)
                                                              └─ agent local timer ┘      ──agent removes+acks→ revoked | expired
                                   agent refuses → failed (critical audit event)
```

## 4. Signed grant (what the agent verifies)
```json
{"type":"grant","grant_id":"<uuid4 hex>","host":"srv1","user":"demo_employee","run_as":"root",
 "commands":[["/usr/bin/id","-u"]],"not_before":1795857000,"expires_at":1795857600,
 "requester":"omar","approver":"sara","template":"identity-check","nonce":"…"}
```
Signature = Ed25519(`"MIFTAH-JIT-v1\0" ‖ canonical_json(payload)`). Revocations are signed the same way (`type:"revoke"`).
Agent checks, in order: signature → type → field syntax → host == own hostname → not tombstoned (anti‑replay) → time window (30 s skew) →
duration ≤ local max → **every command ∈ local allow‑list** → binary root‑owned & not group/world‑writable → user allowed locally,
exists, UID ≥ 1000 (never root/system accounts) → render → `visudo -cf` on a hidden temp file → atomic `rename` to mode 0440.

Resulting file (one fixed rule, no wildcards, `""` pins argument‑less commands to zero arguments):
```
demo_employee ALL = (root) NOPASSWD: /usr/bin/id -u
```

## 5. Security rules → where they are enforced
| Rule | Enforcement |
|---|---|
| Deny by default | No policy ⇒ request refused (`policy.evaluate`); no sudoers file ⇒ sudo denies. Tested. |
| Least privilege | Grants are fixed argv lists from the catalogue; exact‑argument sudoers match; duration capped by template, policy and agent. |
| No self‑approval | Server blocks `requester == approver` (critical audit event). Tested. |
| No blanket privileges | Policies reject `*`/empty host selector; catalogue rejects `ALL`, wildcards, relative paths, shells/interpreters/editors/pagers; `root` can never be a grantee. |
| No arbitrary shell | Argument grammar `[A-Za-z0-9_.@+/-]+`; 80 escape‑capable binaries denied; agent re‑validates independently. |
| Don't trust UI or DB alone | JWT role re‑read from DB on every request; **agent trusts only its public key + local policy file**, so even a stolen signing key or edited DB cannot grant a command outside the local allow‑list. |
| Verify before apply | See §4. Forged, modified, replayed, wrong‑host, over‑long and non‑allow‑listed grants are rejected in real tests. |
| Safe expiry/revocation | Server sweeper issues signed revokes; agent additionally removes at `expires_at` with its own clock, **even if the server is unreachable** (tested). Tombstones stop replay. |
| Audit | `audit_events` with `hash = SHA256(prev ‖ canonical(event))`; `/api/audit/verify` detects edited/deleted rows (tested). |
| Drift detection | Agent: unknown `miftah-*` file (removed), modified grant file (restored from signed payload), deleted active grant (restored), new/changed non‑MIFTAH sudoers files and `/etc/sudoers` (reported only — they belong to the human admin). Server: cross‑checks DB vs what the agent reports. |

## 6. Limitations / threat‑model notes
* A process started via `sudo` before expiry keeps running; MIFTAH withdraws the *ability to start new ones*.
* Root on the target host can defeat any host agent; MIFTAH detects and reports, it cannot out‑rank root.
* The drift baseline is taken at install (`miftah-agent baseline`); install on a clean host, re‑baseline after intentional admin changes.
* An attacker with full DB write access could rewrite the *entire* audit chain consistently; periodically export the chain head (`/api/audit/verify`) to an external system.
* Dev setup is HTTP; production needs TLS (agent supports `https` + `ca_file`) and a secrets store for `signing_key.pem` (currently a 0600 file).
* Single signing key, no rotation tooling; no Alembic migrations; agent token lives in `/etc/miftah/agent.json` (0600).
