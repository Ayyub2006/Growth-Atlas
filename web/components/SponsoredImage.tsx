import Image from "next/image";
import { isAdAsset } from "@/lib/adimage";

/**
 * A sponsored image: only /ad-assets/<sha256>.webp, explicit width and height (no layout shift), lazy-loaded.
 * `unoptimized`: the file is already a sized WebP produced by the ads pipeline, so no /_next/image round trip.
 */
export default function SponsoredImage({ src, alt, width, height }: { src: string; alt: string; width: number; height: number }) {
  if (!isAdAsset(src)) return null;
  return <Image src={src} alt={alt} width={width} height={height} sizes={`${width}px`} loading="lazy" unoptimized style={{ width: "100%", height: "auto", borderRadius: "var(--r-md)" }} />;
}
