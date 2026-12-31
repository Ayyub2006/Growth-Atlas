# GujRERA promoters and builders: reachability blocker and the pilot (2026-11-28)

Nash: "check the GujRERA for detailed promoters and builders data for Ahmedabad and all its areas including Gandhinagar and GIFT City."

## 1. What we hold, and what we do not
- Atlas has the exact registration number per project: `published.project_public.reg_no` (Ahmedabad 4,882 of 4,882; Gandhinagar 1,685 of 1,685), mapped in `platform/src/atlas_platform/gujrera.py`. Any official per-project promoter detail joins on it exactly.
- The register export we import has NO promoter / developer field. MacPc's stored `getproject-details` snapshots (600-800 checked) have seven blocks (project facts, dev, englist, acrchlist, calist, contr, agentlist): no promoter name, constitution or registration number. **Not "data unavailable": the data is on GujRERA, in a different endpoint we have not read.**
- GujRERA's public site has "Public Search (No Login)" with a Promoter search (per MacPc).

## 2. Reachability blocker (measured 2026-11-28 10:30 UTC from the Atlas VPS, egress 72.62.241.179)
- `gujrera.gujarat.gov.in`: DNS resolves (A 103.234.162.133, AAAA 2001:df6:c800::67ea:a285); HTTPS over IPv4 and over the default route both TIME OUT at TCP connect (12 s); the VPS has working IPv6 to the wider internet (ipv6.google.com 200), so it is this host refusing or dropping our address, not our network.
- `rera.gujarat.gov.in`: does not resolve.
- Likely cause (unverified): Indian government hosts commonly drop non-Indian datacentre addresses. MacPc, in India, reaches the site.
- Status: **blocker = reachability from this VPS**. Not a decision that the data cannot be had.

## 3. Pilot (once reachable, or run from MacPc)
- **27 unique** exact `reg_no` lookups (the 30-row list `gujrera_promoter_pilot_regnos_20261128.csv` repeats 3 numbers because GIFT City projects sit inside Gandhinagar district): `gujrera_promoter_pilot_regnos_20261128_unique.csv`. By district: Ahmedabad 11, Gandhinagar 16 (of which 4 are labelled GIFT City). Coverage is reported as **unique matched / 27 attempted**, with the GIFT City label kept separate from the Gandhinagar areas; 47 GIFT-addressed projects exist in all.
- Per lookup keep: promoter company/entity name, constitution (company / LLP / partnership / individual), promoter registration number if shown, source URL, fetched-at date. Companies and entities only: skip individuals' personal data and every contact detail.
- Report `matched / attempted` per district and per area; scale to all 4,882 + 1,685 only after the pilot is clean.

## 4. What is needed from Nash (MacPc's constraints)
1. Go-ahead to read the public promoter search (read-only, no login, no CAPTCHA bypass: a CAPTCHA stops the run).
2. An amendment to MacPc's access decision file (it covers `getproject-details/{id}` only).
3. MacPc's ~1 hour recon to identify the exact call; delivery as `prj_reg_id` / `reg_no` + promoter columns in the next drop (ingest spec, `docs/platform/MACPC_INGEST_SPEC_20261127.md`).

## 5. Atlas side, built to show PARTIAL coverage (no withholding)
- Table `ext_macpc.gujrera_promoter(reg_no pk, promoter_name, constitution, promoter_reg_no, source_url, fetched_at)`; merge through the receipt-driven merger (intake and merge are separate identities).
- City page block "Developers and builders in Ahmedabad": promoters ranked by registered projects across ALL areas, each with its projects and areas, a coverage line "promoter known for N of M projects", source and date in the footer. Area pages get the same for the area. Shown as soon as any coverage exists.

## 6. Full run (started 2026-11-28 by MacPc, Nash's yes in MacPc's chat) and how coverage is worded
- Scope as run: the EXISTING project-id list only: Ahmedabad district 4,882 + Gandhinagar district 1,685 = 6,567 lookups, one public GET per id, 3 s pace (about 5.5 h), batches of ~500 as CSV. The id-list refresh (GujRERA now lists 17,802 registered projects against our 17,129 ids) was NOT part of the approval and has not been done.
- Therefore coverage is ALWAYS stated against **Atlas's stored GujRERA snapshot** (export as-of 24 Nov 2026), never as "every project registered today on the official portal". Footer: "Promoters read from the GujRERA public project page for N of M projects in Atlas's GujRERA snapshot of 24 Nov 2026; projects registered since are not included."
- Three explicit states per project, so the omission is visible: **named** (company / LLP / partnership firm: name shown), **individual / proprietor** (type kept, name withheld by design), **not looked up yet** (batch not delivered or lookup failed). Coverage line: "named X · individuals (name withheld) Y · not yet read Z of M".
- Ranking of developers uses named promoters only; the withheld individuals are counted in the line, not silently dropped.
