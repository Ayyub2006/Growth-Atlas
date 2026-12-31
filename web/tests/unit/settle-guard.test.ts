import { describe, expect, it } from "vitest";
import { readFileSync, readdirSync } from "node:fs";

/* ERR-017: an async server component placed straight into a board tree raced hydration (React #418). On the city and state pages every
   async component must go through settle(). This reads the source, so it costs nothing and cannot flake. */
const asyncNames = readdirSync("components/atlas").filter((f) => f.endsWith(".tsx"))
  .filter((f) => /export default async function/.test(readFileSync(`components/atlas/${f}`, "utf8"))).map((f) => f.replace(".tsx", ""));

describe("async server components on city and state pages", () => {
  for (const page of ["app/[state]/[city]/page.tsx", "app/[state]/page.tsx", "app/[state]/[city]/[locality]/page.tsx", "app/page.tsx"]) {
    it(`${page}: every async component is wrapped in settle()`, () => {
      const src = readFileSync(page, "utf8");
      const bare = asyncNames.filter((n) => new RegExp(`(?<!settle\\()<${n}\\b`).test(src) && !new RegExp(`settle\\(\\s*<${n}\\b`).test(src));
      expect(bare, "wrap in await settle(<Component …/>)").toEqual([]);
    });
  }
});
