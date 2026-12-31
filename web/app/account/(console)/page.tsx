import type { Metadata } from "next";
import Overview from "@/components/console/MemberOverview";

export const metadata: Metadata = { title: "Your account", robots: { index: false, follow: false } };

export default function Account() {
  return <Overview />;
}
