/* Card 8: Gujarat buyer costs as a sourced checklist. No rate is shown. Claims are limited to what the sources show: the
   Revenue Department's online services list document registration and Jantri rates, and its online registration manual
   keeps consideration, market value, stamp duty and registration fee as separate fields. Links are official references;
   this site does not check whether those pages are up (they time out from our server). */
import BuyerCostPlanner from "@/components/atlas/BuyerCostPlanner";

const REVENUE = "https://revenuedepartment.gujarat.gov.in/online-services";
const GARVI_MANUAL = "https://revenuedepartment.gujarat.gov.in/downloads/5_9_GHRQ_01022026.pdf";

const STEPS: [string, string][] = [
  ["Agreed price", "The consideration amount, its own field in the online registration form."],
  ["Market value", "A separate field in the same form. The Revenue Department's online services include a Jantri rate service."],
  ["Stamp duty", "Its own field in the form, separate from the price and the market value."],
  ["Registration fee", "Has its own field, separate from stamp duty."],
];

export default function GujaratBuyerCosts() {
  return (
    <div className="b-c" data-card="buyer-costs" style={{ flex: "1 1 min(100%, 320px)", minWidth: 0 }}>
      <div className="b-h" style={{ fontSize: "20px" }}>Buying in Gujarat: costs to check before registration</div>
      <ol style={{ margin: 0, paddingLeft: "20px", display: "flex", flexDirection: "column", gap: "8px", fontSize: "14px" }}>
        {STEPS.map(([t, d]) => <li key={t}><b>{t}.</b> {d}</li>)}
      </ol>
      <p style={{ margin: 0, fontSize: "14px" }}>We do not show a rate. The official form keeps price, market value, stamp duty and registration fee as separate amounts; check each with the Revenue Department.</p>
      <BuyerCostPlanner />
      <p className="b-src" style={{ margin: 0 }}>Official references: Gujarat Revenue Department, <a href={REVENUE} rel="noopener noreferrer" style={{ color: "inherit", textDecoration: "underline", display: "inline-block", minHeight: "24px" }}>online services (document registration and Jantri rates)</a>; <a href={GARVI_MANUAL} rel="noopener noreferrer" style={{ color: "inherit", textDecoration: "underline", display: "inline-block", minHeight: "24px" }}>online registration user manual (PDF)</a>.</p>
    </div>
  );
}
