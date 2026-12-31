import type { Metadata } from "next";
import LegalDraft from "@/components/LegalDraft";
import { CONSENT_KEY } from "@/lib/consent";
import { VID_KEY } from "@/lib/analytics";

export const metadata: Metadata = { title: "Cookie list", robots: { index: false, follow: true } };

const ROWS = [
  ["ra-theme", "Browser storage", "Remembers light or dark theme.", "Until you clear it", "Always, no consent needed", "In use"],
  [CONSENT_KEY, "Browser storage", "Remembers your privacy choice and the notice version.", "12 months", "Always, no consent needed", "In use"],
  ["ra-sid", "Session storage", "A random id for this tab only, so an ad is not shown too often and a view is counted once. Never saved, never linked to you.", "Until you close the tab", "Always, no consent needed", "In use"],
  [VID_KEY, "Browser storage", "A random visitor id that counts repeat visits per day, week and month and is used for ad matching. Never a cookie. Reject or withdraw deletes it at once, with the records kept under it.", "Expires 13 months after it is created; if you do not return by then it is deleted on your next visit (records are kept 13 months)", "Only after you allow it", "In use"],
] as const;

export default function Cookies() {
  return (
    <LegalDraft title="Cookie list">
      <p>No cookie is set before you choose. Today the site sets no cookies at all, only the browser-storage entries below.</p>
      <div className="tablewrap" tabIndex={0} role="region" aria-label="Cookies and browser storage (scrolls sideways on a small screen)">
        <table>
          <caption className="hide-sr">Cookies and browser storage used by Growth Atlas</caption>
          <thead><tr><th scope="col">Name</th><th scope="col">Type</th><th scope="col">Purpose</th><th scope="col">Lasts</th><th scope="col">When</th><th scope="col">Status</th></tr></thead>
          <tbody>{ROWS.map((r) => <tr key={r[0]}><th scope="row">{r[0]}</th>{r.slice(1).map((c, i) => <td key={i}>{c}</td>)}</tr>)}</tbody>
        </table>
      </div>
    </LegalDraft>
  );
}
