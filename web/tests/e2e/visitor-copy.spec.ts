import { expect, test } from "@playwright/test";

// Visitor-facing copy rules (Nash 2026-11-25): confident and simple, no listing-source identities, no source counts or
// "families", no internal gate talk, and no "unknown" label on a priced card ("unknown" is fine where there is no usable price
// evidence). Public official datasets and the legally required credits on Data credits are separate and stay.
const PAGES = ["/", "/gujarat", "/gujarat/ahmedabad", "/gujarat/ahmedabad/bopal", "/how-we-calculate"];
const FORBIDDEN: [RegExp, string][] = [
  [/magicbricks|99acres|housing\.com|nobroker|square ?yards|commonfloor|makaan/i, "a listing source is named"],
  [/source famil|independent source|origin famil|agreeing (independent )?sources|\b(?:one|two|three|four|five|\d{1,2}) (?:independent |origin )?sources?\b/i, "source families or counts are shown"],
  [/launch gate|the gate needs|evidence gate/i, "internal gate wording"],
  [/unknown (area|basis)|area basis (is )?unknown|basis unknown/i, "an unknown basis label on a priced card"],
  [/enough (independent )?(sources|evidence)/i, "the old publication-gate wording"],
];

for (const path of PAGES) {
  test(`visitor copy on ${path} names no listing source and shows no gate or source-count wording`, async ({ page }) => {
    await page.goto(path);
    await page.locator("main h1").first().waitFor();
    await page.waitForTimeout(1200); // let client islands settle
    // open the discreet disclosures too: their text is visitor-visible once expanded
    await page.evaluate(() => document.querySelectorAll("details").forEach((d) => (d.open = true)));
    const text = (await page.locator("main").innerText()).replace(/\s+/g, " ");
    for (const [re, why] of FORBIDDEN) expect(text, `${path}: ${why}`).not.toMatch(re);
  });
}
