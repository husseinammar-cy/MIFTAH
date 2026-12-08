import Logo from "../components/Logo";
import { Panel } from "../components/ui";

const FLOW = [
  ["Request", "An employee asks for one catalogued command on one host."],
  ["Approval", "An approver reviews the justification and signs off."],
  ["Ed25519 delegation", "The server signs a time-boxed grant."],
  ["Agent verification", "The Linux agent checks the signature and its local allow-list."],
  ["Temporary sudoers rule", "A restricted file is written to /etc/sudoers.d."],
  ["Automatic removal", "The rule is deleted at expiry or on revoke."],
];
const STACK = ["FastAPI", "SQLAlchemy", "PostgreSQL", "React + TypeScript", "Vite", "Ed25519 (cryptography)", "JWT + bcrypt", "Linux sudoers / visudo"];

export default function About() {
  return (<>
    <div className="top"><div><h1>About MIFTAH</h1><p>Verified Just-In-Time Access Control</p></div><Logo size={52} /></div>
    <Panel title="The project">
      <p style={{ margin: 0 }}>MIFTAH gives employees one specific privilege, on one host, for a limited time. Every grant is cryptographically signed,
        verified independently by an agent on the target machine, and removed automatically when it expires. Every step is written to a
        tamper-evident, hash-chained audit ledger, and unauthorised changes to sudo configuration are detected as drift.</p>
    </Panel>
    <Panel title="Architecture flow" className="mt">
      <div className="flow">{FLOW.map(([t, d], i) => <div className="flow-step" key={t}><span className="n">{i + 1}</span><b>{t}</b><small>{d}</small></div>)}</div>
    </Panel>
    <Panel title="Tech stack" className="mt"><div className="chips">{STACK.map(s => <span className="pill brass" key={s}>{s}</span>)}</div></Panel>
    <p className="credit-line">Designed &amp; developed by <b>Hussein Ammar</b></p>
  </>);
}
