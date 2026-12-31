/* Delhi civic reference for the Delhi city page and Delhi area pages: ward population ranking (2022 State Election Commission delimitation), the
   colony -> ward -> assembly constituency chain for an area whose name matches a colony (exact or folded only), and metro stations by line with
   opening years. Reference context, not a price. The station list has no coordinates and none are shown. A panel without data is not drawn. */
import { C, HBars, Panel } from "@/components/atlas/dash/charts";
import { Group } from "@/components/atlas/dash/group";
import { getDelhiCivic, getDelhiColonies } from "@/lib/api";
import { byLine, hierarchy, rankWards } from "@/lib/delhi-civic";
import { inr } from "@/lib/format";

const LINE_COLOR: Record<string, string> = { Yellow: C.amber, Red: C.coral, Blue: C.indigo, Green: C.deep, Pink: C.coral, Violet: C.indigo, Magenta: C.coral, Grey: C.slate };

export default async function DelhiCivicBlock({ state, city, areaName }: { state: string; city: string; areaName?: string }) {
  const [civic, cols] = await Promise.all([
    getDelhiCivic(state, city).catch(() => null),
    areaName ? getDelhiColonies(state, city, areaName).catch(() => null) : Promise.resolve(null),
  ]);
  if (!civic) return null;
  const src = `${civic.source}. Population is the 2022 delimitation count, not a census.`;
  const top = rankWards(civic.wards, 15);
  const lines = byLine(civic.stations);
  const chain = cols ? hierarchy(cols.colonies) : [];
  const mine = new Set(chain.map((h) => h.wardNo));
  const acs = new Set(civic.wards.map((w) => w.ac_no)).size;
  return (
    <Group id="delhi-civic" label="delhi-civic-h" eyebrow="Civic reference" title={areaName ? `${areaName}: wards and metro in Delhi` : "Delhi wards and metro"}>
      {chain.length ? (
        <Panel id="dc-chain" title={`${areaName} in the MCD delimitation`} span={2} source={`${cols!.source}. Colonies are matched to the area by name (exact or spelling-folded only); population is the colony's 2022 delimitation count.`}
          takeaway={<>{cols!.matched === 1 ? "A colony" : `${cols!.matched} colonies`} named like {areaName} sit{cols!.matched === 1 ? "s" : ""} in <b>{chain.map((h) => `ward ${h.wardNo} ${h.ward}`).join(", ")}</b>, assembly constituency <b>{[...new Set(chain.map((h) => h.ac))].join(", ")}</b>.</>}>
          <ul className="dc-chain" aria-label={`Colonies matching ${areaName}, by ward and assembly constituency`}>
            {chain.map((h) => (
              <li key={h.wardNo}>
                <b>{h.ac}</b> assembly constituency, ward {h.wardNo} {h.ward}:{" "}
                {h.colonies.map((c) => `${c.locality}${c.total_population != null ? ` (${inr(c.total_population)} people)` : ""}`).join("; ")}
              </li>
            ))}
          </ul>
        </Panel>
      ) : null}
      {top.length ? (
        <Panel id="dc-wards" title="Most populous municipal wards" span={chain.length ? 1 : 2} source={src}
          takeaway={<><b>{top[0].ward_name}</b> is the largest of {civic.wards.length} wards with <b>{inr(top[0].total_population)}</b> people; the wards sit in {acs} assembly constituencies.{mine.size ? " The ward of this area is highlighted." : ""}</>}>
          <HBars label="Ward population, 2022 delimitation, largest wards" color={C.teal}
            rows={top.map((w) => ({ label: w.ward_name, v: w.total_population, text: inr(w.total_population), sub: `${w.ac_name} constituency${w.sc_population != null ? `, ${inr(w.sc_population)} Scheduled Caste` : ""}`, color: mine.has(w.ward_no) ? C.coral : undefined }))} />
        </Panel>
      ) : null}
      {lines.length ? (
        <Panel id="dc-metro" title="Metro stations by line" source="Delhi Metro Rail Corporation public station list: opening year and layout as listed; no station coordinates are published here."
          takeaway={<>The network lists <b>{civic.stations.length}</b> stations on {lines.length} lines; <b>{lines[0].line}</b> has the most ({lines[0].stations}){lines[0].first != null ? `, opened ${lines[0].first}${lines[0].last !== lines[0].first ? ` to ${lines[0].last}` : ""}` : ""}.</>}>
          <HBars label="Metro stations per line" color={C.indigo}
            rows={lines.map((l) => ({ label: `${l.line} line`, v: l.stations, text: String(l.stations), color: LINE_COLOR[l.line], sub: [l.first != null ? `opened ${l.first}${l.last !== l.first ? ` to ${l.last}` : ""}` : "", l.underground ? `${l.underground} underground` : ""].filter(Boolean).join(", ") || undefined }))} />
        </Panel>
      ) : null}
    </Group>
  );
}
