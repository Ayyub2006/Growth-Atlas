import type { Metadata } from "next";
import AdsBuilder from "@/components/console/AdsBuilder";

export const metadata: Metadata = { title: "New creative", robots: { index: false, follow: false } };

export default function NewCreative() {
  return <AdsBuilder />;
}
