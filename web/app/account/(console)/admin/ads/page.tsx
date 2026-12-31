import type { Metadata } from "next";
import AdminAds from "@/components/console/AdminAds";

export const metadata: Metadata = { title: "Advertisers", robots: { index: false, follow: false } };

export default function Ads() {
  return <AdminAds />;
}
