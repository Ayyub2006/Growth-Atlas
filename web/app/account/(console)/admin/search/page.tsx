import type { Metadata } from "next";
import AdminSearch from "@/components/console/AdminSearch";

export const metadata: Metadata = { title: "Search", robots: { index: false, follow: false } };

export default function SearchPage() {
  return <AdminSearch />;
}
