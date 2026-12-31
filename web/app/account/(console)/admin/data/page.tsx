import type { Metadata } from "next";
import AdminData from "@/components/console/AdminData";

export const metadata: Metadata = { title: "Data and imports", robots: { index: false, follow: false } };

export default function Data() {
  return <AdminData />;
}
