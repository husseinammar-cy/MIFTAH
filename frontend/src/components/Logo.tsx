export default function Logo({ size = 34 }: { size?: number }) {
  return (<svg width={size} height={size} viewBox="0 0 40 40" fill="none" aria-hidden>
    <circle cx="13" cy="20" r="8" stroke="#d6aa52" strokeWidth="3.2" /><circle cx="13" cy="20" r="2.6" fill="#d6aa52" />
    <path d="M21 20h16M32 20v7M27 20v5M37 20v4" stroke="#d6aa52" strokeWidth="3.2" strokeLinecap="round" /></svg>);
}
