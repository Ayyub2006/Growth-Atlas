import type { Metadata } from "next";
import SponsoredAd, { type AdCreative } from "@/components/SponsoredAd";

export const metadata: Metadata = { title: "Ad slot specimens", robots: { index: false, follow: false } };

const SLOTS = ["strip", "feature", "band", "card1", "card2"] as const;
const SHA = "0".repeat(63) + "1";
const base = (slot: AdCreative["slot"], format: AdCreative["creative_format"]): AdCreative => ({
  slot, creative_format: format, advertiser: "Specimen Homes LLP", headline: "Three-bedroom homes, ready to move in",
  body: "Specimen copy for layout review. Fixed size in every format; long text is clamped, never reflowed.",
  cta_label: "Visit site", cta_url: "https://example.com/", rera_no: "PR/GJ/SPECIMEN/0001", qr_url: `/ad-assets/${SHA}.webp`,
  image_url: format === "image_text" ? `/ad-assets/${SHA}.webp` : null, image_alt: "Specimen image",
});

/** Layout specimens for the DESIGN.md ad slots: every slot in both creative formats. Not linked, not indexed. */
export default function AdSpecimens() {
  return (
    <>
      <h1>Ad slot specimens</h1>
      <p className="sub">Every slot in both creative formats. Specimen text only; no advertiser is real.</p>
      {(["text", "image_text"] as const).map((f) => (
        <section key={f} aria-label={`${f} creatives`} className="stack" style={{ marginTop: 24 }}>
          <h2>{f === "text" ? "Text only" : "Image and text"}</h2>
          <div className="grid12 specimen">
            {SLOTS.map((s) => (
              <div key={s} className={`sp-cell sp-cell-${s}`}><SponsoredAd ad={base(s, f)} /></div>
            ))}
          </div>
        </section>
      ))}
    </>
  );
}
