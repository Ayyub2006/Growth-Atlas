import NavOverflowCue from "@/components/NavOverflowCue";
import ThemeKeeper from "@/components/ThemeKeeper";
import type { Metadata, Viewport } from "next";
import Link from "next/link";
import localFont from "next/font/local";
import "@astryxdesign/theme-neutral/theme.css";
import "./globals.css";
import "./atlas.css";
import "./brand.css";
import "./tpl.css";
import "./board-theme.css";
import "./board-type.css";
import "./home-layout.css";
import "./boards.css";
import "./boards-mobile.css";
import "./dash.css";
import "./developer.css";
import "./astryx-theme.css";
import "./density.css"; // last: the one place that owns page rhythm (spacing) for every board template
import Analytics from "@/components/Analytics";
import ChartTips from "@/components/ChartTips";
import ConsentBar from "@/components/ConsentBar";
import SiteHeader from "@/components/SiteHeader";
import { chrome } from "@/lib/boards/common";
import { dataPublic } from "@/lib/mode";
import { CONSENT_INIT_JS } from "@/lib/consent";
import { siteUrl } from "@/lib/seo";

// Fonts ship inside the build from pinned npm packages (@fontsource): no request to a font host, at build or at run time.
// font-display optional + preload: fonts that arrive in time are used, a slow one is skipped for this load (no swap, no
// CLS). Weight 500 resolves to 400.
const sans = localFont({
  src: [
    { path: "../node_modules/@fontsource/inter/files/inter-latin-400-normal.woff2", weight: "400", style: "normal" },
    { path: "../node_modules/@fontsource/inter/files/inter-latin-600-normal.woff2", weight: "600", style: "normal" },
    { path: "../node_modules/@fontsource/inter/files/inter-latin-700-normal.woff2", weight: "700", style: "normal" },
  ],
  variable: "--font-sans",
  preload: false, // no font bytes on the critical path of the first view; used from the next page on
  display: "optional", // never swaps: a late font is skipped for this load, so no layout shift and LCP is the first paint
  adjustFontFallback: "Arial", // metric-matched fallback keeps the first paint close to the final look
});
const serif = localFont({
  src: [
    { path: "../node_modules/@fontsource/space-grotesk/files/space-grotesk-latin-600-normal.woff2", weight: "600", style: "normal" },
    { path: "../node_modules/@fontsource/space-grotesk/files/space-grotesk-latin-700-normal.woff2", weight: "700", style: "normal" },
  ],
  variable: "--font-serif",  // headings: Space Grotesk (the variable keeps its old name so every heading rule follows)
  preload: false, // superseded by the Astryx face below (Space Grotesk is no longer used for display); was preload: true, headings only (CLS 0.16 on a late heading font, 2026-11-26)
  display: "optional",
  adjustFontFallback: "Arial",
});

// Astryx's face (Figtree), self-hosted from the pinned theme package, loaded the same way as the faces above so the Astryx theme costs no
// font bytes on the critical path: "optional" never swaps (no CLS), the two heading weights (~23 KB) are preloaded because the LCP element is
// usually a heading, the two body weights are not. astryx-theme.css points --font-family-body / --font-family-heading at these.
const figtreeHead = localFont({
  src: [{ path: "../node_modules/@astryxdesign/theme-neutral/fonts/figtree-latin-600-normal.woff2", weight: "600", style: "normal" }, { path: "../node_modules/@astryxdesign/theme-neutral/fonts/figtree-latin-700-normal.woff2", weight: "700", style: "normal" }],
  variable: "--font-figtree-head", preload: true, display: "optional", adjustFontFallback: "Arial",
});
const figtreeBody = localFont({
  src: [{ path: "../node_modules/@astryxdesign/theme-neutral/fonts/figtree-latin-400-normal.woff2", weight: "400", style: "normal" }, { path: "../node_modules/@astryxdesign/theme-neutral/fonts/figtree-latin-500-normal.woff2", weight: "500", style: "normal" }],
  variable: "--font-figtree", preload: false, display: "optional", adjustFontFallback: "Arial",
});

export const metadata: Metadata = {
  metadataBase: new URL(siteUrl()),
  title: { default: "Growth Atlas", template: "%s | Growth Atlas" },
  applicationName: "Growth Atlas",
  openGraph: { siteName: "Growth Atlas", type: "website", locale: "en_IN" },
  description: "Housing market evidence for India: registered-transaction indices and RERA project counts, with the source and date beside every number.",
};
// Pages read live data from the API: never prerender at build time (the API is not reachable then).
export const dynamic = "force-dynamic";
export const viewport: Viewport = { width: "device-width", initialScale: 1 };

// Light (JobLens look) is the deliberate default for every new visitor, whatever the OS preference; only an explicit saved
// choice (the theme toggle) changes it. The server already renders data-theme="light", so there is no flash.
// ERR-017 diagnosis: which tag.attribute pairs were changed by something other than React before hydration (names only; sent with a js_error, nothing else)
const MUTATION_LOG = `(function(w,d){var m=w.__mut=[];try{new MutationObserver(function(rs){for(var i=0;i<rs.length;i++){var r=rs[i];if(r.type!=='attributes'&&r.type!=='characterData')continue;var n=r.target.nodeType===3?r.target.parentNode:r.target;var k=((n&&n.nodeName)||'?').toLowerCase()+'.'+(r.attributeName||'text');if(m.indexOf(k)<0&&m.length<8)m.push(k)}}).observe(d,{subtree:true,attributes:true,characterData:true})}catch(e){}})(window,document);`;
const THEME_INIT = `var t='light';try{var s=localStorage.getItem('ra-theme');if(s==='dark'||s==='light')t=s}catch(e){}document.documentElement.dataset.theme=t;`;
// Phone nav is one scrolling row with a faded edge: a link focused by keyboard is scrolled fully clear of the fade
// (browsers skip focus-scrolling for a partly visible element, so scroll-margin alone never applies).
// A link to a <details> (e.g. 'Jump to the full table') opens it: browsers other than Chromium only scroll to a closed one.
const OPEN_TARGET = `document.documentElement.setAttribute('data-js','');(function(){function o(){var h=location.hash.slice(1),e=h&&document.getElementById(h);var p=e&&e.closest&&e.closest('[data-panel]'),r=p&&document.getElementById(p.getAttribute('data-radio'));if(r&&!r.checked){r.checked=true;e.scrollIntoView()}if(e&&e.tagName==='DETAILS'){e.open=true;var s=e.querySelector('summary');if(s)s.focus()}}addEventListener('hashchange',o);document.addEventListener('DOMContentLoaded',o);document.addEventListener('click',function(e){var a=e.target.closest&&e.target.closest('a[href^="#"]');if(a)setTimeout(o,0)})})();`;
const NAV_FOCUS = `document.addEventListener('focusin',function(e){var a=e.target;if(a&&a.closest&&a.closest('.tpl-board header nav,.site-hdr nav'))a.scrollIntoView({block:'nearest',inline:'nearest'})});`;


export default function RootLayout({ children }: { children: React.ReactNode }) {
  const preview = !dataPublic();
  const hdr = chrome();
  return (
    <html lang="en" data-astryx-theme="neutral" className={`${sans.variable} ${serif.variable} ${figtreeBody.variable} ${figtreeHead.variable}`} suppressHydrationWarning>
      <head>
        {/* only the Latin subset (35 KB) is preloaded; Latin-ext loads on demand; a metric-matched fallback covers late arrival */}
        <link rel="preload" href="/fonts/hanken-grotesk-latin.woff2" as="font" type="font/woff2" crossOrigin="" />
        <script dangerouslySetInnerHTML={{ __html: MUTATION_LOG + THEME_INIT + NAV_FOCUS + OPEN_TARGET + CONSENT_INIT_JS }} />
      </head>
      <body>
        <ThemeKeeper />
        <NavOverflowCue />
        <a className="skip" href="#main">Skip to content</a>
        {/* early in the body (it is position:fixed, so layout is unchanged): the bar is the largest text on a phone, and drawn after the whole page streamed it became the LCP element at 2.1-3.2 s on Slow 4G */}
        <ConsentBar />
        <SiteHeader links={hdr.links} nav={hdr.nav} pill={hdr.pill} />
        <main id="main" tabIndex={-1}>
          <div className="wrap">{children}</div>
        </main>
        <footer className="chrome chrome-f">
          <div className="w">
            <div className="row"><span><b style={{ color: "#fff" }}>Growth Atlas</b> · growthatlas.in{preview ? " · preview" : ""}</span><span>Asking prices, registered indices and lender valuations are never mixed.</span></div>
            <nav className="legal" aria-label="About the data"><Link href="/data-credits">Data credits</Link><Link href="/housing-finance">Housing finance</Link><Link href="/how-we-calculate">How we build a range</Link><Link href="/privacy">Privacy notice</Link><Link href="/terms">Terms</Link><Link href="/account">Account</Link><Link href="/cookies">Cookie list</Link><button type="button" className="btnlink" data-consent-open>Privacy choices</button>
              <p>Sources: RBI DBIE house price index, NHB RESIDEX, GujRERA register export. Project counts are not units. Asking prices are not sale prices. Map data © <a href="https://www.openstreetmap.org/copyright">OpenStreetMap contributors</a> (ODbL).</p>
            </nav>
          </div>
        </footer>
        <ChartTips />
        <Analytics />
      </body>
    </html>
  );
}
