import type { Ref } from "react";
import SponsoredImage from "./SponsoredImage";
import type { SlotKind } from "./HouseSlot";

export type AdCreative = {
  slot: "strip" | "feature" | "band" | "card1" | "card2";
  creative_format: "text" | "image_text";
  advertiser: string;
  headline: string;
  body?: string | null;
  cta_label?: string;
  cta_url: string;
  image_url?: string | null;
  image_alt?: string;
  rera_no?: string | null;
  qr_url?: string | null;
};

const KIND: Record<AdCreative["slot"], SlotKind> = { strip: "strip", feature: "feature", band: "band", card1: "card", card2: "card" };
const IMG = { strip: [96, 64], feature: [360, 180], band: [220, 132], card1: [160, 96], card2: [160, 96] } as const;

/**
 * A paid placement. Same fixed box per slot whatever the format, so nothing shifts: `text` is a designed,
 * type-led layout (not an empty image frame); `image_text` adds one fixed-size image. Always labelled Sponsored.
 * A project ad shows its RERA number and the register QR: the QR is drawn in the feature slot and is a
 * link in the compact ones, so the number is never omitted and the box never grows.
 */
export default function SponsoredAd({ ad, rootRef, onOpen }: { ad: AdCreative; rootRef?: Ref<HTMLDivElement>; onOpen?: () => void }) {
  const [w, h] = IMG[ad.slot];
  const withImage = ad.creative_format === "image_text" && !!ad.image_url;
  return (
    <div ref={rootRef} className={`slot slot-${KIND[ad.slot]}`} data-slot={KIND[ad.slot]} data-ad-slot={ad.slot} data-format={withImage ? "image_text" : "text"}>
      <article className={`sponsored sp-${ad.slot} ${withImage ? "sp-image" : "sp-text"}${ad.qr_url ? " sp-hasqr" : ""}`}>
        {withImage && (
          <div className="sp-media" style={{ aspectRatio: `${w} / ${h}` }}>
            <SponsoredImage src={ad.image_url!} alt={ad.image_alt ?? ""} width={w} height={h} />
          </div>
        )}
        <div className="sp-copy">
          <p className="sp-meta">
            <span className="tag sponsored">Sponsored</span> <span className="sp-adv">{ad.advertiser}</span>
            {ad.rera_no && <span className="sp-rera-inline">RERA {ad.rera_no}</span>}
          </p>
          <h3 className="sp-headline">{ad.headline}</h3>
          {ad.body && <p className="sp-body">{ad.body}</p>}
          {ad.rera_no && (
            <p className="sp-rera">
              RERA {ad.rera_no}
              {ad.qr_url && <a className="sp-qrlink" href={ad.qr_url} target="_blank" rel="noopener"> QR</a>}
            </p>
          )}
        </div>
        {/* eslint-disable-next-line @next/next/no-img-element -- a 64 px same-origin register QR, no optimiser needed */}
        {ad.qr_url && <img className="sp-qr" src={ad.qr_url} alt={`GujRERA QR code for ${ad.rera_no ?? "this project"}`} width={64} height={64} loading="lazy" />}
        <a className="btn sp-cta" href={ad.cta_url} rel="sponsored nofollow noopener" target="_blank" onClick={onOpen}>{ad.cta_label ?? "Learn more"}</a>
      </article>
    </div>
  );
}
