import type { Metadata } from "next";
import Link from "next/link";
import LegalDraft from "@/components/LegalDraft";
import { DNT_COPY, NO_CONSENT_STORED } from "@/lib/consent-copy";

export const metadata: Metadata = { title: "Privacy notice", robots: { index: false, follow: true } };

export default function Privacy() {
  return (
    <LegalDraft title="Privacy notice">
      <h2>What we record before you choose</h2>
      <p>You can read every page without an account and without cookies. Each visit is recorded as events, not just added to a total. An event holds:</p>
      <ul>
        {NO_CONSENT_STORED.map((f) => <li key={f.id}>{f.text}</li>)}
      </ul>
      <p>{DNT_COPY} Events are kept for 13 months. Before you choose, the daily code does not link your visits across days and we do not build a profile of you.</p>
      <h2>What we do only if you allow it</h2>
      <p>If you choose Accept, or tick a purpose under Manage, we may keep a first-party visitor id for 13 months, work out your city and state from your IP address, and record the areas and projects you view. We use that to count visits per day, week and month and to choose which sponsored placements you see. Advertisers never receive this. You decide separately for each purpose, and nothing is ticked for you.</p>
      <h2>Your choices</h2>
      <p>We remember your choice for 12 months, or until this notice changes. You can change it any time with Privacy choices in the page footer. Rejecting or withdrawing stops the use described above on your next request, and deletes the visitor id.</p>
      <h2>Accounts and leads</h2>
      <p>If you sign in, we hold your email and a verified phone number. Using them for marketing or ad matching is a separate opt-in. If you send an enquiry to an advertiser, the form names that advertiser and asks for your consent first.</p>
      <h2>How long we keep data</h2>
      <p>Raw IP address: 30 days, for security only. Visit events: 13 months. Interest profile: a rolling 13 months. Accounts: until you delete them or after 3 years without sign-in. Statistics that cannot identify anyone are kept.</p>
      <h2>Your rights and our grievance officer</h2>
      <p>You may ask to see, correct or erase your data, or withdraw consent. Grievance officer: to be named. Contact email: to be confirmed.</p>
      <p>See also the <Link href="/cookies">cookie list</Link> and the <Link href="/terms">Terms</Link>. The Terms describe the service; they do not collect your consent. The consent bar does.</p>
    </LegalDraft>
  );
}
