import Link from "next/link";
import { STATUS_COLOR, segmentWidth, type Pipeline } from "@/lib/gujrera-pipeline";
import { dmy, inr } from "@/lib/format";

/** "Project pipeline": the GujRERA register's RECORDED registration status for the whole district, declared units, and one labelled date comparison.
    District-wide (not city limits), an enrichment next to the full register (4 districts at first, every district with projects after the 2026-11-30 full export); never a delay or delivery forecast. */
export default function CityProjectPipeline({ p, city }: { p: Pipeline; city: string }) {
  const range = p.asOfMin === p.asOf ? dmy(p.asOf) : `${dmy(p.asOfMin)} to ${dmy(p.asOf)}`;
  const jsonHref = `/api/v1/datasets/gujrera_pipeline_summary?district=${encodeURIComponent(p.district)}`;
  return (
    <section id="project-pipeline" style={{ padding: "0 0 40px" }} aria-labelledby="project-pipeline-h" data-project-pipeline="">
      <div className="b-w">
        <div className="b-c" style={{ display: "grid", gap: "12px" }}>
          <h2 id="project-pipeline-h" className="b-h" style={{ fontSize: "22px", fontWeight: 600, margin: 0 }}>Project pipeline in {p.district} district</h2>
          <p className="b-src" style={{ margin: 0 }}>GujRERA register, the whole {p.district} district (not only {city}). Registered projects by the register&apos;s recorded status, observed {range}.</p>
          <div role="img" aria-label={`Registration status of ${inr(p.total)} projects: ${p.statuses.map((s) => `${s.label} ${inr(s.projects)}`).join(", ")}`} style={{ display: "flex", height: "14px", borderRadius: "7px", overflow: "hidden", background: "var(--k-bg-1A2B42)" }}>
            {p.statuses.map((s) => <span key={s.status} data-tip={`${s.label}: ${inr(s.projects)} projects (${s.pct.toFixed(1)}%)`} style={{ width: segmentWidth(s.pct), background: STATUS_COLOR[s.status] ?? STATUS_COLOR.other }} />)}
          </div>
          <ul style={{ listStyle: "none", margin: 0, padding: 0, display: "grid", gap: "4px", fontSize: "14px" }}>
            {p.statuses.map((s) => <li key={s.status} data-pipeline-status={s.status} style={{ display: "flex", alignItems: "center", gap: "8px" }}><span aria-hidden="true" data-swatch={s.status} style={{ width: "12px", height: "12px", borderRadius: "3px", flex: "none", background: STATUS_COLOR[s.status] ?? STATUS_COLOR.other }} /><span><b>{inr(s.projects)}</b> {s.label.toLowerCase()} <span className="b-src">({s.pct.toFixed(1)}%)</span></span></li>)}
          </ul>
          <p style={{ margin: 0, fontSize: "14px" }} data-completion-passed="">
            <b>{inr(p.completionPassed)}</b> of {inr(p.total)} projects have a declared completion date that has passed while the recorded status is not &ldquo;completed&rdquo;. <span className="b-src">Two register fields compared: not verified late delivery and not a forecast; the register may simply not have been updated.</span>
          </p>
          <p style={{ margin: 0, fontSize: "14px" }} data-pipeline-units="">
            Units declared in the register&apos;s unit inventory ({inr(p.withUnits)} of {inr(p.total)} projects have one): <b>{inr(p.units.residential)}</b> residential, <b>{inr(p.units.commercial)}</b> commercial, <b>{inr(p.units.other)}</b> other. <span className="b-src">As filed by promoters; not homes sold or finished.</span>
          </p>
          {p.booking && (
            <div style={{ display: "grid", gap: "6px" }} data-pipeline-booking="">
              <div role="img" aria-label={`Of ${inr(p.booking.booked + p.booking.unbooked)} declared units, ${inr(p.booking.booked)} booked and ${inr(p.booking.unbooked)} unbooked`} style={{ display: "flex", height: "14px", borderRadius: "7px", overflow: "hidden", background: "var(--k-bg-1A2B42)" }}>
                <span data-tip={`Booked: ${inr(p.booking.booked)} units (${p.booking.bookedPct.toFixed(1)}%)`} style={{ width: segmentWidth(p.booking.bookedPct), background: "var(--k-bg-2FC4B5)" }} />
                <span data-tip={`Unbooked: ${inr(p.booking.unbooked)} units (${(100 - p.booking.bookedPct).toFixed(1)}%)`} style={{ width: segmentWidth(100 - p.booking.bookedPct), background: "var(--k-bg-FFC857)" }} />
              </div>
              <p style={{ margin: 0, fontSize: "14px" }}>
                Of <b>{inr(p.booking.booked + p.booking.unbooked)}</b> units in the {inr(p.booking.projects)} projects that report bookings, promoters declare <b>{inr(p.booking.booked)}</b> booked ({p.booking.bookedPct.toFixed(0)}%) and <b>{inr(p.booking.unbooked)}</b> still unbooked. <span className="b-src">As filed on the register: not verified sales. The other {inr(Math.max(0, p.total - p.booking.projects))} projects in the district have no booking figures yet.</span>
              </p>
            </div>
          )}
          <p className="b-src" style={{ margin: 0 }} data-pipeline-scope="">
            This enrichment covers {p.coveredDistricts.length} districts so far ({p.coveredDistricts.join(", ")}); every other district has the full register only, with no status or unit detail yet. It adds to the full register and replaces nothing. Latest available drop for this district: {p.drop}.{" "}
            {/* eslint-disable-next-line @next/next/no-html-link-for-pages -- JSON endpoint, not a page */}
            <Link href="/datasets/gujrera-pipeline">Compare districts</Link> · <a href={jsonHref}>Open the dataset JSON</a> · <Link href="/data-credits">data credits</Link>
          </p>
        </div>
      </div>
    </section>
  );
}
