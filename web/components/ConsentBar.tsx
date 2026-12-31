import Link from "next/link";
import ConsentSync from "@/components/ConsentSync";
import { CONSENT_BAR_JS, PURPOSES } from "@/lib/consent";
import { CONSENT_SUMMARY } from "@/lib/consent-copy";

/**
 * The consent bar. Server-rendered and hidden until the head script sets html[data-consent="ask"], so a returning visitor
 * never sees it flash. It is position:fixed, so showing or hiding it moves nothing (CLS 0). Accept, Reject and Manage are
 * the same element with the same class: equal weight, no pre-ticked box, no modal.
 */
export default function ConsentBar() {
  return (
    <div className="consentbar" id="consent" role="region" aria-label="Privacy choices" suppressHydrationWarning>{/* the head script sets data-ready before React hydrates: an intended attribute-only difference */}
      <div className="wrap">
        {/* FINDING-011: on phones the full disclosure is clamped to two lines with an explicit expand. Every word stays in the
            DOM (screen readers read it all) and focusing a clipped link expands it; wording is unchanged. */}
        <p className="consent-text" id="consent-text">
          {CONSENT_SUMMARY} <Link href="/privacy">Privacy notice</Link> and <Link href="/cookies">cookie list</Link>.
        </p>
        <button type="button" className="consent-more" data-consent="more" aria-expanded="false" aria-controls="consent-text"><span className="more-closed">What we record</span><span className="more-open">Show less</span></button>
        <div className="consent-actions">
          <button type="button" className="btn ghost" data-consent="accept">Accept</button>
          <button type="button" className="btn ghost" data-consent="reject">Reject</button>
          <button type="button" className="btn ghost" data-consent="manage" aria-expanded="false" aria-controls="consent-panel">Manage</button>
        </div>
        <div id="consent-panel" className="consent-panel" hidden>
          <fieldset>
            <legend>Choose what we may do (nothing is ticked)</legend>
            {PURPOSES.map((p) => (
              <label key={p.id} className="check">
                <input type="checkbox" value={p.id} />
                <span><strong>{p.label}</strong><br /><span className="sub">{p.detail}</span></span>
              </label>
            ))}
          </fieldset>
          <button type="button" className="btn ghost" data-consent="save">Save my choices</button>
        </div>
      </div>
      <script dangerouslySetInnerHTML={{ __html: CONSENT_BAR_JS }} />
      <ConsentSync />
    </div>
  );
}
