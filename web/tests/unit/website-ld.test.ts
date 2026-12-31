import { describe, expect, it } from "vitest";
import { ldProblems, websiteLd } from "@/lib/seo";

describe("websiteLd", () => {
  it("names the site once with an absolute https url and no SearchAction", () => {
    const ld = websiteLd("https://growthatlas.in");
    expect(ld).toMatchObject({ "@type": "WebSite", name: "Growth Atlas", url: "https://growthatlas.in/" });
    expect(JSON.stringify(ld)).not.toContain("SearchAction");
    expect(ldProblems(ld)).toEqual([]);
  });
});
