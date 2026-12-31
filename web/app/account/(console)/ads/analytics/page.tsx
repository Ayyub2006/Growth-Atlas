import type { Metadata } from "next";
import AdsAnalytics from "@/components/console/AdsAnalytics";

export const metadata: Metadata = { title: "Analytics", robots: { index: false, follow: false } };

export default function Analytics() {
  return <AdsAnalytics />;
}
