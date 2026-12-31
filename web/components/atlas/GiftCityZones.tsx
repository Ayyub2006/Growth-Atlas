/* GIFT City overview (Nash 2026-11-27: "I still don't see data"). GIFT City has no listings yet, so the price board was all
   "No range yet" while the register data was hidden. This card leads with what IS known: GujRERA projects by GIFT zone.
   Zones are categorical (GIFTCL names two: DTA and SEZ-IFSC); "zone not stated" is a separate bucket, never a third zone.
   No zone geometry or point is drawn until checked coordinates and a licence are recorded. */
import { getCityLocalities } from "@/lib/api";
import { dmy, inr } from "@/lib/format";

const GIFTCL = "https://giftgujarat.in/about-us/who-we-are";
const MASTERPLAN = "https://api.giftgujarat.in/public/tool-guiedes-for-setting/GiftCityBrochure.pdf";
const ZONES: { name: string; label: string; note: string }[] = [
  { name: "GIFT City DTA", label: "Domestic Tariff Area (DTA)", note: "One of the two zones GIFT City Co. names." },
  { name: "GIFT City SEZ-IFSC", label: "SEZ-IFSC", note: "One of the two zones GIFT City Co. names." },
  { name: "GIFT City (zone not stated)", label: "Zone not stated", note: "The project's register address says GIFT City without naming a zone. A bucket, not a third zone." },
];

type ZoneRow = { name: string; url: string; supply: { projects: { value: number | null; as_of?: string | null }; projects_future_completion?: { value: number | null } } };

/** zones: the page's already-fetched zone data (shared, so both agree); complete=false means a source failed (unavailable,
 *  never zero). Without props it fetches the city list itself and treats a failure the same way. */
export default async function GiftCityZones({ zones, complete }: { zones?: ZoneRow[]; complete?: boolean } = {}) {
  const fetched = zones ? null : await getCityLocalities("gift-city").catch(() => null);
  const ls: ZoneRow[] = zones ?? (fetched?.localities as ZoneRow[] | undefined) ?? [];
  const ok = zones ? complete !== false : fetched !== null;
  const asOf = ls.map((l) => l.supply.projects.as_of).filter(Boolean).sort().pop() ?? null;
  const total = ls.reduce((a, l) => a + (l.supply.projects.value ?? 0), 0);
  return (
    <div className="b-c" data-gift-zones="" style={{ flex: "1 1 470px", minWidth: 0 }}>
      <h2 className="b-h" style={{ fontSize: "22px", fontWeight: 600, margin: 0 }}>GIFT City projects by zone</h2>
      <p className="b-src" style={{ margin: 0 }}>{ok ? `${inr(total)} projects registered with GujRERA and placed in GIFT City${asOf ? `, as of ${dmy(asOf)}` : ""}.` : "GujRERA project counts are temporarily unavailable."} Growth Atlas has no own listing-derived price range here yet; the source indicators on this page are separate sources.</p>
      <ul style={{ margin: 0, padding: 0, listStyle: "none", display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(180px, 1fr))", gap: "10px" }}>
        {ZONES.map((z) => {
          const l = ls.find((x) => x.name === z.name);
          const n = ok ? (l?.supply.projects.value ?? null) : null;
          const fut = ok ? (l?.supply.projects_future_completion?.value ?? null) : null; // all counts unavailable together
          return (
            <li key={z.name} data-gift-zone={z.label} style={{ border: "1px solid var(--k-border-3A5270)", borderRadius: "12px", padding: "12px", display: "grid", gap: "4px", ...(z.name.includes("not stated") ? { borderStyle: "dashed" } : {}) }}>
              {l ? <a href={l.url} style={{ color: "inherit", fontWeight: 700, textDecoration: "underline", display: "inline-block", minHeight: "24px" }}>{z.label}</a> : <b>{z.label}</b>}
              <span className="b-h" style={{ fontSize: "28px", fontVariantNumeric: "tabular-nums" }}>{n == null ? "–" : inr(n)}</span>
              <span style={{ fontSize: "13px" }}>registered projects{fut != null ? ` · ${inr(fut)} with a declared completion date still ahead` : ""}</span>
              <span className="b-src" style={{ margin: 0 }}>{z.note}</span>
            </li>
          );
        })}
      </ul>
      <p className="b-src" style={{ margin: 0 }}>Zones: <a href={GIFTCL} rel="noopener noreferrer" style={{ color: "inherit", textDecoration: "underline", display: "inline-block", minHeight: "24px" }}>GIFT City Co. (who we are)</a>; layout context: <a href={MASTERPLAN} rel="noopener noreferrer" style={{ color: "inherit", textDecoration: "underline", display: "inline-block", minHeight: "24px" }}>official brochure and masterplan (PDF)</a>. Projects are placed by their GujRERA address, or by a cited GIFT City source where the address names no zone. No zone map is drawn until checked boundaries exist.</p>
    </div>
  );
}
