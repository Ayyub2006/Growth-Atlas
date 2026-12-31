import type { Metadata } from "next";
import AdsFunnel from "@/components/console/AdsFunnel";

export const metadata: Metadata = { title: "Placements and funnel", robots: { index: false, follow: false } };

export default function Funnel() {
  return <AdsFunnel />;
}
