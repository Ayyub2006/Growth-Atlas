// Median Lighthouse scores per page and preset (table only; scripts/lh-gate.mjs decides pass or fail).
import { evaluate } from "./lh-lib.mjs";

const r = evaluate(process.env.LH_OUT ?? "/tmp/lh");
console.log("| form | page | perf | a11y | best-practices | seo | LCP ms | CLS | TBT ms | transfer KB | JS KB | runs |\n|---|---|---|---|---|---|---|---|---|---|---|---|");
for (const x of r.rows) console.log(`| ${x.form} | ${x.page} | ${x.performance} | ${x.accessibility} | ${x.best_practices} | ${x.seo}${x.noindex_by_design ? " (noindex)" : ""} | ${x.lcp_ms} | ${x.cls} | ${x.tbt_ms} | ${x.total_kb} | ${x.js_kb} | ${x.runs} |`);
console.log(`\n${r.found}/${r.expected} reports${r.missing.length ? `, missing: ${r.missing.join(", ")}` : ""}`);
