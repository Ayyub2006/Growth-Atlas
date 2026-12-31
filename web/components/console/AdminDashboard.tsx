"use client";
import Link from "next/link";
import { useEffect, useState } from "react";
import { C, Cols, HBars, Panel } from "@/components/atlas/dash/charts";
import { authCall, failText } from "@/lib/auth-client";
import { STALE_DAYS, ageDays, ist, pl, type Overview } from "@/lib/console-types";
import StepUp from "./StepUp";

const n = (v: number) => v.toLocaleString("en-IN");

function Body() {
  const [o, setO] = useState<Overview | null>(null);
  const [err, setErr] = useState("");
  useEffect(() => {
    let live = true;
    authCall<Overview>("/admin/overview").then((r) => { if (!live) return; if (r.ok) setO(r.data); else setErr(failText(r)); });
    return () => { live = false; };
  }, []);
  if (err) return <p className="err" role="alert">{err}</p>;
  if (!o) return <p className="sub" role="status">Loading the numbers</p>;
  const newest = o.data.datasets.map((d) => d.as_of).filter((x): x is string => !!x).sort().pop() ?? null;
  const stale = o.data.datasets.filter((d) => { const a = ageDays(d.as_of); return a != null && a > STALE_DAYS; });
  const ads = o.ads.ads_by_status;
  return (
    <>
      <h1>Admin dashboard</h1>
      <p className="sub">Live from the database at {ist(o.generated_at)} IST. Visitor figures exclude bots and count page views only.</p>
      <ul className="dk-row" style={{ gridTemplateColumns: "repeat(auto-fit, minmax(200px, 1fr))" }} aria-label="Headline numbers">
        <li className="dk"><b>{n(o.members.total)}</b><span>{o.members.total === 1 ? "member" : "members"} · {n(o.members.new_7d)} new this week</span></li>
        <li className="dk"><b>{n(o.traffic.views_7d)}</b><span>page views, 7 days · {pl(o.traffic.visitors_7d, "visitor")}</span></li>
        <li className="dk"><b>{n(o.data.datasets.length)}</b><span>{o.data.datasets.length === 1 ? "dataset" : "datasets"} published{newest ? ` · newest ${newest}` : ""}</span></li>
        <li className="dk"><b>{n(o.ads.advertisers)}</b><span>{o.ads.advertisers === 1 ? "advertiser" : "advertisers"} · {pl(o.ads.live_placements, "live placement")}</span></li>
      </ul>
      <div className="dg" style={{ marginTop: 16 }}>
        <Panel id="c-traffic" span={2} title="Page views, last 14 days" source="First-party analytics, consent-gated, bots excluded. Days with no views are absent." takeaway={<><b>{n(o.traffic.views_7d)}</b> views and <b>{n(o.traffic.visitors_7d)}</b> visitors in the last 7 days{o.traffic.js_errors_7d ? <>; <b>{n(o.traffic.js_errors_7d)}</b> script errors</> : null}.</>}>
          {o.traffic.by_day.length ? <Cols label="Page views per day" color={C.teal} cols={o.traffic.by_day.map((d) => ({ label: d.day.slice(5), v: d.views }))} /> : <p className="sub">No views recorded yet.</p>}
        </Panel>
        <Panel id="c-top" title="Top pages, 7 days" source="Page views by path, bots excluded." takeaway={o.traffic.top_pages[0] ? <><b>{o.traffic.top_pages[0].path}</b> leads with <b>{n(o.traffic.top_pages[0].views)}</b> views.</> : undefined}>
          {o.traffic.top_pages.length ? <HBars label="Views by page" color={C.indigo} rows={o.traffic.top_pages.map((p) => ({ label: p.path.length > 28 ? `…${p.path.slice(-27)}` : p.path, v: p.views, text: n(p.views) }))} /> : <p className="sub">No views recorded yet.</p>}
        </Panel>
        <Panel id="c-members" title="Members" source="Everyone who registered, by role." takeaway={<><b>{pl(o.members.total, "member")}</b>: {pl(o.members.admins, "admin")}, {pl(o.members.advertisers, "advertiser")}; {n(o.members.active_7d)} signed in this week.</>}>
          <HBars label="Members by role" color={C.teal} rows={[
            { label: "Members", v: Math.max(0, o.members.total - o.members.admins - o.members.advertisers), text: n(o.members.total - o.members.admins - o.members.advertisers) },
            { label: "Advertisers", v: o.members.advertisers, text: n(o.members.advertisers), color: C.amber }, { label: "Admins", v: o.members.admins, text: n(o.members.admins), color: C.coral },
          ]} />
          <p className="b-src">{n(o.members.new_30d)} joined in 30 days{o.members.disabled ? ` · ${n(o.members.disabled)} disabled` : ""}. <Link href="/account/admin/members">Manage members</Link></p>
        </Panel>
        <Panel id="c-data" span={2} title="Data freshness" source={`Each dataset's own capture date. Older than ${STALE_DAYS} days is flagged stale; a stale dataset is still shown to visitors, labelled.`} takeaway={stale.length ? <><b>{stale.length}</b> of {o.data.datasets.length} datasets are stale (older than {STALE_DAYS} days).</> : o.data.datasets.length ? <>All <b>{o.data.datasets.length}</b> datasets are within {STALE_DAYS} days; city listings cover <b>{pl(o.data.city_listings.cities, "city", "cities")}</b> and <b>{n(o.data.city_listings.listings_used)}</b> usable listings.</> : <>No datasets are published yet.</>}>
          {o.data.datasets.length ? <div className="auth-scroll" role="region" aria-label="Datasets" tabIndex={0}>
            <table className="plain-table"><thead><tr><th scope="col">Dataset</th><th scope="col">Captured</th><th scope="col">Age</th></tr></thead>
              <tbody>{o.data.datasets.map((d) => { const a = ageDays(d.as_of); return <tr key={d.id}><th scope="row">{d.title}</th><td>{d.as_of ?? "n/a"}</td><td>{a == null ? "n/a" : a > STALE_DAYS ? `${a} days (stale)` : `${a} days`}</td></tr>; })}</tbody></table>
          </div> : <p className="sub">No datasets are published yet.</p>}
        </Panel>
        <Panel id="c-ads" title="Advertising" source="Advertisers, creatives by review state, live placements today, and leads recorded in the advertiser CRM." takeaway={<><b>{pl(o.ads.advertisers, "advertiser")}</b>, <b>{pl(o.ads.live_placements, "live placement")}</b>, <b>{pl(o.ads.leads, "lead")}</b>.</>}>
          <HBars label="Creatives by state" color={C.amber} rows={Object.entries(ads).length ? Object.entries(ads).map(([k, v]) => ({ label: k, v, text: n(v) })) : [{ label: "none yet", v: 0, text: "0" }]} />
          <p className="b-src"><Link href="/account/admin/ads">Advertiser pipeline</Link></p>
        </Panel>
      </div>
    </>
  );
}

export default function AdminDashboard() { return <StepUp><Body /></StepUp>; }
