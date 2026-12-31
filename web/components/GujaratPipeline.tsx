import { inr } from "@/lib/format";
import RankList from "./RankList";
import type { DistrictRowUi } from "./GujaratExplorer";

export const NO_RECORDS = "no records in this export (coverage unknown)";

/** The default side card (future declared completion by district). Pure markup, so the page renders it as server HTML. */
export default function GujaratPipeline({ districts, absent, hasDistrictData }: { districts: DistrictRowUi[]; absent: string[]; hasDistrictData: boolean }) {
  const ranked = [...districts].filter((d) => d.future !== null).sort((a, b) => (b.future ?? 0) - (a.future ?? 0));
  return (
    <>
      <h2>Future declared completion, by district</h2>
      <p className="sub">Projects whose GujRERA declared completion date is on or after the export month. A declared date does not show that a project is under construction. These are project counts, not units.</p>
      {hasDistrictData
        ? <RankList items={ranked.map((d) => ({ name: d.name, v: d.future ?? 0, note: d.total === null ? "" : `of ${inr(d.total)} registered` }))} unit="projects" fmt={(v) => inr(v)} />
        : <div className="empty">District counts are not published yet, so every district shows as {NO_RECORDS}.</div>}
      {absent.length > 0 && (
        <details className="alt" open={!hasDistrictData}>
          <summary>{absent.length} districts: {NO_RECORDS}</summary>
          <p className="sub">An incomplete export never proves zero. These districts are hatched, not coloured: {absent.join(", ")}.</p>
        </details>
      )}
    </>
  );
}
