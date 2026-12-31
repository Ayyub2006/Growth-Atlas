import type { Metadata } from "next";
import PilotManage from "@/components/console/AdminPilotWrite";

export const metadata: Metadata = { title: "Pilot ads: manage", robots: { index: false, follow: false } };

export default function Manage() {
  return <PilotManage />;
}
