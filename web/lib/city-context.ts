/* Government and market context for a city page (Template 2). Pure: the API serves one fact per indicator x place x period; this only picks,
   orders and divides what the facts hold. A figure that is absent stays absent (never zero), a share is computed only from the two numbers it
   divides, and a growth rate compares like with like (accounts with accounts, never accounts with a budget estimate). */
import type { CityContext, ContextFact } from "@/lib/api";

type Pt = { period: string; value: number; label: string };

const qKey = (p: string) => { const m = /^Q([1-4]) (\d{4})-\d{2}$/.exec(p); return m ? Number(m[2]) * 10 + Number(m[1]) : 0; };
const byPeriod = (a: Pt, b: Pt) => (qKey(a.period) || qKey(b.period) ? qKey(a.period) - qKey(b.period) : a.period.localeCompare(b.period));

const pick = (facts: ContextFact[], indicator: string): ContextFact[] => facts.filter((x) => x.indicator === indicator);
const latest = (facts: ContextFact[], indicator: string): ContextFact | null => {
  const r = pick(facts, indicator).sort((a, b) => a.period.localeCompare(b.period));
  return r.length ? r[r.length - 1] : null;
};
const v = (facts: ContextFact[], indicator: string): number | null => latest(facts, indicator)?.value ?? null;
const share = (part: number | null, whole: number | null) => (part != null && whole != null && whole > 0 ? (part / whole) * 100 : null);
const series = (facts: ContextFact[], indicator: string): Pt[] => pick(facts, indicator).map((x) => ({ period: x.period, value: x.value, label: x.label })).sort(byPeriod);
const src = (facts: ContextFact[], ...ind: string[]) => [...new Set(ind.flatMap((i) => pick(facts, i).map((x) => x.source)))].join("; ");

export function contextBlocks(ctx: CityContext) {
  const c = ctx.city, s = ctx.state;
  const metroKm = v(c, "metro_km");
  const metro = metroKm != null ? { km: metroKm, projects: v(c, "metro_projects"), progressPct: v(c, "metro_progress_pct"), period: latest(c, "metro_km")!.period, source: src(c, "metro_km") } : null;

  const scP = v(c, "sc_projects");
  const smart = scP != null ? { projects: scP, completed: v(c, "sc_completed"), costCr: v(c, "sc_cost_cr"), completedCostCr: v(c, "sc_completed_cost_cr"),
    completionPct: share(v(c, "sc_completed"), scP), source: src(c, "sc_projects") } : null;

  const pm = v(c, "pmay_houses_sanctioned");
  const pmay = pm != null ? { sanctioned: pm, completed: v(c, "pmay_houses_completed"), releasedCr: v(c, "pmay_assistance_released_cr"),
    completionPct: share(v(c, "pmay_houses_completed"), pm), bodies: latest(c, "pmay_houses_sanctioned")!.label, source: src(c, "pmay_houses_sanctioned") } : null;

  const hs = series(c, "hpi_index"), rs = series(c, "residex_index");
  const hpi = hs.length || rs.length ? { series: hs, yoy: v(c, "hpi_yoy_pct"), residex: rs, residexYoy: v(c, "residex_yoy_pct"), source: src(c, "hpi_index", "residex_index") } : null;

  const kfInds = ["kf_price_psf", "kf_price_yoy_pct", "kf_sales_h1", "kf_sales_yoy_pct", "kf_quarters_to_sell", "kf_launches_h1"];
  const has = kfInds.some((i) => v(c, i) != null);
  const market = has ? { pricePsf: v(c, "kf_price_psf"), priceYoy: v(c, "kf_price_yoy_pct"), sales: v(c, "kf_sales_h1"), salesYoy: v(c, "kf_sales_yoy_pct"),
    quartersToSell: v(c, "kf_quarters_to_sell"), launches: v(c, "kf_launches_h1"), region: kfInds.map((i) => latest(c, i)?.label).find((l) => l) ?? "", source: src(c, ...kfInds) } : null;

  const ss = series(s, "stamp_duty_revenue").filter((p) => p.value > 0); // a zero year is "not reported", never a bar
  let growth: { pct: number; from: string; to: string; basis: string } | null = null;
  for (const label of [...new Set([...ss].reverse().map((p) => p.label))]) {
    const same = ss.filter((p) => p.label === label);
    if (same.length >= 2 && same[same.length - 2].value > 0) {
      const a = same[same.length - 2], b = same[same.length - 1];
      growth = { pct: (b.value / a.value - 1) * 100, from: a.period, to: b.period, basis: label };
      break;
    }
  }
  const stamp = ss.length ? { series: ss, latest: ss[ss.length - 1], growthPct: growth?.pct ?? null, growth, source: src(s, "stamp_duty_revenue") } : null;

  const ls = series(s, "ihl_outstanding");
  const loans = ls.length ? { series: ls, latest: ls[ls.length - 1], growthPct: ls.length >= 2 && ls[0].value > 0 ? (ls[ls.length - 1].value / ls[0].value - 1) * 100 : null, source: src(s, "ihl_outstanding") } : null;

  // State economy: three yearly state series. Growth compares the two newest periods of the SAME series (Census decades for population, years otherwise).
  const trend = (ind: string) => {
    const r = series(s, ind);
    return r.length ? { series: r, latest: r[r.length - 1], prev: r.length >= 2 ? r[r.length - 2] : null, growthPct: r.length >= 2 && r[r.length - 2].value > 0 ? (r[r.length - 1].value / r[r.length - 2].value - 1) * 100 : null, source: src(s, ind) } : null;
  };
  const urban = trend("urban_population"), nsdp = trend("nsdp_per_capita"), gsva = trend("construction_gsva");
  const economy = urban || nsdp || gsva ? { urban, nsdp, gsva } : null;

  // Gujarat registration (state facts "reg_<measure>:<property type>"): the e-registration dashboard since 1 April 2024.
  const regTypes = [...new Set(s.filter((x) => x.indicator.startsWith("reg_applications:")).map((x) => x.indicator.split(":")[1]))];
  const reg = regTypes.length ? { types: regTypes.map((t) => ({ type: t, received: v(s, `reg_applications:${t}`), processed: v(s, `reg_processed:${t}`), avgHours: v(s, `reg_hours_avg:${t}`), medianHours: v(s, `reg_hours_median:${t}`), feeInr: v(s, `reg_fee_avg:${t}`) }))
    .sort((a, b) => (b.received ?? 0) - (a.received ?? 0)), source: src(s, ...regTypes.map((t) => `reg_applications:${t}`)) } : null;

  // Census 2011 houselisting, households by condition of census house: this district (city facts) and the state, total / rural / urban.
  const hh = (f: ContextFact[], kind: string) => { const t = v(f, `hh_total_${kind}`); return t != null ? { total: t, good: v(f, `hh_good_${kind}`), livable: v(f, `hh_livable_${kind}`), dilapidated: v(f, `hh_dilapidated_${kind}`) } : null; };
  const housing = hh(c, "total") ? { district: { total: hh(c, "total"), rural: hh(c, "rural"), urban: hh(c, "urban") }, state: { total: hh(s, "total"), rural: hh(s, "rural"), urban: hh(s, "urban") }, source: src(c, "hh_total_total") } : null;

  // GIFT City official headline figures: every city-scope fact of the gift dataset, as the source worded it.
  const gift = c.filter((x) => x.dataset === "gift").map((x) => ({ metric: x.indicator, value: x.value, unit: x.unit, asOf: x.period, verification: x.label, source: x.source }));

  // Sub-registrar offices covering this district: offices and the villages each registers.
  const offices = c.filter((x) => x.indicator.startsWith("sro_villages:")).map((x) => ({ office: x.indicator.slice("sro_villages:".length), villages: x.value })).sort((a, b) => b.villages - a.villages);
  const sro = offices.length ? { count: v(c, "sro_offices") ?? offices.length, offices, source: src(c, "sro_offices") } : null;

  // Metro projects approved since 2024 for this city.
  const mk = v(c, "metro_approved_km");
  const metroApproved = mk != null ? { km: mk, costCr: v(c, "metro_approved_cost_cr"), projects: v(c, "metro_approved_projects"), source: src(c, "metro_approved_km") } : null;

  // Population where a source states one for this city; the census year is not stated by that source and the page says so.
  const popF = latest(c, "population");
  const population = popF ? { value: popF.value, kind: popF.label, period: popF.period, source: popF.source } : null;

  // The state audit's findings on stamp duty and registration (2015-16): categories with cases and amount, and the chapter's own total.
  const auditCats = [...new Set(s.filter((x) => x.indicator.startsWith("audit_crore:")).map((x) => x.indicator.slice("audit_crore:".length)))];
  const audit = auditCats.length ? { rows: auditCats.filter((k) => k !== "Total").map((k) => ({ category: k, crore: v(s, `audit_crore:${k}`)!, cases: v(s, `audit_cases:${k}`) })).sort((a, b) => b.crore - a.crore),
    totalCrore: v(s, "audit_crore:Total"), totalCases: v(s, "audit_cases:Total"), source: src(s, ...auditCats.map((k) => `audit_crore:${k}`)) } : null;

  // The operating metro network as an encyclopedia article states it (length and stations).
  const nk = v(c, "metro_network_km");
  const metroNetwork = nk != null ? { km: nk, stations: v(c, "metro_stations"), source: src(c, "metro_network_km") } : null;

  return { metro, smart, pmay, hpi, market, stamp, loans, economy, reg, housing, gift, sro, metroApproved, population, audit, metroNetwork };
}
