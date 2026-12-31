import Link from "next/link";

export function LogoMark({ size = 28 }: { size?: number }) {
  return (
    <svg width={size} height={size} viewBox="0 0 30 30" aria-hidden="true" focusable="false">
      <rect x="1" y="17" width="7" height="12" rx="2" fill="#2FB5A8" />
      <rect x="11.5" y="9" width="7" height="20" rx="2" fill="#FFC857" />
      <rect x="22" y="1" width="7" height="28" rx="2" fill="#F0825A" />
    </svg>
  );
}

export default function Logo() {
  return (
    <Link className="brand" href="/" aria-label="Growth Atlas, home">
      <LogoMark />
      <span>Growth <span className="brand-a">Atlas</span></span>
    </Link>
  );
}
