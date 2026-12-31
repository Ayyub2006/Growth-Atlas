/* Card 9 (national): projects and agents "registered under RERA" as the MoHUA mission dashboard reports them, on a stated
   read date. Wording matches the source (it does not define the tally further); never presented as homes for sale. */
import rera from "@/lib/data/mohua-rera-national.json";
import { dmy, inr } from "@/lib/format";

export default function ReraNational({ gujaratProjects, gujaratAsOf }: { gujaratProjects?: string; gujaratAsOf?: string }) {
  const r = rera as { projects: number; agents: number; read: string };
  return (
    <div className="b-c" data-card="rera" style={{ flex: "1 1 min(100%, 320px)", minWidth: 0 }}>
      <div className="b-h" style={{ fontSize: "20px" }}>RERA registrations, India</div>
      <div style={{ display: "flex", flexWrap: "wrap", gap: "12px 28px" }}>
        <div><div className="b-h" style={{ fontSize: "32px" }}>{inr(r.projects)}</div><div className="b-src" style={{ margin: 0 }}>real estate projects registered</div></div>
        <div><div className="b-h" style={{ fontSize: "32px" }}>{inr(r.agents)}</div><div className="b-src" style={{ margin: 0 }}>real estate agents registered</div></div>
      </div>
      <p className="b-src" style={{ margin: 0 }}>Projects and agents &ldquo;registered under RERA&rdquo; as reported on the <a href="https://dashboard.mohua.gov.in/" rel="noopener noreferrer" style={{ color: "inherit", textDecoration: "underline" }}>MoHUA dashboard</a>, read {dmy(r.read)}. This is not a count of homes currently for sale.{gujaratProjects ? ` Gujarat alone: ${gujaratProjects} projects in the GujRERA register export of ${gujaratAsOf} (a different source and date).` : ""}</p>
    </div>
  );
}
