import Link from "next/link";
import { LogoMark } from "./Logo";

export default function SiteFooter({ preview = false }: { preview?: boolean }) {
  return (
    <footer className="chrome chrome-f ga-ftr">
      <div className="w ga-ftr-inner">
        <div className="ga-ftr-grid">
          <div className="ga-ftr-brand">
            <Link href="/" className="ga-ftr-logo" aria-label="Growth Atlas, home">
              <LogoMark size={26} />
              <span className="ga-wordmark">Growth Atlas</span>
            </Link>
            <p className="ga-ftr-desc">
              Indian housing market intelligence built on public indices, regulatory registers, and dated asking ranges.
              Asking prices, registered indices, and lender valuations are never mixed.
            </p>
            {preview ? <span className="ga-ftr-badge">Preview build · verification in progress</span> : null}
          </div>

          <div className="ga-ftr-col">
            <p className="ga-ftr-head">Markets</p>
            <nav aria-label="Markets">
              <Link href="/">India overview</Link>
              <Link href="/#states">States &amp; UTs</Link>
              <Link href="/gujarat">Gujarat</Link>
              <Link href="/gujarat/ahmedabad">Ahmedabad</Link>
              <Link href="/search">Search places</Link>
            </nav>
          </div>

          <div className="ga-ftr-col">
            <p className="ga-ftr-head">Research &amp; Data</p>
            <nav aria-label="Research and data">
              <Link href="/gujarat/ahmedabad/bopal#budget">Budget Lens</Link>
              <Link href="/housing-finance">Housing finance</Link>
              <Link href="/how-we-calculate">How we calculate</Link>
              <Link href="/data-credits">Data credits</Link>
            </nav>
          </div>

          <div className="ga-ftr-col">
            <p className="ga-ftr-head">About &amp; Legal</p>
            <nav className="legal-links" aria-label="About and legal">
              <Link href="/account">Account</Link>
              <Link href="/privacy">Privacy notice</Link>
              <Link href="/terms">Terms</Link>
              <Link href="/cookies">Cookie list</Link>
              <button type="button" className="btnlink" data-consent-open>
                Privacy choices
              </button>
            </nav>
          </div>
        </div>

        <div className="ga-ftr-bottom">
          <p className="ga-ftr-copy">
            <strong>Growth Atlas</strong> · growthatlas.in{preview ? " · preview" : ""}
          </p>
          <p className="ga-ftr-sources">
            Sources: RBI DBIE house price index, NHB RESIDEX, GujRERA register export. Project counts are not units.
            Asking prices are not sale prices. Map data ©{" "}
            <a href="https://www.openstreetmap.org/copyright">OpenStreetMap contributors</a> (ODbL).
          </p>
        </div>
      </div>
    </footer>
  );
}
