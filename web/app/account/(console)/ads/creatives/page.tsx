import type { Metadata } from "next";
import AdsCreatives from "@/components/console/AdsCreatives";

export const metadata: Metadata = { title: "Creatives", robots: { index: false, follow: false } };

export default function Creatives() {
  return <AdsCreatives />;
}
