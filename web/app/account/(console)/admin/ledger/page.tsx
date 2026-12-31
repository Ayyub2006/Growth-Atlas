import type { Metadata } from "next";
import AdminLedgerRead from "@/components/console/AdminLedgerRead";

export const metadata: Metadata = { title: "Import ledger", robots: { index: false, follow: false } };

export default function LedgerPage() {
  return <AdminLedgerRead />;
}
