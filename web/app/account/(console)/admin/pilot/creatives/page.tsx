import type { Metadata } from "next";
import AdminCreativeQueue from "@/components/console/AdminCreativeQueue";
import StepUp from "@/components/console/StepUp";

export const metadata: Metadata = { title: "Creative review", robots: { index: false, follow: false } };

export default function Creatives() {
  return <StepUp><AdminCreativeQueue /></StepUp>;
}
