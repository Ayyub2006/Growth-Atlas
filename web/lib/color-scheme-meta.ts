/** Keeps <meta name="color-scheme"> in step with the chosen theme, so native controls and scrollbars match before the CSS loads. */
export function syncColorSchemeMeta(theme: "light" | "dark"): void {
  let m = document.querySelector<HTMLMetaElement>('meta[name="color-scheme"]');
  if (!m) { m = document.createElement("meta"); m.name = "color-scheme"; document.head.appendChild(m); }
  m.content = theme;
}
