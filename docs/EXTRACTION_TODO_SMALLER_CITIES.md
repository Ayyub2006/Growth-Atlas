# Extraction TODO: smaller Gujarat cities (2026-11-30)

Started after Nash asked to expand coverage for cities below the top 5 (Ahmedabad, Vadodara, Surat, Rajkot, Gandhinagar), which already have rich data across every source.

## Done / in progress right now
- **Square Yards (sale, rent, projects):** already approved for "every Gujarat city". Found 790 queue items for Bhavnagar, Junagadh, Mehsana, Bharuch, Jamnagar, Navsari, Anand, Valsad sitting pending with a future `not_before` (never actually fetched). Made them due now and launched squareyards_rent and squareyards_projects.
- **MagicBricks (sale, commercial):** same finding, same fix; launched both.
- **IndiaProperty:** already approved for "every Gujarat city"; has a 184-item backlog for these cities, already running (started earlier, still going).
- All five run in parallel now (different hosts, no shared rate limit; each still obeys its own `rate_seconds`/`daily_budget`).

## Needs a quick yes before touching it
- **Proptiger:** only seeded for 5 cities. Checked live: the same URL pattern (`proptiger.com/<city>-real-estate`) returns 200 for Bhavnagar, Junagadh, Jamnagar, Mehsana, Bharuch, Anand, Navsari, Valsad — the pages exist. Its access decision (`docs/access_decisions/proptiger-2026-11-25.md`) names only the 5 cities as the allowed scope, so adding these 8 needs Nash's say-so (small amendment, same data type, same rate) before I add the seeds.

## Checked and NOT fixable
- **Houssed:** only seeded for 5 cities; checked live, `houssed.com/<city>/sale/flats` returns 404 for all 8 smaller cities tried. The site has no pages for them — not a crawler gap.

## Separately already known, not city-seed related
- **Jantri rates:** near-zero for Junagadh, Jamnagar, Mehsana, Navsari, Banaskantha, Kutch (0 villages each); thin everywhere else too (361-400ish of 22,565 villages total). This is a pure throughput limit (polite nightly window, 3s pace, 6,000/day cap), not a seed gap. Could reorder district priority to front-load the smaller districts if Nash wants their Jantri pages filled in sooner.
- **Promoters:** only Ahmedabad (done, 4,882/4,882) and Gandhinagar (starting) are in scope of the current approval. Extending to Vadodara/Surat/Rajkot/smaller districts needs a new yes, same as the Ahmedabad/Gandhinagar one did.

## Next if more capacity is wanted
- Once the parallel runs above finish their backlog, re-run `scripts/mb_coverage.py`-style check per smaller city to see what landed.
- If Nash approves Proptiger's expansion, add the 8 cities to `config/sources/proptiger.yaml` and amend its decision file the same way the Jantri one-night extension was recorded.
