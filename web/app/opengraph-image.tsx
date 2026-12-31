import { ImageResponse } from "next/og";

export const size = { width: 1200, height: 630 };
export const contentType = "image/png";
export const alt = "Growth Atlas: housing market evidence for India";

export default function OgImage() {
  return new ImageResponse(
    (
      <div style={{ width: "100%", height: "100%", display: "flex", flexDirection: "column", justifyContent: "center", padding: 96, background: "#f2f5f4", color: "#16201e" }}>
        <div style={{ display: "flex", alignItems: "center", gap: 28 }}>
          <svg width="120" height="120" viewBox="0 0 32 32">
            <rect width="32" height="32" rx="7" fill="#0d5c57" />
            <path d="M7 24 16 7l9 17" fill="none" stroke="#f2f5f4" strokeWidth="2.4" strokeLinecap="round" strokeLinejoin="round" />
            <path d="M10.5 19.5c3.2-2.2 7.8-2.2 11 0" fill="none" stroke="#f2f5f4" strokeWidth="2" strokeLinecap="round" />
            <circle cx="16" cy="7" r="2.2" fill="#f2f5f4" />
          </svg>
          <div style={{ fontSize: 88, fontWeight: 700, display: "flex" }}>Growth <span style={{ color: "#0d5c57", marginLeft: 20 }}>Atlas</span></div>
        </div>
        <div style={{ marginTop: 48, fontSize: 40, color: "#46524f", maxWidth: 900 }}>Housing market evidence for India, with the source and date beside every number.</div>
      </div>
    ),
    size,
  );
}
