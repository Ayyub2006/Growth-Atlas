import Link from "next/link";

/** Authentic GrowthAtlas roofline + map-contour logomark (matches app/icon.svg and public/brand/logomark.svg). */
export function LogoMark({ size = 28 }: { size?: number }) {
  return (
    <svg width={size} height={size} viewBox="0 0 32 32" aria-hidden="true" focusable="false" className="ga-logomark">
      <rect width="32" height="32" rx="7" className="ga-logo-bg" />
      <path d="M7 24 16 7l9 17" fill="none" className="ga-logo-stroke" strokeWidth="2.4" strokeLinecap="round" strokeLinejoin="round" />
      <path d="M10.5 19.5c3.2-2.2 7.8-2.2 11 0" fill="none" className="ga-logo-stroke" strokeWidth="2" strokeLinecap="round" />
      <circle cx="16" cy="7" r="2.2" className="ga-logo-dot" />
    </svg>
  );
}

export default function Logo() {
  return (
    <Link className="brand ga-brand" href="/" aria-label="Growth Atlas, home">
      <LogoMark size={28} />
      <span className="ga-wordmark">
        Growth <span className="brand-a">Atlas</span>
      </span>
    </Link>
  );
}
