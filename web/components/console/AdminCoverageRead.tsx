"use client";
import { useState, type FormEvent } from "react";
import { ist } from "@/lib/console-types";
import StepUp from "./StepUp";
import { Failed, Loading, Table, num, useRead } from "./AdminReadKit";

interface Data {
  city: string; cities: string[]; computed_at: string | null;
  rows: { ptype: string; area_basis: string; localities_known: number; localities_with_data: number; range: number; coming_soon: number; updating: number; share_range_or_better: number; gate_passed: boolean }[];
  qa: { projects: number; matched: number; unmatched_address: number; ambiguous_address: number; no_address: number } | null;
  export: { rows_in_export: number; site_reported: number | null; as_of: string | null } | null;
}

/** Coverage per property type and area basis for one city, from the last public refresh. */
function Body() {
  const [city, setCity] = useState("Ahmedabad");
  const { data, err, status } = useRead<Data>(`/admin/coverage?city=${encodeURIComponent(city)}`);
  const cities = data?.cities ?? [];
  const pick = (e: FormEvent<HTMLFormElement>) => { e.preventDefault(); setCity(String(new FormData(e.currentTarget).get("city") ?? "Ahmedabad")); };
  return (
    <>
      <h1>Coverage report{data ? `: ${data.city}` : ""}</h1>
      <form className="card" onSubmit={pick} style={{ maxWidth: 480 }}>
        <div className="field"><label htmlFor="cv-city">City</label>
          <select id="cv-city" name="city" defaultValue={city}>{(cities.length ? cities : [city]).map((c) => <option key={c}>{c}</option>)}</select></div>
        <button className="btn">Show</button>
      </form>
      <p className="sub">Each row is one property type on one area basis; types and bases are never mixed. &quot;unknown&quot; is the bucket for prices whose source states no area basis: it gets its own indicative range and is never pooled with a verified basis. Atlas publishes ranges only. The launch gate needs at least 40% of known localities at a range.{data?.computed_at ? ` Figures as of the last public refresh, ${ist(data.computed_at)}.` : ""}</p>
      {err ? <Failed text={status === 404 ? "No such city." : err} /> : !data ? <Loading /> : (
        <>
          <Table label="Coverage" head={["Type", "Area basis", "Localities known", "With data", "Range", "Coming soon", "Updating", "Share at range+", "Gate"]}>
            {data.rows.map((r) => (
              <tr key={`${r.ptype}/${r.area_basis}`}>
                <th scope="row">{r.ptype}</th><td>{r.area_basis === "unknown" ? "unknown (basis not specified)" : r.area_basis}</td>
                <td>{num(r.localities_known)}</td><td>{num(r.localities_with_data)}</td><td>{num(r.range)}</td><td>{num(r.coming_soon)}</td><td>{num(r.updating)}</td>
                <td>{(r.share_range_or_better * 100).toFixed(1)}%</td><td>{r.gate_passed ? "passed" : "not passed"}</td>
              </tr>
            ))}
          </Table>
          {data.qa ? (
            <>
              <h2 style={{ fontSize: "1.125rem" }}>Address matching (GujRERA projects in this city&apos;s district)</h2>
              <Table label="Address matching" head={["Projects", "Matched to one locality", "Address names no locality", "Ambiguous address", "No address"]}>
                <tr><td>{num(data.qa.projects)}</td><td>{num(data.qa.matched)}</td><td>{num(data.qa.unmatched_address)}</td><td>{num(data.qa.ambiguous_address)}</td><td>{num(data.qa.no_address)}</td></tr>
              </Table>
            </>
          ) : null}
          {data.export ? <p>GujRERA export: {num(data.export.rows_in_export)} rows of {data.export.site_reported == null ? "?" : num(data.export.site_reported)} the site reported, as of {data.export.as_of ?? "unknown"}. A district with no rows is unknown, not zero.</p> : null}
        </>
      )}
    </>
  );
}
export default function AdminCoverageRead() { return <StepUp><Body /></StepUp>; }
