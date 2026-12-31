/* One builder's page: "AI inspector" for a Gujarat developer (Nash 2026-12-12). Server component, no client JS. Every number comes from lib/developer-profile.ts
   (GujRERA public project pages + register facts); sections with nothing behind them are left out or say so plainly. Contacts never appear here. */
import { Cols, HBars, Panel, RangeBars, Ring, C } from "@/components/atlas/dash/charts";
import { Gantt, PairedCols, StackRows, STATUS_TEXT, Versus } from "@/components/atlas/developer/viz";
import { dmy, inr, money } from "@/lib/format";
import { insightsOf, seriesOf, totalsOf, type Developer, type DevProject, type Market } from "@/lib/developer-profile";

const TYPE: Record<string, string> = { "PARTNERSHIP FIRM": "Partnership firm", COMPANY: "Company", "LIMITED LIABILITY PARTNERSHIP FIRM": "LLP", AOP: "Association of persons", HUF: "HUF", TRUST: "Trust" };
const title = (slug: string) => slug.replace(/-/g, " ").replace(/\b\w/g, (c) => c.toUpperCase());
const cap = (s: string) => s.charAt(0).toUpperCase() + s.slice(1);
const ACRE = 43560;
const land = (sqft: number) => (sqft >= ACRE ? `${(sqft / ACRE).toFixed(sqft >= 10 * ACRE ? 0 : 1)} acres` : `${inr(sqft)} sq ft`);
const pct = (x: number) => `${Math.round(x * 100)}%`;
const RING = [C.teal, C.amber, C.indigo, C.coral, C.slate];

/** A readable axis: the top is rounded up to 1, 2 or 5 times a power of ten, ticks at the quarter points of that top. */
function ticks(max: number): { max: number; ticks: { v: number; text: string }[] } {
  if (max <= 0) return { max: 1, ticks: [{ v: 0, text: "₹0" }] };
  const mag = 10 ** Math.floor(Math.log10(max)), top = ([1, 2, 5, 10].find((m) => m * mag >= max) as number) * mag;
  return { max: top, ticks: [0, 0.5, 1].map((k) => ({ v: top * k, text: k === 0 ? "₹0" : money(top * k) })) };
}

export type ResearchWeb = { website_url: string | null; founded_year: number | null; group_name: string | null; summary: string | null; source_url: string; fetched_at: string };
export type ResearchProject = { project_key: string; project_name: string; city: string | null; status: string; units_total: number | null; units_sold: number | null; units_built: number | null; area_planned_sqft: number | null; area_built_sqft: number | null; area_sold_sqft: number | null; source_url: string; as_of: string };
export type ResearchMention = { source_site: string; url: string; mentioned_on: string; excerpt: string; topic: string | null; polarity: string | null };
export type Research = { web: ResearchWeb | null; projects: ResearchProject[]; mentions: ResearchMention[] } | null;
/** An external link only for a plain http(s) URL: javascript:, data: and anything else never becomes a link. */
const httpUrl = (u: string | null | undefined): string | null => { try { const x = new URL(u ?? ""); return x.protocol === "http:" || x.protocol === "https:" ? (u as string).trim() : null; } catch { return null; } };
const EXT = { rel: "nofollow noopener noreferrer", target: "_blank" } as const;
const RSTATUS: Record<string, string> = { completed: "Completed", ongoing: "Ongoing", planned: "Planned" };

export default function DeveloperProfile({ dev, market, areaHref, asOf, today = new Date(), research = null }: {
  dev: Developer; market: Market; areaHref: (area: string) => string | null; asOf: string; today?: Date; research?: Research;
}) {
  const t = totalsOf(dev, today), s = seriesOf(dev, market, today), ins = insightsOf(dev, market, today);
  const strengths = ins.filter((i) => i.kind === "strength"), weak = ins.filter((i) => i.kind === "weakness");
  const nowFrac = today.getUTCFullYear() + today.getUTCMonth() / 12;
  const src = `GujRERA public project pages and register, snapshot of ${dmy(asOf)}`;
  const bench = market.districtBooked[dev.district];
  const sizeRows = s.bhk.map((r) => ({ label: r.label, v: r.v, text: `${inr(r.v)}${t.bhkSizes[r.label] ? ` · ~${inr(t.bhkSizes[r.label].sqft)} sq ft` : ""}` }));
  const costAxis = ticks(Math.max(0, ...s.price.map((p) => p.hi)));
  const classTotal = s.classes.reduce((a, c) => a + c.v, 0);
  const latestYear = s.byYear.length ? s.byYear[s.byYear.length - 1].year : null;
  const tiles: { k: string; v: string; l: string }[] = [
    { k: "p", v: inr(t.projects), l: `registered ${t.projects === 1 ? "project" : "projects"}${t.firstYear ? `, first started ${t.firstYear}` : ""}` },
    { k: "u", v: t.units ? inr(t.units) : "not known", l: `units declared, on ${dev.coverage.withUnits} of ${t.projects} projects` },
    { k: "b", v: t.bookedShare != null ? pct(t.bookedShare) : "not known", l: t.bookedShare != null ? `of units booked, ${t.invProjects} projects with block inventory` : "booking is shown only where block inventory is filed" },
    { k: "c", v: t.cost > 0 ? money(t.cost) : "not known", l: "declared project cost, projects that state one" },
    { k: "l", v: t.landSqft > 0 ? land(t.landSqft) : "not known", l: "land declared across projects that state it" },
    { k: "a", v: inr(t.areas), l: `${t.areas === 1 ? "area" : "areas"} in ${dev.district}` },
  ];
  const rows = [...dev.projects].sort((a, b) => (b.start ?? 0) - (a.start ?? 0) || a.name.localeCompare(b.name));
  return (
    <div className="dash dev" data-developer-page="">
      <header className="dash-hd">
        <span className="b-e" style={{ color: "var(--k-text-FFC857)", fontSize: "13px", fontWeight: 700 }}>Developer profile · Gujarat · GujRERA register</span>
        <h1 className="b-h">{dev.name}</h1>
        <p className="dev-sub">{TYPE[dev.type] ?? dev.type} · {dev.district} district{t.firstYear ? ` · registering projects since ${t.firstYear}` : ""}</p>
        <p className="b-src" data-dev-coverage="">
          Read from the GujRERA register for {dev.coverage.total} {dev.coverage.total === 1 ? "project" : "projects"}: units on {dev.coverage.withUnits}, declared dates on {dev.coverage.withDates}. Dates are the ones filed, not proof of delivery. Snapshot of {dmy(asOf)}.
        </p>
        <nav className="dev-nav" aria-label="On this page">
          {[["#read", "Inspector read"], ["#portfolio", "Portfolio"], ["#where", "What and where"], ["#booking", "Booking"], ["#time-money", "Time and money"], ["#register", "All projects"], ["#research", "Research"]].map(([h, l]) => <a key={h} href={h}>{l}</a>)}
        </nav>
      </header>

      <ul className="dk-row" aria-label={`${dev.name} headline numbers`}>{tiles.map((x) => <li key={x.k} className="dk"><b>{x.v}</b><span>{x.l}</span></li>)}</ul>

      <h2 className="dg-h" id="read">Inspector read</h2>
      <div className="dg">
        <Panel title="Strengths and weaknesses from the register" span={3} source={`Each line is a rule applied to the figures on this page; thresholds are listed on How we calculate. ${src}.`}
          takeaway={ins.length ? <>{strengths.length} {strengths.length === 1 ? "strength" : "strengths"} and {weak.length} {weak.length === 1 ? "weakness" : "weaknesses"} stand out against Gujarat and {dev.district}.</> : "Nothing stands out against Gujarat or the district on the figures filed so far."}>
          {ins.length ? (
            <div className="dev-sw">
              {([["Strengths", strengths, "dv-good"], ["Weaknesses", weak, "dv-warn"]] as const).map(([h, list, cls]) => (
                <section key={h} className={`dv-card ${cls}`} aria-label={h}>
                  <h4>{h}</h4>
                  {list.length ? <ul>{list.map((i) => <li key={i.id} data-insight={i.id}><b>{i.text}</b><span className="dv-f">{i.figure}</span><span className="dv-s">{i.source}</span></li>)}</ul> : <p className="dv-none">None on the figures filed.</p>}
                </section>
              ))}
            </div>
          ) : null}
        </Panel>
      </div>

      <h2 className="dg-h" id="portfolio">Portfolio over time</h2>
      <div className="dg">
        {s.timeline.length > 0 ? (
          <Panel title="Every project, declared start to declared completion" span={2} source={`${src}. Bars run between the dates filed with GujRERA.`}
            takeaway={<><b>{t.pastDeclared}</b> of {t.projects} {t.pastDeclared === 1 ? "project is" : "projects are"} past the declared completion date with no completion marked in the register{t.pastDeclared ? "; the register is not always updated at handover" : ""}.</>}>
            <Gantt rows={s.timeline.map((r) => ({ ...r, start: r.start, href: null }))} today={nowFrac} label={`${dev.name} projects on a timeline`} />
          </Panel>
        ) : null}
        {s.byYear.length > 0 ? (
          <Panel title="Projects registered each year" source={`${src}. Start year of each registered project.`}
            takeaway={<><b>{inr(t.projects)}</b> projects{t.firstYear ? ` since ${t.firstYear}` : ""}{latestYear ? `; the latest year with a start is ${latestYear}` : ""}.</>}>
            <Cols cols={s.byYear.map((y) => ({ label: String(y.year), v: y.projects, hi: y.year === latestYear }))} label="Projects started per year" hiColor={C.amber} />
            <HBars rows={s.byYear.filter((y) => y.units > 0).slice(-6).map((y) => ({ label: String(y.year), v: y.units, text: `${inr(y.units)} units` }))} label="Units declared by start year" color={C.amber} />
          </Panel>
        ) : null}
      </div>

      <h2 className="dg-h" id="where">What they build, and where</h2>
      <div className="dg">
        {s.areas.length > 0 ? (
          <Panel title={`Areas in ${dev.district}`} source={`${src}. Project locations placed on Atlas areas.`} takeaway={<>Most projects are in <b>{title(s.areas[0].slug)}</b> ({s.areas[0].projects}); {s.areas.length === 1 ? "no other area" : `${s.areas.length - 1} more ${s.areas.length === 2 ? "area" : "areas"}`}.</>}>
            <HBars rows={s.areas.slice(0, 10).map((a) => ({ label: title(a.slug), v: a.projects, text: `${a.projects}`, sub: `${inr(a.units)} units`, href: areaHref(a.slug) ?? undefined }))} label="Projects by area" />
          </Panel>
        ) : null}
        {s.classes.length > 0 ? (
          <Panel title="Mix of units by type" source={`${src}. Units declared per project line.`} takeaway={<>{pct(s.classes[0].v / Math.max(1, classTotal))} of declared units are <b>{s.classes[0].label}</b>.</>}>
            <Ring segs={s.classes.map((c, i) => ({ label: cap(c.label), v: c.v, color: RING[i % RING.length] }))} centre={inr(classTotal)} caption="units" label="Units by type" />
          </Panel>
        ) : null}
        {sizeRows.length > 0 ? (
          <Panel title="Homes by BHK, with typical size" source={`${src}. Typical size is the units-weighted carpet area of residential lines that state a per-unit size.`} takeaway={<>Largest group: <b>{sizeRows.slice().sort((a, b) => b.v - a.v)[0].label}</b>.</>}>
            <HBars rows={sizeRows} label="Units by BHK" color={C.deep} />
          </Panel>
        ) : null}
      </div>

      <h2 className="dg-h" id="booking">Booking and scale</h2>
      <div className="dg">
        {s.inventory ? (
          <Panel title="Booked share, project by project" span={2} source={`GujRERA block inventory: booked and unbooked units, newest observation per block. ${s.inventory.n} of ${s.inventory.of} projects have it.`}
            takeaway={<><b>{inr(s.inventory.booked)}</b> booked, <b>{inr(s.inventory.unbooked)}</b> still unbooked across {s.inventory.n} {s.inventory.n === 1 ? "project" : "projects"}. Bar length is project size.</>}>
            <StackRows rows={s.inventory.rows.map((r) => ({ label: r.label, booked: r.booked, total: r.units }))} label="Booked units by project" />
          </Panel>
        ) : null}
        {(t.bookedShare != null && bench != null) || s.scale ? (
          <Panel title="Against the district" source={`${src}. District figures use every builder in ${dev.district} with the same data.`}
            takeaway={s.scale ? <>Declared units put this builder above <b>{s.scale.percentile}%</b> of the {inr(s.scale.of)} builders in {dev.district}.</> : undefined}>
            {t.bookedShare != null && bench != null ? <Versus label="Booked share against the district" rows={[{ label: "This builder", v: t.bookedShare, text: pct(t.bookedShare) }, { label: `${dev.district}`, v: bench, text: pct(bench), color: C.slate }]} /> : null}
            {s.scale ? <p className="dev-note">Size is a count of declared units, not a quality judgement.</p> : null}
          </Panel>
        ) : null}
      </div>

      <h2 className="dg-h" id="time-money">Time and money</h2>
      <div className="dg">
        {s.buildTime.length > 0 ? (
          <Panel title="Declared build time against Gujarat" source={`${src}. Months from declared start to declared completion; Gujarat median needs 20 or more projects in the start year.`}
            takeaway={<>Median declared build time per start year, this builder beside Gujarat.</>}>
            <PairedCols rows={s.buildTime} label="Declared build time by start year" />
          </Panel>
        ) : null}
        {s.price.length > 0 ? (
          <Panel title="Declared unit prices" source={`${src}. Lowest to highest unit price a project declares, where the filing passes our price check.`} takeaway={<>{s.price.length} {s.price.length === 1 ? "project states" : "projects state"} a usable price range.</>}>
            <RangeBars rows={s.price.map((p) => ({ label: p.label, lo: p.lo, hi: p.hi, lowText: money(p.lo), highText: money(p.hi) }))} label="Declared price range per project" axis={costAxis} />
          </Panel>
        ) : null}
        {s.costs.length > 0 ? (
          <Panel title="Declared project cost" source={`${src}. Total project cost as filed.`} takeaway={<>Largest declared cost: <b>{money(s.costs[0].v)}</b> ({s.costs[0].label}).</>}>
            <HBars rows={s.costs.map((c) => ({ label: c.label, v: c.v, text: money(c.v) }))} label="Declared cost by project" color={C.amber} />
          </Panel>
        ) : null}
      </div>

      <h2 className="dg-h" id="register">All {t.projects} {t.projects === 1 ? "project" : "projects"} in the register</h2>
      <div className="dg">
        <Panel title="Register entries" span={3} source={`${src}. Registration numbers are the GujRERA ones.`}>
          <div className="dr-h" aria-hidden="true"><span>Project</span><span>Area</span><span>Started</span><span>Declared completion</span><span>Units</span><span>Booked</span><span>Status</span></div>
          <ProjectList rows={rows.slice(0, 25)} areaHref={areaHref} />
          {rows.length > 25 ? <details className="dev-more"><summary>Show the other {rows.length - 25} projects</summary><ProjectList rows={rows.slice(25)} areaHref={areaHref} /></details> : null}
        </Panel>
      </div>

      <h2 className="dg-h" id="research">Research on this builder</h2>
      <div className="dg">
        <Panel title="Website and group" source={research?.web ? `Public sources, read ${dmy(research.web.fetched_at)}: ${research.web.source_url}` : "Public sources; filled when the research for this builder is delivered."} takeaway={research?.web?.summary ?? undefined}>
          {research?.web ? (
            <ul className="dev-facts">
              {httpUrl(research.web.website_url) ? <li><span>Website</span><a href={httpUrl(research.web.website_url) as string} {...EXT}>{new URL(httpUrl(research.web.website_url) as string).hostname}</a></li> : null}
              {research.web.group_name ? <li><span>Group</span><b>{research.web.group_name}</b></li> : null}
              {research.web.founded_year ? <li><span>Founded</span><b>{research.web.founded_year}</b></li> : null}
            </ul>
          ) : <p className="dev-empty">Not collected yet. This fills when the research for this builder is delivered.</p>}
        </Panel>
        <Panel title="Past and planned projects" span={2} source={research?.projects.length ? "Public sources named on each row; figures are as stated there, blank where the source does not say." : "Public sources; filled when delivered. Units built and sold, area built and sold, appear here."}
          takeaway={research?.projects.length ? <>{research.projects.length} {research.projects.length === 1 ? "project" : "projects"} from public sources, beyond or alongside the GujRERA register.</> : undefined}>
          {research?.projects.length ? (
            <ol className="dr dp-r">
              {research.projects.map((p) => (
                <li key={p.project_key}>
                  <span className="dr-n"><b>{p.project_name}</b><small>{p.city ?? "city not stated"}</small></span>
                  <Cell l="Status">{RSTATUS[p.status] ?? p.status}</Cell>
                  <Cell l="Units">{p.units_total != null ? inr(p.units_total) : "not stated"}</Cell>
                  <Cell l="Sold">{p.units_sold != null ? inr(p.units_sold) : "not stated"}</Cell>
                  <Cell l="Built">{p.units_built != null ? inr(p.units_built) : "not stated"}</Cell>
                  <Cell l="Area planned">{p.area_planned_sqft != null ? `${inr(p.area_planned_sqft)} sq ft` : "not stated"}</Cell>
                  <Cell l="Source">{httpUrl(p.source_url) ? <a href={httpUrl(p.source_url) as string} {...EXT}>{dmy(p.as_of)}</a> : dmy(p.as_of)}</Cell>
                </li>
              ))}
            </ol>
          ) : <p className="dev-empty">Not collected yet. Booked units above come from GujRERA block inventory; units built and handed over need a verified source.</p>}
        </Panel>
        <Panel title="What people say" span={3} source="Short excerpts from public posts and articles, each dated and linked. Shown only when this builder has at least 5 mentions from at least 2 sources."
          takeaway={research?.mentions.length ? <>Opinions, not facts: {research.mentions.length} recent public {research.mentions.length === 1 ? "mention" : "mentions"}, quoted briefly and linked to the source.</> : undefined}>
          {research?.mentions.length ? (
            <ul className="dev-quotes">
              {research.mentions.map((m) => (
                <li key={m.url}>
                  <q>{m.excerpt}</q>
                  <span className="dv-s">Opinion · {m.source_site}{m.topic ? ` · ${m.topic}` : ""} · {dmy(m.mentioned_on)}{httpUrl(m.url) ? <> · <a href={httpUrl(m.url) as string} {...EXT}>source</a></> : null}</span>
                </li>
              ))}
            </ul>
          ) : <p className="dev-empty">Not enough public mentions collected yet to show any.</p>}
        </Panel>
      </div>
    </div>
  );
}

/** A register cell: the column name is real (visually hidden) text, so a screen reader hears it on desktop where the header row is visual only. */
function Cell({ l, children }: { l: string; children: React.ReactNode }) {
  return <span data-label={l}><span className="sr-only">{l}: </span>{children}</span>;
}

function ProjectList({ rows, areaHref }: { rows: DevProject[]; areaHref: (a: string) => string | null }) {
  return (
    <ol className="dr">
      {rows.map((p) => {
        const href = p.area ? areaHref(p.area) : null;
        const share = p.basis === "block" && p.units ? Math.round((Math.min(p.booked ?? 0, p.units) / p.units) * 100) : null;
        return (
          <li key={p.reg_no}>
            <span className="dr-n"><b>{p.name}</b><small>{p.reg_no.split("/").slice(-3).join("/")}</small></span>
            <Cell l="Area">{p.area ? (href ? <a href={href}>{title(p.area)}</a> : title(p.area)) : "not placed"}</Cell>
            <Cell l="Started">{p.start ?? "not stated"}</Cell>
            <Cell l="Declared completion">{p.completion ? dmy(p.completion) : "not stated"}</Cell>
            <Cell l="Units">{p.units ? inr(p.units) : "not known"}</Cell>
            <Cell l="Booked">{share != null ? `${share}%` : "not filed"}</Cell>
            <Cell l="Status">{p.status ? STATUS_TEXT[p.status] ?? p.status : "not stated"}</Cell>
          </li>
        );
      })}
    </ol>
  );
}
