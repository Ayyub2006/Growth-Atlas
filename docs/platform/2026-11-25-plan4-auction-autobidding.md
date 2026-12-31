# Realty Atlas Plan 4: Real-Time Slot Auction + Advertiser Autobidding

> **Status:** designed now, built after Plan 3's ad engine (A1–A8). Switched ON per page group by the admin only after the pilot shows real demand (spec §12a: prices from evidence). Until then the same engine runs in **shadow mode**: it computes the auction result and logs it, and serving still follows the direct-sold bookings.

**Goal:** advertisers compete for each slot impression through an autonomous, enterprise-grade auction (on the pattern of Google Ad Manager and Google Ads), with automated bidding strategies that adjust to traffic volume, time, page value and performance.

## 1. Auction (per page view, per slot, server-side, well under 50 ms)
- **Candidates:** live line items eligible by targeting, caps, pacing, policy and competitive separation (Plan 3 A2/A3).
- **Ad rank** = effective bid × quality score × format-fit.
  - Effective bid = the advertiser's bid converted to a per-impression value: CPM directly; CPC × predicted CTR; CPL × predicted lead rate.
  - The quality score comes from smoothed (Bayesian, with priors) viewable CTR and verified-lead rate, so new advertisers aren't starved: the prior starts at the page-group mean.
- **Pricing (Codex corrections, 2026-11-25):** each slot is a **single-item, quality-adjusted second-price auction with a reserve**. It is not GSP and carries no truthfulness promise.
  - **Rank:** r_i = b_i · q_i · f_i, where b_i is the effective bid per unit, q_i the quality and f_i the format-fit. q and f are bounded in [0.2, 2.0] and positive. The reserve ρ is expressed in rank units.
  - **Winner:** the highest r_i with r_i ≥ ρ.
  - **Payment per unit:** p = min( ceil_paise( max(r₂, ρ) / (q₁·f₁) ), b₁ ), where r₂ is the second-highest eligible rank (0 if none).
    Because r₁ ≥ ρ and r₁ ≥ r₂ give b₁ ≥ max(r₂, ρ)/(q₁f₁), this is always ≥ the true threshold and **never above the max bid**, and rounding can never take it below the reserve threshold.
  - **Ties** on rank go to the earlier line-item creation time, then a seeded random draw (seed logged). In a tie, r₂ = r₁, so the winner pays its own threshold (≤ its bid).
  - **Slot order:** slots on one page view are allocated sequentially in fixed order (feature, strip, band, card1, card2), each as its own auction after competitive separation.
- **Reserve (floor) price per slot × page group × day-part:** an admin-set fixed floor. A **dynamic floor or any price guidance** activates for a page group only once there is real competition evidence, which page traffic alone cannot provide:
  - at least 4 weeks of live auctions;
  - at least 500 auctions with **≥ 2 competing eligible bids**;
  - at least 5 distinct advertisers bidding in that group.
  It is then recomputed daily from observed winning payments, with the move capped at ±15% per day. In shadow mode no market or clearing price is ever shown to advertisers or in admin summaries; only the admin's raw auction log is visible.
- **Direct-sold sponsorships keep priority over the auction** (a guaranteed tier). The auction fills the remaining impressions; an unfilled slot shows the house placeholder.
- **Every auction is logged:** candidates, ranks, the price paid, the reason code and the floor. Auditable and replayable.

## 2. Autobidding (advertiser picks a goal; the engine bids)
| Strategy | Engine behaviour |
|---|---|
| Maximise leads (within a daily budget) | Bids per auction ∝ predicted lead value; pacing spends the budget evenly through the day |
| Target cost per lead (tCPL) | Bid = tCPL × predicted lead rate for that page, slot and time; a feedback controller (PI) corrects towards the target |
| Target impression share (per locality page) | Bids enough to win X% of eligible impressions, capped at a max CPM |
| Manual CPM/CPC | Fixed bids with optional bid adjustments (device, day-part, page group) |

- **Traffic and time awareness:** predictions use page-group traffic volume, day-part and day-of-week seasonality, and slot position. Until enough data exists, priors and caps apply and no forecast is shown to advertisers.
- **Safety rails:**
  - the hard daily and lifetime budget is never exceeded;
  - max bid caps;
  - bid-change rate limits;
  - automatic pause on anomalies (spend spike, CTR collapse, invalid-traffic surge);
  - every automated change is logged as "why the bid changed".

## 3. Integrity
- Invalid-traffic filtering before billing (Plan 3 measurement). Charges are only for **viewable** impressions, valid clicks or **OTP-verified delivered** leads.
- Billing records: spend ledger per line item per day; GST-ready invoice lines (invoicing provider TBD). Payment is out of scope until Nash chooses a provider and the selling entity.
- **No self-dealing:** the platform's own house ads never bid.

## 4. Tasks (each test-first)
1. Auction core: rank r = b·q·f, quality-adjusted second price with reserve, sequential slots, ties, logging. **Tests:**
   - format-fit 0.5 and 1.5 pick the winner by r and charge p = max(r₂, ρ)/(q₁f₁);
   - p ≤ b₁ always (property test over random b, q, f, ρ);
   - p·q₁·f₁ ≥ max(r₂, ρ) after paise rounding;
   - a reserve-bound single bidder pays ρ/(q₁f₁) rounded up to the paisa, capped at b₁;
   - an exact-threshold bid (r₁ = ρ) wins and pays exactly b₁;
   - ties follow the tie rule and are logged;
   - replay is deterministic.
2. Quality score with Bayesian smoothing. **Test:** a new advertiser starts at the prior; the score converges as evidence grows.
3. Dynamic floors (activate after 4 weeks). **Tests:** a fixed floor before 4 weeks; the daily move capped at ±15%.
4. Autobid strategies plus PI controller. **Tests** (Codex: a ±10% tCPL target is not a reliable gate with sparse or zero leads):
   - the hard daily and lifetime budget is never exceeded under adversarial traffic;
   - each bid update is bounded (no more than ±20% per hour);
   - the anomaly pause fires (spend spike, CTR collapse, invalid-traffic surge);
   - zero-lead periods don't drive bids to the cap;
   - prediction calibration is reported (reliability bins), not asserted.
5. Shadow mode plus admin switch per page group. **Test:** in shadow mode serving equals direct-sold, and auction logs exist.
6. Advertiser UI (goal, budget, bids, "why my bid changed", win rate, impression share, average CPM/CPL) and admin UI (floors, switches, auction log).
7. Load test: auction p95 < 20 ms at 200 req/s on ucrscraper with a bounded DB pool (in-memory candidate cache refreshed every 60 s).

## 5. Open for Nash
- Pricing currency/GST handling and the payment provider (Razorpay or another) plus the selling entity, needed before any real charge.

## 6. Ads Manager experience: advertisers know what they're buying and how they compete (Nash 2026-11-25)
The Ads Manager is the product for advertisers. It must teach the marketplace while they build.

**Guided campaign builder (step wizard, saved drafts):**
1. **Goal:** leads / visibility in an area / traffic to a project. Each goal shows, in plain language, which strategy and pricing model suits it.
2. **Where:** pick pages on an interactive map plus a list (state → city → locality → project pages). Each page shows its **tier** (Premium / Standard / Long-tail, derived from measured traffic and lead value) and its current status: "New page: no traffic data yet" until 4 weeks of measurement.
3. **Slots:** a visual **slot gallery** shows each slot's position on a real page screenshot (strip, feature, band, cards), its size, typical visibility, and floor price per tier.
4. **Creative:** a builder with **live previews in every slot**, desktop and mobile, text-only and image + text. A policy checklist runs as they type (length, banned claims, RERA/agent number), so they know before submitting.
5. **Bidding and budget:** choose a strategy (max leads / target CPL / impression share / manual). A **bid simulator** shows, honestly:
   - before 4 weeks of data: floor prices only, "the marketplace is new; estimates appear once real traffic is measured";
   - after: estimated win rate, impressions and leads at this bid as RANGES from real auction logs, with the period and sample stated.
   Then daily and lifetime budget, schedule and day-parts.
6. **Review before activation (Codex):**
   - targeting;
   - slot previews (desktop and mobile);
   - the **floor vs your max bid** per slot and tier;
   - the **hard daily and total spend caps**;
   - a plain 3-line "how you compete": rank = bid × ad quality; you pay the smallest amount that would still have beaten the next ad, or the floor, never more than your bid; better-quality ads can pay less.
   After launch, every line item has a **"why eligible / won / lost"** view built from the delivery reason codes.

**Competition insights (once data exists):** per page and slot, the clearing-price range, the advertiser's win rate, impression share lost to rank vs budget, and top reasons for not winning (from delivery reason codes). Competitor identities are never shown.

**Transparency pages:**
- a public "Advertise with Realty Atlas" page explaining tiers, slots, formats, the auction in plain words, policies and the pilot;
- a "Rate card" with current floor prices per tier and slot (admin-set; dynamic floors shown once active).

**Notifications:** approval status, budget nearly spent, outbid on a priority page (impression share dropped by more than 20%), weekly performance.

**Tests:**
- a new page shows "no traffic data yet" and never an estimate;
- the simulator returns ranges only from logged auctions, with sample size, and nothing with fewer than 200 auctions;
- the creative preview matches the served HTML for each slot (snapshot);
- policy violations block submission with specific messages;
- the wizard is completable by keyboard alone, at 360px.

**UI chain:** ui-ux-pro-max → build → unslop → Impeccable (≥ 35/40), in the shared DESIGN.md brand. The PageSpeed gates apply to the Ads Manager too.

## 7. Autonomous, interactive guidance that compels bidding, fairly (Nash 2026-11-25)
Goal: attract advertisers to bid for, and book, the most demanding slots, with the builder guiding them live.

**Guide panel (always beside the builder; updates as they type or change bids):**
- **Opportunity finder:** ranks pages and slots by measured demand (viewable traffic, lead rate, competition intensity) for the advertiser's goal and area, for example "Bopal feature slot: highest lead rate in west Ahmedabad this month". It appears only from measured data; on new pages it says "new page: early-access floor price".
- **Live competitiveness meter:** for the chosen slots, where the max bid sits vs the floor and (once evidence exists, §1) vs recent winning payments, shown as bands (Below floor / Competitive / Strong / Top). Each band comes with a concrete suggestion ("raise to ₹X to reach Strong"), computed from logged auctions only.
- **Scarcity and inventory, TRUE ONLY:** real remaining sponsorship weeks per slot ("2 of 5 feature weeks left in Dec for Bopal"), real impression availability, and real outbid events.
- **Creative coach:** a live quality score (headline clarity, length, CTA, image fit per slot, policy pass) with tips. An optional **AI copy assistant** (Claude API, behind an admin flag and a cost cap) suggests 3 headline and body variants that are pre-checked by the policy engine. The advertiser must accept them; nothing auto-publishes.
- **Budget planner:** a recommended daily budget to sustain the chosen impression share, as a range from real data, with the trade-offs explained.
- **Early-adopter incentives (admin-configured, real):** launch floor prices for the pilot, the first month's sponsorship of a locality, and "founding advertiser" badges in the Ads Manager.

**Fairness and law (binding):** India's Guidelines for Prevention and Regulation of Dark Patterns, 2023 (CCPA) forbid false urgency, false scarcity, drip pricing, basket sneaking and nagging. Therefore:
- every scarcity, urgency or competition claim is computed from live data and links to its basis;
- no countdowns unless a real deadline exists;
- all fees are shown before review;
- nothing is pre-ticked.
**Equal treatment:** the same floors, rules and guidance for all advertisers; no hidden priority except the published direct-sponsorship tier.

**Tests:**
- every guidance claim carries a data reference, and a claim without one cannot render;
- scarcity counts equal the DB inventory;
- the AI assistant's output is policy-checked and never auto-applied;
- the guidance panel is keyboard-accessible and announced to screen readers (aria-live polite);
- with no data, the panel shows only floors and "new page" messaging.

## 8. Slot Gallery, what-if panel and booking holds (Codex 2026-11-25, adopted)
- **Live Slot Gallery:** for each slot (strip, feature, band, cards), shows:
  - its exact size and the page geography;
  - next available dates;
  - the current floor;
  - measured reach **with sample size and freshness**, or "estimate unavailable" where pilot data is insufficient.
- **What-if panel:** the advertiser adjusts dates, area, slot and max bid, and sees:
  - eligibility;
  - the competing-demand **band** (never identities);
  - an expected delivery range **only when evidence supports it** (§1 evidence gate);
  - the exact hard daily and total cost cap, before activation.
- **Guaranteed inventory holds:**
  - Booking a guaranteed (sponsorship) placement first takes an **atomic, short-lived hold** (10 min, one row per page × slot × lane × week, `SELECT … FOR UPDATE` plus a unique constraint), which is released on expiry or abandonment.
  - Spot-auction bids **never displace a promised placement**.
- **After each decision:** a plain reason, plus one safe next action (for example "broaden dates", "add nearby locality"). The engine never raises a bid beyond the advertiser's max.
- **Fairness:** the same published ranking and floor rules for all; no house self-bidding; tie breaks audited (§1).

**Tests:**
- concurrent booking (2 buyers, 1 slot) gives exactly one success;
- an expired hold frees the inventory;
- no oversell under 50 parallel attempts;
- the max-spend cap is never exceeded;
- a page with too little data shows "estimate unavailable" everywhere;
- a spot bid can't take a guaranteed week.
