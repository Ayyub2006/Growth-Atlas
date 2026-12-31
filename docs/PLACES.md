# Places: area names, hierarchy and listing wiring

Goal: every listing, rate and project lands on the right place pages (area, city, district, state) however each source names or files it. GIFT City, for example, is filed under Ahmedabad by some sources and under Gandhinagar by others; it must appear on the GIFT City page, on the Gandhinagar page (its real parent) and on the Ahmedabad page (where the source filed it).

## Model (migration 0026)
- `place`: `id` (readable path: `gj`, `gj/gandhinagar`, `gj/gandhinagar/gift-city`), `name`, `kind` (state, district, city, area), `parent_id` (the real administrative parent), `district_id` (geo id from config/geo/gujarat.yaml, informational), `verified`, `origin` (who created it).
- `place_alias`: a folded spelling of a place (English, Gujarati, Hindi, source slugs). Optional `scope_id` limits an alias to one city, so "Ram Nagar" in Surat and in Ahmedabad stay separate.
- `place_link`: `place_id` is also commonly filed under `related_id` (relation `listed_under`). GIFT City to Ahmedabad; Adalaj to Ahmedabad.
- `listing_place`: one row per (listing, place, role). Roles: `canonical` (the resolved place), `ancestor` (its parents up to the state), `claimed` (a city the source filed it under that is not among its real ancestors).
- `place_unresolved`: raw names that matched nothing, with counts and an example, for curation. Nothing is guessed.

## Rules
1. Most specific place wins (area over city); ties by longest alias.
2. An alias belonging to one place resolves to it regardless of the city the source claims; the claim is kept as `claimed` (plus a `parent_mismatch` note unless a `place_link` says it is expected).
3. An alias belonging to several places is resolved by the source's city (ancestor chain); with no usable city it is `ambiguous` and queued.
4. No area found but a city known: resolved to the city only (method `city_only`, lower score).
5. Never merge on fuzzy score alone: near misses are suggestions in the review report.
6. Reference data lives in `config/places/*.yaml` and the existing `config/geo` and `config/gazetteer` files; adding an alias is a data change.

## Pages
A place page lists every listing whose `listing_place` has that place under any role. So the Gandhinagar page = Gandhinagar canonical + all its areas (ancestor rows) + listings claimed under Gandhinagar by a source; the GIFT City page = GIFT City canonical; the Ahmedabad page = Ahmedabad areas + GIFT City listings that the source filed under Ahmedabad.

## Build order
1. Resolver + tests (pure, no database).
2. Migration, store, seed from geo, gazetteer, curated YAML and source-discovered area names.
3. `resolve-places` command over the listing view; unresolved and mismatch report.
4. Wire into exports and place pages; extend to talukas and Jantri villages.

## Status (2026-11-26)
Built: resolver, store, seed loader, discovery, migration 0026, `scripts/build_places.py` (curated + Ahmedabad gazetteer + discovered -> database, rebuilt whole each run) and `scripts/resolve_places.py` (every listing in `listing_latest` -> `listing_place`).
First full run over 38,800 listings: 29,890 exact, 8,702 found inside titles, 172 city only, none unresolved without a city. Unexpected parent mismatches 3, same-name-in-another-city 10.
Lessons from the data (all covered by tests): the old Ahmedabad gazetteer put Sargasan, Koba, Zundal, Adalaj and Nasmed under Ahmedabad (they are Gandhinagar areas filed under both); "Ahmedabad" on a Sanand or Dholera page is a district label; a longer free-text name from a far city must not beat the structured locality that fits the source's city.
Next: talukas and Jantri villages as places (config/geo + jantri catalogue), wire `listing_place` into exports and place pages, rate and project records (MagicBricks and Square Yards rate pages, GujRERA projects) through the same resolver, a review UI for `place_unresolved` and the `review` items in discovery.
