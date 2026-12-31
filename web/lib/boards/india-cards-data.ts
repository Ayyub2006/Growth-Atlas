/** Server data for the India index cards: the RBI city series (18 x 17 quarters) and the NHB latest city figures. */
import { getCities, getIndexSeries } from "@/lib/api";
import { dmy, slugify } from "@/lib/format";
import cpiSnapshot from "@/lib/data/cpi-all-india-2012.json";
import { cpiQuarterly, disagreement, rankYoy } from "./india-cards";

export type IndiaCardsData = Awaited<ReturnType<typeof indiaCardsData>>;

export async function indiaCardsData() {
  const [rbi, nhb, india, cpiDoc] = await Promise.all([getCities("rbi_hpi"), getCities("nhb_residex"), getIndexSeries("rbi_hpi", "country"),
    Promise.resolve(cpiSnapshot as { fetched: string; points: { year: number; month: number; index: number }[] })]);
  const hpi = (india?.points ?? []).filter((p) => p.as_of).map((p) => ({ period: p.period, as_of: p.as_of as string, value: p.value }));
  const cpiQ = cpiDoc ? cpiQuarterly(cpiDoc.points) : [];
  const yoy = (s: { as_of: string; value: number }[], asOf: string) => { const i = s.findIndex((p) => p.as_of === asOf), j = s.findIndex((p) => p.as_of === `${Number(asOf.slice(0, 4)) - 1}${asOf.slice(4)}`); return i >= 0 && j >= 0 ? (s[i].value / s[j].value - 1) * 100 : null; };
  const lastCommon = [...hpi].reverse().find((h) => cpiQ.some((c) => c.as_of === h.as_of));
  const hy = lastCommon ? yoy(hpi, lastCommon.as_of) : null, cy = lastCommon ? yoy(cpiQ, lastCommon.as_of) : null;
  const inflation = { hpi, cpi: cpiQ, real: lastCommon && hy != null && cy != null ? { period: lastCommon.period, hpiYoy: hy, cpiYoy: cy } : null, cpiFetched: cpiDoc?.fetched ?? "" };
  const rc = rbi?.cities ?? [], nc = nhb?.cities ?? [];
  const seriesList = await Promise.all(rc.map(async (c) => [c.city, ((await getIndexSeries("rbi_hpi", "city", c.city))?.points ?? []).filter((p) => p.as_of).map((p) => ({ period: p.period, as_of: p.as_of as string, value: p.value, yoy_pct: p.yoy_pct ?? null }))] as const));
  const series = Object.fromEntries(seriesList.filter(([, p]) => p.length));
  const hrefs = Object.fromEntries([...rc, ...nc].filter((c) => c.state).map((c) => [c.city, `/${slugify(c.state!)}/${slugify(c.city)}`]));
  const dis = disagreement(series, nc.filter((c) => c.as_of).map((c) => ({ city: c.city, as_of: c.as_of as string, yoy_pct: c.yoy_pct ?? null })));
  const vals = dis.flatMap((r) => [r.rbi, r.nhb]);
  const first = Object.values(series)[0] ?? [];
  return {
    rbiRank: rankYoy(rc.map((c) => ({ city: c.city, yoy_pct: c.yoy_pct ?? null }))), nhbRank: rankYoy(nc.map((c) => ({ city: c.city, yoy_pct: c.yoy_pct ?? null }))),
    rbiPeriod: rc[0]?.period ?? "", nhbPeriod: nc[0]?.period ?? "", base: rc[0]?.base ?? "2022-23",
    spark: Object.entries(series).sort(([a], [b]) => a.localeCompare(b)).map(([city, p]) => ({ city, values: p.map((x) => x.value), yoy: p.at(-1)?.yoy_pct ?? null, last: p.at(-1)?.period ?? "", points: p.length })),
    sparkFrom: first[0]?.period ?? "", sparkTo: first.at(-1)?.period ?? "",
    inflation, series, hrefs, disagree: dis, disagreeAsOf: dis[0] ? dmy(dis[0].asOf) : "–",
    dotMin: Math.floor(Math.min(0, ...vals)), dotMax: Math.ceil(Math.max(1, ...vals)),
  };
}
