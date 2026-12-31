import type { Metadata } from "next";
import AdsLeads from "@/components/console/AdsLeads";

export const metadata: Metadata = { title: "Leads", robots: { index: false, follow: false } };

export default function Leads() {
  return <AdsLeads />;
}
