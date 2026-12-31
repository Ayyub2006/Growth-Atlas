/* Section jump chips (44px targets). Only sections that exist on the page are passed in. */
export default function SectionNav({ items }: { items: [string, string][] }) {
  return (
    <nav aria-label="On this page" style={{ display: "flex", flexWrap: "wrap", gap: "4px 18px" }} data-section-nav="">
      {items.map(([href, label]) => <a key={href} href={href} style={{ display: "inline-flex", alignItems: "center", minHeight: "44px", fontWeight: 600, textDecoration: "underline" }}>{label}</a>)}
    </nav>
  );
}
