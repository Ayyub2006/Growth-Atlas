import type { Metadata } from "next";
import type { ReactNode } from "react";
import Link from "next/link";
import Breadcrumbs from "@/components/Breadcrumbs";
import { slugify } from "@/lib/format";

export const metadata: Metadata = { title: "Data credits", description: "Where every Growth Atlas number comes from, with the licence and the as-of date.", alternates: { canonical: "/data-credits" } };

const SOURCES: [string, ReactNode][] = [
  ["RBI DBIE house price index", "Registered-transaction index for 18 cities and all India, base 2022-23 = 100. The latest quarter is provisional until the RBI revises it. City year-on-year changes are derived from index values; the all-India figure is the RBI's published one."],
  ["NHB RESIDEX", "National Housing Bank lender-valuation index for 50 cities, four-quarter moving average. Never drawn on the same scale as the RBI index."],
  ["RERA registrations (national)", <>Ministry of Housing and Urban Affairs, <a href="https://dashboard.mohua.gov.in/" rel="noopener noreferrer">mission dashboard</a>, RERA tile: projects and agents &ldquo;registered under RERA&rdquo; as the dashboard labels them, read on the date shown on the card. Not a count of homes for sale.</>],
  ["RERA registrations by state (March 2025)", <>Ministry of Housing and Urban Affairs, &ldquo;RERA Implementation Progress Report&rdquo; as on 17 Mar 2025, annexed to <a href="https://sansad.in/getFile/loksabhaquestions/annex/184/AU3299_42iMWF.pdf?source=pqals" rel="noopener noreferrer">Lok Sabha Unstarred Question 3299</a> (20 Mar 2025). Rows reconcile to the published totals (1,42,420 projects, 97,885 agents); a source &ldquo;--&rdquo; is shown as not reported, distinct from a reported 0.</>],
  ["Gujarat buyer-cost checklist", <>Gujarat Revenue Department, <a href="https://revenuedepartment.gujarat.gov.in/online-services" rel="noopener noreferrer">online services</a> (document registration and Jantri rates) and its online registration user manual, which keeps consideration, market value, stamp duty and registration fee as separate fields. No rate is published here.</>],
  ["Bank housing credit (national)", <>Reserve Bank of India, <a href="https://www.rbi.org.in/Scripts/BS_ViewBulletin.aspx?Id=24464" rel="noopener noreferrer">RBI Bulletin table 15</a> (Deployment of Gross Bank Credit by Major Sectors), row 4.2 Housing: outstanding on 31 Jul 2026 and a year earlier, with RBI&rsquo;s y-o-y. Provisional; select banks covering about 95% of non-food credit.</>],
  ["Policy repo rate", <>Reserve Bank of India, Weekly Statistical Supplement, &ldquo;Ratios and Rates&rdquo; table (<a href="https://www.rbi.org.in/scripts/WSSView.aspx?Id=28702" rel="noopener noreferrer">example issue</a>): weekly readings of the policy repo rate, stored with the issue ids read. The repo rate is RBI&rsquo;s policy rate, not a home-loan rate; the EMI shown beside it is an illustration at repo + 2.75 points.</>],
  ["Consumer prices (CPI)", <>Ministry of Statistics and Programme Implementation (MoSPI), Consumer Price Index, base 2012, all India, combined, general index, monthly, from the <a href="https://api.mospi.gov.in" rel="noopener noreferrer">eSankhyiki API</a>. A snapshot (January 2022 to December 2025, where the 2012 series ends) is stored with the fetch date and a checksum of the raw responses; for the house-price comparison it is averaged into fiscal quarters and re-based to 2022-23 = 100.</>],
  ["GujRERA register export", "Project names, registration numbers, declared start and completion dates and promoter-declared unit-price bounds. Counts are projects, not units. The export does not cover every district."],
  ["OpenStreetMap and Protomaps", <>Street basemap © OpenStreetMap contributors (ODbL), packaged by Protomaps and served from our own servers. Fonts: Noto Sans, Copyright 2022 The Noto Project Authors (SIL Open Font License 1.1). Map symbols derived from tangrams/icons, Copyright (c) 2017 Mapzen (MIT licence). Full notices: <a href="/notices/map-assets.txt">map font and symbol notices</a> and the complete <a href="/notices/noto-OFL.txt">SIL Open Font License text for the Noto fonts</a>. No map request leaves this site.</>],

  ["Typeface", <>Hanken Grotesk, Copyright 2021 The Hanken Grotesk Project Authors (github.com/marcologous/hanken-grotesk), licensed under the SIL Open Font License 1.1: <a href="/notices/hanken-grotesk-OFL.txt">full licence text</a>. Self-hosted, unmodified variable WOFF2 subsets (Google Fonts builds, the same files JobLens uses): <code>hanken-grotesk-latin.woff2</code> (sha256 e9201eddf1d41d0b…) and <code>hanken-grotesk-latin-ext.woff2</code> (sha256 768af2923e0ab154…).</>],
  [
    "IP geolocation",
    <>
      IP geolocation by <a href="https://db-ip.com" rel="noopener noreferrer">DB-IP.com</a> (IP to City Lite, licensed CC BY 4.0). Used per visit to work out an approximate city and state for the page-view records (the address itself is not kept in
      them; security logs keep it for 30 days), and at sign-in to store a city and state.
    </>,
  ],
  ["State boundaries", <>Survey of India state boundaries (36 states and union territories), published on the <a href="https://nwdp.nwic.gov.in/dataset/state-boundary" rel="noopener noreferrer">National Water Data Portal</a> (NWIC, resource dated 1 May 2025, licence &ldquo;Other (Open)&rdquo;). Reprojected and simplified for the web. Receipt and source file: <a href="/geo/PROVENANCE.json">boundary receipts</a>.</>],
  ["Gujarat district boundaries", <>Survey of India district boundaries via the <a href="https://nwdp.nwic.gov.in/dataset/district-boundary" rel="noopener noreferrer">National Water Data Portal</a> (resource dated 1 May 2025, licence &ldquo;Other (Open)&rdquo;), Gujarat subset, simplified. This file has 33 districts: Vav-Tharad, created 2 Oct 2025, is not yet separate and lies inside Banaskantha. A district outline is never shown as a city boundary.</>],
  ["Ahmedabad ward outlines", <>Ahmedabad Municipal Corporation wards as of 2016, from <a href="https://github.com/datameet/Municipal_Spatial_Data/blob/9b4d1c2ece54cdeb6f5e8bad9ccad7844f783b17/Ahmedabad/Wards.geojson" rel="noopener noreferrer">DataMeet Municipal_Spatial_Data (commit 9b4d1c2)</a>, licensed <a href="https://creativecommons.org/licenses/by-sa/2.5/in/" rel="noopener noreferrer">CC BY-SA 2.5 India</a>. Modified: simplified and renamed from the 2016 DataMeet ward geometry. Our derivative, <a href="/geo/ahmedabad-wards-2016.json">ahmedabad-wards-2016.json</a>, is offered under the same licence (CC BY-SA 2.5 India). Shown as context only: wards are not Atlas areas, and areas added to the city in 2020 (such as Bopal) lie outside them.</>],
  ["City asking-price summaries", <>Percentile summaries of asking prices and rents from two public property-listing sources (labelled Source A and Source B) in several Indian cities, by capture date; every delivery adds to the earlier ones. Listings are captured and handed to us by MacPc; only aggregates are published. See the <Link href="/datasets/city-listings">dataset page</Link> for coverage, exclusions and the JSON link.</>],
  ["Gujarat listing summaries", <>Percentile summaries of asking prices and rents from four public property-listing sources (labelled Source A to D) in Gujarat cities, one row per advert (repeats counted once), by capture date. Captured and handed to us by MacPc; only aggregates are published. See the <Link href="/datasets/gujarat-listings">dataset page</Link>.</>],
  ["Place positions", <>Gujarat city and Ahmedabad area dots use OpenStreetMap place points (ODbL). Index cities in other states use <a href="https://www.geonames.org" rel="noopener noreferrer">GeoNames</a> points (cities15000, licensed CC BY 4.0), each checked to lie inside its Survey of India state outline. Places without a checked position are listed, never placed by guesswork.</>],
];

export default function DataCredits() {
  return (
    <>
      <Breadcrumbs crumbs={[{ name: "India", path: "/" }, { name: "Data credits", path: "/data-credits" }]} />
      <h1>Data credits</h1>
      <p className="headline">Every number on Growth Atlas names its source and date</p>
      <dl className="credits">
        {SOURCES.map(([k, v]) => (<div key={k} id={slugify(k)} className="card"><dt><h2>{k}</h2></dt><dd>{v}</dd></div>))}
      </dl>
    </>
  );
}
