import type { Metadata } from "next";
import Link from "next/link";
import LegalDraft from "@/components/LegalDraft";

export const metadata: Metadata = { title: "Terms", robots: { index: false, follow: true } };

export default function Terms() {
  return (
    <LegalDraft title="Terms">
      <h2>What this site is</h2>
      <p>Growth Atlas publishes housing market evidence for India: registered-transaction indices and RERA project counts, with the source and date beside every number. It is information, not advice, a valuation or an offer to sell.</p>
      <h2>Using the numbers</h2>
      <p>A declared completion date is not proof of construction. Project counts are not units. Asking prices are not sale prices. Check the source before you rely on a figure.</p>
      <h2>Sponsored placements</h2>
      <p>Placements marked Sponsored are paid for by the advertiser. We do not verify an advertiser&apos;s claims beyond requiring a RERA or agent number for project and broker ads.</p>
      <h2>Your data</h2>
      <p>How we handle personal data is in the <Link href="/privacy">Privacy notice</Link>. Accepting these Terms does not give consent to tracking; that is a separate choice you make in the privacy bar.</p>
      <h2>Contact</h2>
      <p>Contact details and governing law: to be confirmed before launch.</p>
    </LegalDraft>
  );
}
