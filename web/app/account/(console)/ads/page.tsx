import type { Metadata } from "next";
import MyAds from "@/components/console/MyAds";

export const metadata: Metadata = { title: "My ads", robots: { index: false, follow: false } };

export default function Ads() {
  return <MyAds />;
}
