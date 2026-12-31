import NavOverflowCue from "@/components/NavOverflowCue";
import ThemeKeeper from "@/components/ThemeKeeper";
import type { Metadata, Viewport } from "next";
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
import "./density.css";
import "./design-system.css"; // last: unified GrowthAtlas editorial tokens, typography, and shared chrome
import Analytics from "@/components/Analytics";
import ChartTips from "@/components/ChartTips";
import ConsentBar from "@/components/ConsentBar";
import SiteFooter from "@/components/SiteFooter";
import SiteHeader from "@/components/SiteHeader";
import { chrome } from "@/lib/boards/common";
import { dataPublic } from "@/lib/mode";
import { CONSENT_INIT_JS } from "@/lib/consent";
import { siteUrl } from "@/lib/seo";

// Fonts ship inside the build from pinned npm packages (@fontsource): no request to a font host, at build or at run time.
// IBM Plex Sans for body, UI, and tabular numeric data; Source Serif 4 for editorial headings.
const sans = localFont({
  src: [
    { path: "../node_modules/@fontsource/ibm-plex-sans/files/ibm-plex-sans-latin-400-normal.woff2", weight: "400", style: "normal" },
    { path: "../node_modules/@fontsource/ibm-plex-sans/files/ibm-plex-sans-latin-500-normal.woff2", weight: "500", style: "normal" },
    { path: "../node_modules/@fontsource/ibm-plex-sans/files/ibm-plex-sans-latin-600-normal.woff2", weight: "600", style: "normal" },
    { path: "../node_modules/@fontsource/ibm-plex-sans/files/ibm-plex-sans-latin-700-normal.woff2", weight: "700", style: "normal" },
  ],
  variable: "--font-sans",
  preload: false,
  display: "optional",
  adjustFontFallback: "Arial",
});
const serif = localFont({
  src: [
    { path: "../node_modules/@fontsource/source-serif-4/files/source-serif-4-latin-500-normal.woff2", weight: "500", style: "normal" },
    { path: "../node_modules/@fontsource/source-serif-4/files/source-serif-4-latin-600-normal.woff2", weight: "600", style: "normal" },
    { path: "../node_modules/@fontsource/source-serif-4/files/source-serif-4-latin-700-normal.woff2", weight: "700", style: "normal" },
  ],
  variable: "--font-serif",
  preload: true,
  display: "optional",
  adjustFontFallback: "Times New Roman",
});

// Astryx's face (Figtree), self-hosted from the pinned theme package, loaded the same way as the faces above so the Astryx theme costs no
// font bytes on the critical path: "optional" never swaps (no CLS), the two heading weights (~23 KB) are preloaded because the LCP element is
// usually a heading, the two body weights are not. astryx-theme.css points --font-family-body / --font-family-heading at these.
const figtreeHead = localFont({
  src: [{ path: "../node_modules/@astryxdesign/theme-neutral/fonts/figtree-latin-600-normal.woff2", weight: "600", style: "normal" }, { path: "../node_modules/@astryxdesign/theme-neutral/fonts/figtree-latin-700-normal.woff2", weight: "700", style: "normal" }],
  variable: "--font-figtree-head", preload: false, display: "optional", adjustFontFallback: "Arial",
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
        <SiteFooter preview={preview} />
        <ChartTips />
        <Analytics />
      </body>
    </html>
  );
}
