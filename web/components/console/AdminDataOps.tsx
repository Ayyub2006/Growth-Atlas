"use client";
import { ist } from "@/lib/console-types";
import StepUp from "./StepUp";
import { Failed, Loading, Table, num, useRead } from "./AdminReadKit";

interface Drop { id: string; status: string; received_at: string; staged_at: string | null; tables: number; rows: number; problems: number }
interface City { city: string; listings: number; usable: number; newest: string | null; days_old: number | null }
interface Ops { drops: Drop[]; listing_total: number; listing_newest: string | null; cities: City[] }
const STALE_DAYS = 7;

function Body() {
  const d = useRead<Ops>("/admin/data-ops");
  if (d.err) return <Failed text={d.err} />;
  if (!d.data) return <Loading />;
  const o = d.data;
  const stale = o.cities.filter((c) => (c.days_old ?? 999) > STALE_DAYS).length;
  const bad = o.drops.filter((x) => x.problems > 0).length;
  return (
    <>
      <h1>Data operations</h1>
      <p className="sub">What we hold and how fresh it is. A city is stale when its newest listing is more than {STALE_DAYS} days old.</p>
      <div className="card" style={{ display: "flex", flexWrap: "wrap", gap: "12px 32px" }} aria-label="Freshness totals">
        <div><b style={{ fontSize: "1.5rem" }}>{num(o.listing_total)}</b><br /><span className="sub">listings</span></div>
        <div><b style={{ fontSize: "1.5rem" }}>{ist(o.listing_newest)}</b><br /><span className="sub">newest listing seen</span></div>
        <div><b style={{ fontSize: "1.5rem" }}>{num(stale)}</b><br /><span className="sub">stale cities</span></div>
        <div><b style={{ fontSize: "1.5rem" }}>{num(bad)}</b><br /><span className="sub">recent deliveries with a problem</span></div>
      </div>
      <h2 style={{ fontSize: "1.125rem" }}>Recent deliveries</h2>
      <Table label="Recent deliveries" head={["Delivery", "Received (IST)", "Status", "Tables", "Rows", "Problems"]}>
        {o.drops.map((x) => <tr key={x.id}><td><code>{x.id}</code></td><td>{ist(x.received_at)}</td><td>{x.status}</td><td>{num(x.tables)}</td><td>{num(x.rows)}</td>
          <td>{x.problems ? <b role="status">{x.problems} to check</b> : "None"}</td></tr>)}
      </Table>
      <h2 style={{ fontSize: "1.125rem" }}>Listing freshness by city</h2>
      <Table label="Listing freshness by city" head={["City", "Listings", "Usable", "Newest seen (IST)", "Age"]}>
        {o.cities.map((c) => <tr key={c.city}><td>{c.city}</td><td>{num(c.listings)}</td><td>{num(c.usable)}</td><td>{ist(c.newest)}</td>
          <td>{c.days_old == null ? "–" : c.days_old > STALE_DAYS ? <b>{c.days_old} days (stale)</b> : `${c.days_old} days`}</td></tr>)}
      </Table>
    </>
  );
}
export default function AdminDataOps() { return <StepUp><Body /></StepUp>; }
