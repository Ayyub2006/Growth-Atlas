import type { Metadata } from "next";
import AcceptInvite from "@/components/account/AcceptInvite";

export const metadata: Metadata = { title: "Advertiser invite", robots: { index: false, follow: false } };

export default function Page() {
  return <AcceptInvite />;
}
