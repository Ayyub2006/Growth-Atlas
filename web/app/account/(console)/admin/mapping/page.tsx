import type { Metadata } from "next";
import AdminMapping from "@/components/console/AdminMapping";

export const metadata: Metadata = { title: "Source mapping", robots: { index: false, follow: false } };

export default function Mapping() {
  return <AdminMapping />;
}
