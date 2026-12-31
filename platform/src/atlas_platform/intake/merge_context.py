"""Government and market context for city pages: published reference tables (Parliament replies, PMAY-U, RBI, NHB, Knight Frank) reduced to
one fact per indicator x place x period in ext_macpc.context_fact. Aggregates only; every fact names its source. A fact attaches to a page only
when the place name matches exactly or folded (name_key); a "review" match is never joined. Idempotent per drop; one transaction."""

from __future__ import annotations

import re
from dataclasses import dataclass

from atlas_platform.intake.stage import staging_table_name, validate_schema
from atlas_platform.name_key import exact_key, match_name

# staged table (relative to the drop) -> dataset key used by build_facts and the columns it needs
SOURCES = {
    "metro": ("reference_parliament_metro_projects_status_june_2026", ("city", "state", "length_km", "physical_progress_pct")),
    "smart_cities": ("reference_parliament_smart_cities_projects_by_city",
                     ("city", "state", "projects", "cost_rs_crore", "completed_projects", "completed_cost_rs_crore")),
    "pmay": ("reference_pmay_pmay_u_city_wise_progress",
             ("state", "city", "urban_body_type", "houses_sanctioned", "houses_completed", "central_assistance_released_cr")),
    "rbi_hpi": ("reference_rbi_house_price_index_city_quarterly", ("base_year", "quarter", "city", "index")),
    "residex": ("reference_nhb_residex_city_hpi_assessment_prices",
                ("city", "index_mar24", "index_jun24", "index_sep24", "index_dec24", "index_mar25", "yoy_pct_mar25")),
    "knight_frank": ("reference_knightfrank_residential_market_summary_h1_2026",
                     ("city", "price_inr_sqft_h1_2026", "price_yoy_pct_h1_2026", "sales_h1_2026", "sales_yoy_pct_h1_2026", "quarters_to_sell",
                      "launches_h1_2026")),
    "stamp": ("reference_rbi_state_finances_property_revenue",
              ("state", "budget_head", "fiscal_year", "accounts_rs_crore", "revised_rs_crore", "budget_rs_crore")),
    "nhb_state": ("reference_nhb_tp_state_ihl_outstanding", ("name", "mar25_total", "sep25_total")),
    "urban_pop": ("reference_rbi_urban_population_census", ("state", "period", "urban_population_thousands")),
    "nsdp": ("reference_rbi_per_capita_nsdp_constant_prices", ("state", "price_base", "year", "per_capita_nsdp_rs")),
    "gsva_construction": ("reference_rbi_construction_gsva_current_prices", ("state", "price_base", "period", "construction_gsva_rs_lakh")),
    "registration": ("reference_garvi_dashboard_cumulative_since_2024_04_01", ("property_type", "applications_received", "applications_processed", "avg_time_to_approval", "median_time", "avg_fee_inr")),
    "census_hh": ("reference_census_hl01_households_by_house_condition_gu_a94aa61f", ("area_name", "total_rural_urban", "number_of_households_with_condition_of_census_house_as", "col_9", "col_10", "col_11")),
    "gift": ("reference_gift_city_official_headline_figures", ("metric", "value", "unit", "as_of", "verification")),
    "sro": ("reference_garvi_sro_office_village_map", ("district_gu", "sro_office_gu", "sro_address_en", "village_or_ward_en")),
    "metro_approved": ("reference_parliament_metro_projects_approved_since_2024", ("city", "state", "length_km", "cost_rs_crore")),
    "settlements": ("reference_wikidata_gujarat_settlements", ("name", "population", "type")),
    "audit": ("reference_cag_gujarat_stamp_duty_audit_chapter", ("section", "text")),
    "metro_article": ("reference_wikipedia_ahmedabad_metro_article", ("section", "text")),
}
_ALIASES = {"nctdelhi": "delhi", "bangalore": "bengaluru", "gurgaon": "gurugram", "cochin": "kochi", "bombay": "mumbai",
            "ndmc": "delhi", "newdelhi": "delhi", "newdelhimunicipalcouncil": "delhi"}
_NCR = ("Delhi", "Gurugram", "Noida", "Greater Noida", "Ghaziabad", "Faridabad")
_BODY_WORDS = {"municipal", "corporation", "heritage", "east", "north", "south", "west", "greater", "central", "state", "city", "urban", "area", "of"}
_SRC = {
    "metro": "Parliament reply (Ministry of Housing and Urban Affairs): metro projects, status June 2026",
    "smart_cities": "Parliament reply (Ministry of Housing and Urban Affairs): Smart Cities Mission projects by city",
    "pmay": "PMAY-Urban city-wise progress (Ministry of Housing and Urban Affairs)",
    "rbi_hpi": "RBI House Price Index, city quarterly (base 2022-23)",
    "residex": "NHB Residex, city index on assessment prices",
    "knight_frank": "Knight Frank India Real Estate H1 2026",
    "stamp": "RBI State Finances: stamps and registration fees",
    "nhb_state": "NHB Trend and Progress: individual housing loans outstanding by state",
    "urban_pop": "RBI Handbook of Statistics on Indian States: urban population by Census year",
    "nsdp": "RBI Handbook of Statistics on Indian States: per capita NSDP, constant 2011-12 prices",
    "gsva_construction": "RBI Handbook of Statistics on Indian States: construction GSVA, 2011-12 base",
    "registration": "Gujarat e-registration (GARVI) dashboard, cumulative since 1 April 2024",
    "census_hh": "Census of India 2011, houselisting: households by condition of census house",
    "gift": "GIFT City official headline figures (verified; undated where the source gives no date)",
    "sro": "Gujarat sub-registrar offices and the villages each registers (GARVI office-village map)",
    "metro_approved": "Parliament reply (Ministry of Housing and Urban Affairs): metro projects approved since 2024",
    "settlements": "Wikidata: population of Gujarat settlements (census year not stated)",
    "audit": "Comptroller and Auditor General of India, audit report on Gujarat: chapter on stamp duty and registration fees (2015-16)",
    "metro_article": "Encyclopedia article on the Ahmedabad Metro (network length and stations as stated in the article)",
}


@dataclass(frozen=True)
class Fact:
    dataset: str
    scope: str
    state: str
    city: str
    indicator: str
    period: str
    label: str
    value: float
    value2: float | None
    unit: str
    source: str


def _num(x) -> float | None:
    if x is None:
        return None
    s = str(x).strip().replace(",", "")
    if s == "" or s.lower() in ("nan", "none", "null", "-", "na", "n/a"):
        return None
    try:
        return float(s)
    except ValueError:
        return None


def _alias(name: str) -> str:
    return _ALIASES.get(exact_key(name or ""), name or "")


def _joined(a: str, b: str) -> bool:
    return bool(a and b) and match_name(_alias(a), b) in ("exact", "folded")


class _Canon:
    """The places that have a Template 2 page. Only exact and folded name matches attach; a name that matches two pages attaches to neither."""

    def __init__(self, canon):
        self.pairs = [(s, c) for s, c in canon]

    def state(self, name: str):
        hits = sorted({s for s, _ in self.pairs if _joined(name, s)})
        return hits[0] if len(hits) == 1 else None

    def city(self, name: str, state: str | None = None):
        hits = [(s, c) for s, c in self.pairs if _joined(name, c) and (state is None or _joined(state, s))]
        return hits[0] if len(hits) == 1 else None


def _fact(ds, scope, state, city, indicator, period, value, unit, label="", value2=None) -> Fact:
    return Fact(ds, scope, state, city, indicator, period, label, round(float(value), 4), None if value2 is None else round(float(value2), 4), unit, _SRC[ds])


def _quarter_key(q: str):
    m = re.match(r"^Q([1-4])\.(\d{4})-(\d{2})$", (q or "").strip())
    return (int(m.group(2)), int(m.group(1))) if m else None


def _quarter_label(q: str) -> str:
    return q.strip().replace(".", " ")


def _metro(c, rows):
    by: dict = {}
    for r in rows:
        km, pr = _num(r.get("length_km")), _num(r.get("physical_progress_pct"))
        place = c.city(r.get("city", ""), r.get("state") or None)
        if place and km and km > 0:
            by.setdefault(place, []).append((km, pr))
    out = []
    for (st, ct), items in by.items():
        km = sum(k for k, _ in items)
        out += [_fact("metro", "city", st, ct, "metro_km", "2026-06", km, "km"), _fact("metro", "city", st, ct, "metro_projects", "2026-06", len(items), "projects")]
        known = [(k, p) for k, p in items if p is not None]
        if known:
            out.append(_fact("metro", "city", st, ct, "metro_progress_pct", "2026-06", sum(k * p for k, p in known) / sum(k for k, _ in known), "%"))
    return out


def _smart(c, rows):
    out = []
    spec = (("sc_projects", "projects", "projects"), ("sc_cost_cr", "cost_rs_crore", "Rs crore"), ("sc_completed", "completed_projects", "projects"),
            ("sc_completed_cost_cr", "completed_cost_rs_crore", "Rs crore"))
    for r in rows:
        place = c.city(r.get("city", ""), r.get("state") or None)
        if place:
            out += [_fact("smart_cities", "city", *place, ind, "latest", _num(r.get(col)), unit) for ind, col, unit in spec if _num(r.get(col)) is not None]
    return out


def _pmay(c, rows):
    by: dict = {}
    for r in rows:
        kind = (r.get("urban_body_type") or "").lower()
        if "development authority" in kind:  # Noida and Greater Noida are each one authority: the name keeps "greater" (it is part of the city's name)
            name = re.sub(r"\s*development authority\s*$", "", (r.get("city") or "").strip(), flags=re.IGNORECASE)
            place = c.city(name, r.get("state") or None) if name else None
        elif "corporation" not in kind:
            continue
        else:
            words = [w for w in re.split(r"[^a-z0-9]+", re.sub(r"\(.*?\)", " ", (r.get("city") or "").lower())) if w and w not in _BODY_WORDS]
            place = c.city(" ".join(words), r.get("state") or None) if words else None
        if place:
            by.setdefault(place, []).append(r)
    out = []
    for (st, ct), items in by.items():
        auth = [i for i in items if "development authority" in (i.get("urban_body_type") or "").lower()]
        corp = len(items) - len(auth)
        label = " and ".join(p for p in (f"{corp} municipal corporation{'s' if corp > 1 else ''}" if corp else "", f"{len(auth)} development authorit{'ies' if len(auth) > 1 else 'y'}" if auth else "") if p)
        for ind, col, unit in (("pmay_houses_sanctioned", "houses_sanctioned", "houses"), ("pmay_houses_completed", "houses_completed", "houses"),
                               ("pmay_assistance_released_cr", "central_assistance_released_cr", "Rs crore")):
            vals = [_num(i.get(col)) for i in items]
            if any(v is not None for v in vals):
                out.append(_fact("pmay", "city", st, ct, ind, "to date", sum(v or 0 for v in vals), unit, label))
    return out


def _hpi(c, rows):
    by: dict = {}
    for r in rows:
        if (r.get("base_year") or "").strip() != "2022-23" or _quarter_key(r.get("quarter", "")) is None or _num(r.get("index")) is None:
            continue
        place = c.city(r.get("city", ""))
        if place:
            by.setdefault(place, {})[r["quarter"].strip()] = _num(r["index"])
    out = []
    for (st, ct), series in by.items():
        for q, v in series.items():
            out.append(_fact("rbi_hpi", "city", st, ct, "hpi_index", _quarter_label(q), v, "index (2022-23 = 100)"))
        latest = max(series, key=_quarter_key)
        y, qn = _quarter_key(latest)
        prior = f"Q{qn}.{y - 1}-{str(y)[2:]}"
        if series.get(prior):
            out.append(_fact("rbi_hpi", "city", st, ct, "hpi_yoy_pct", _quarter_label(latest), (series[latest] / series[prior] - 1) * 100, "%"))
    return out


def _residex(c, rows):
    out = []
    for r in rows:
        place = c.city(r.get("city", ""))
        if not place:
            continue
        for col, per in (("index_mar24", "Mar 2024"), ("index_jun24", "Jun 2024"), ("index_sep24", "Sep 2024"), ("index_dec24", "Dec 2024"), ("index_mar25", "Mar 2025")):
            if _num(r.get(col)) is not None:
                out.append(_fact("residex", "city", *place, "residex_index", per, _num(r.get(col)), "index"))
        if _num(r.get("yoy_pct_mar25")) is not None:
            out.append(_fact("residex", "city", *place, "residex_yoy_pct", "Mar 2025", _num(r.get("yoy_pct_mar25")), "%"))
    return out


def _knight(c, rows):
    spec = (("kf_price_psf", "price_inr_sqft_h1_2026", "Rs per sq ft"), ("kf_price_yoy_pct", "price_yoy_pct_h1_2026", "%"),
            ("kf_sales_h1", "sales_h1_2026", "units"), ("kf_sales_yoy_pct", "sales_yoy_pct_h1_2026", "%"),
            ("kf_quarters_to_sell", "quarters_to_sell", "quarters"), ("kf_launches_h1", "launches_h1_2026", "units"))
    out = []
    for r in rows:
        name = (r.get("city") or "").strip()
        if name.lower() in ("", "india"):
            continue
        if name.lower() == "ncr":
            places, label = [p for n in _NCR for p in [c.city(n)] if p], "NCR region"
        else:
            p, label = c.city(name), ""
            places = [p] if p else []
        for place in places:
            out += [_fact("knight_frank", "city", *place, ind, "H1 2026", _num(r.get(col)), unit, label) for ind, col, unit in spec if _num(r.get(col)) is not None]
    return out


def _stamp(c, rows):
    seen: dict = {}
    for r in rows:
        if "stamps and registration" not in (r.get("budget_head") or "").lower():
            continue
        st = c.state(r.get("state", ""))
        fy = (r.get("fiscal_year") or "").strip()
        pick = next(((v, lab) for v, lab in ((_num(r.get("accounts_rs_crore")), "accounts"), (_num(r.get("revised_rs_crore")), "revised estimate"),
                                              (_num(r.get("budget_rs_crore")), "budget estimate")) if v is not None and v > 0), None)  # a 0 is "not reported" (Delhi 1990-92), never revenue
        if st and fy and pick and (st, fy) not in seen:
            seen[(st, fy)] = pick
    return [_fact("stamp", "state", st, "", "stamp_duty_revenue", fy, v, "Rs crore", lab) for (st, fy), (v, lab) in seen.items()]


def _nhb(c, rows):
    out = []
    for r in rows:
        st = c.state(r.get("name", ""))
        if st:
            out += [_fact("nhb_state", "state", st, "", "ihl_outstanding", per, _num(r.get(col)), "Rs crore") for col, per in (("mar25_total", "Mar 2025"), ("sep25_total", "Sep 2025"))
                    if _num(r.get(col)) is not None]
    return out


def _series(ds, indicator, unit, c, rows, state_col, per_col, val_col, scale=1.0, base=None, keep=None):
    """State-level yearly series: one fact per state x period. `base` keeps one price base only (never mixes bases); `keep` caps to the newest periods."""
    by: dict = {}
    for r in rows:
        st = c.state(r.get(state_col, ""))
        v, per = _num(r.get(val_col)), (r.get(per_col) or "").strip()
        if st and per and v is not None and (base is None or (r.get("price_base") or "") == base):
            by.setdefault(st, {})[per] = v / scale
    out = []
    for st, pers in by.items():
        for per in sorted(pers)[-keep:] if keep else sorted(pers):
            out.append(_fact(ds, "state", st, "", indicator, per, pers[per], unit))
    return out


def _urban_pop(c, rows):
    return _series("urban_pop", "urban_population", "thousand", c, rows, "state", "period", "urban_population_thousands")


def _nsdp(c, rows):
    return _series("nsdp", "nsdp_per_capita", "Rs", c, rows, "state", "year", "per_capita_nsdp_rs", base="2011-12", keep=6)


def _gsva(c, rows):
    return _series("gsva_construction", "construction_gsva", "Rs crore", c, rows, "state", "period", "construction_gsva_rs_lakh", scale=100.0, base="2011-12", keep=6)


_GU_DISTRICT = {"અમદાવાદ": "Ahmedabad", "અમદાવદ": "Ahmedabad", "અમરેલી": "Amreli", "અરવલ્લી": "Aravalli", "આણંદ": "Anand", "કચ્છ": "Kutch", "કચ્છ-ભુજ": "Kutch",
                "ખેડા-નડીયાદ": "Kheda", "ગાંધીનગર": "Gandhinagar", "ગીર સોમનાથ(વેરાવળ)": "Gir Somnath", "છોટાઉદેપુર": "Chhota Udaipur", "જામનગર": "Jamnagar", "જુનાગઢ": "Junagadh",
                "જૂનાગઢ": "Junagadh", "તાપી તાપી": "Tapi", "દાહોદ": "Dahod", "દેવભૂમિ દ્રારકા": "Devbhumi Dwarka", "દેવભૂમિ-દ્રારકા": "Devbhumi Dwarka", "DEV BHUMI-DWARKA": "Devbhumi Dwarka",
                "નર્મદા": "Narmada", "NARMADA": "Narmada", "NAVSARI": "Navsari", "પંચમહાલ": "Panchmahal", "પાટણ": "Patan", "પોરબંદર": "Porbandar", "બનાસકાઠા": "Banaskantha",
                "બનાસકાંઠા": "Banaskantha", "બોટાદ": "Botad", "ભરૂચ": "Bharuch", "ભાવનગર": "Bhavnagar", "મહીસાગર": "Mahisagar", "મહેસાણા": "Mehsana", "મોરબી": "Morbi", "રાજકોટ": "Rajkot",
                "વડોદરા": "Vadodara", "વલસાડ": "Valsad", "સા.કા": "Sabarkantha", "સાબરકાંઠા": "Sabarkantha", "SABARKANTHA": "Sabarkantha", "સુ.નગર": "Surendranagar",
                "સુરત": "Surat", "સુરેન્દ્રનગર": "Surendranagar"}


def _hours(s: str) -> float | None:
    """'1 Day 1 Hour 12 Minute' -> 25.2 hours; '59 Days' -> 1416; blank or unreadable -> None."""
    parts = re.findall(r"(\d+)\s*(Day|Hour|Minute)", s or "", re.IGNORECASE)
    return sum(int(n) * {"day": 24, "hour": 1, "minute": 1 / 60}[u.lower()] for n, u in parts) if parts else None


def _registration(c, rows):
    st = c.state("Gujarat")
    out = []
    if st:
        for r in rows:
            t = (r.get("property_type") or "").strip()
            for ind, val, unit in (("reg_applications", _num(r.get("applications_received")), "applications"), ("reg_processed", _num(r.get("applications_processed")), "applications"),
                                   ("reg_hours_avg", _hours(r.get("avg_time_to_approval")), "hours"), ("reg_hours_median", _hours(r.get("median_time")), "hours"), ("reg_fee_avg", _num(r.get("avg_fee_inr")), "Rs")):
                if t and val is not None:
                    out.append(_fact("registration", "state", st, "", f"{ind}:{t}", "since 1 Apr 2024", val, unit))
    return out


def _census_hh(c, rows):
    out = []
    for r in rows:
        name, kind = (r.get("area_name") or "").strip(), (r.get("total_rural_urban") or "").strip().lower()
        if kind not in ("total", "rural", "urban"):
            continue
        vals = {"hh_total": _num(r.get("number_of_households_with_condition_of_census_house_as")), "hh_good": _num(r.get("col_9")), "hh_livable": _num(r.get("col_10")), "hh_dilapidated": _num(r.get("col_11"))}
        if name.startswith("STATE - "):
            st = c.state(name[8:].title())
            place = (st, "") if st else None
        elif name.startswith("District - "):
            place = c.city(name[11:].strip())
        else:
            place = None
        if place:
            for ind, v in vals.items():
                if v is not None:
                    out.append(_fact("census_hh", "state" if not place[1] else "city", place[0], place[1], f"{ind}_{kind}", "Census 2011", v, "households"))
    return out


def _gift(c, rows):
    place = c.city("GIFT City")
    return [_fact("gift", "city", place[0], place[1], (r.get("metric") or "").strip(), (r.get("as_of") or "undated").strip(), _num(r.get("value")), (r.get("unit") or "").strip(), label=(r.get("verification") or "").strip())
            for r in rows if place and r.get("metric") and _num(r.get("value")) is not None]


def _sro(c, rows):
    """Per district (mapped from the Gujarati name; an unmapped name is skipped and listed by `unmapped_sro`): the offices and, per office, the villages it registers."""
    by: dict = {}
    for r in rows:
        eng = _GU_DISTRICT.get((r.get("district_gu") or "").strip())
        place = c.city(eng) if eng else None
        office = (r.get("sro_address_en") or "").strip() or (r.get("sro_office_gu") or "").strip()
        if place and office:
            by.setdefault(place, {}).setdefault(office, set()).add((r.get("village_or_ward_en") or "").strip().upper())
    out = []
    for (st, ct), offices in by.items():
        out.append(_fact("sro", "city", st, ct, "sro_offices", "current", len(offices), "offices"))
        out += [_fact("sro", "city", st, ct, f"sro_villages:{o}", "current", len(v), "villages") for o, v in offices.items()]
    return out


def unmapped_sro(rows) -> list[str]:
    return sorted({(r.get("district_gu") or "").strip() for r in rows} - set(_GU_DISTRICT))


def _text(rows) -> str:
    return " ".join((r.get("text") or "") for r in rows)


def _audit(c, rows):
    """The audit chapter's table of irregularities found in 2015-16 (number of cases and amount, Rs crore), read from the chapter's own wording."""
    st, t = c.state("Gujarat"), _text(rows)
    out = []
    if not st:
        return out
    for m in re.finditer(r"(?<![\d.])([2-6])\.\s+([A-Z][^\d`]{4,110}?)\s+(\d{1,4})\s+(\d+\.\d{2})(?!\d)", t):
        name = re.sub(r"[“”\"]", "", re.sub(r"\s+", " ", m.group(2))).strip().rstrip(" -")
        out += [_fact("audit", "state", st, "", f"audit_cases:{name}", "2015-16", float(m.group(3)), "cases"), _fact("audit", "state", st, "", f"audit_crore:{name}", "2015-16", float(m.group(4)), "Rs crore")]
    tot = re.search(r"Total\s+(\d{1,4})\s+(\d+\.\d{2})", t)
    if tot:
        out += [_fact("audit", "state", st, "", "audit_cases:Total", "2015-16", float(tot.group(1)), "cases"), _fact("audit", "state", st, "", "audit_crore:Total", "2015-16", float(tot.group(2)), "Rs crore")]
    return out


def _metro_article(c, rows):
    """Network length and operating stations for the Ahmedabad Metro, from the article's sentence 'the network is 68.23 km long and has 53 operational stations'."""
    place, t = c.city("Ahmedabad"), _text(rows)
    m = re.search(r"network is\s*([\d.]+)\s*km.{0,60}?has\s*(\d+)\s*operational stations", t)
    if not (place and m):
        return []
    return [_fact("metro_article", "city", place[0], place[1], "metro_network_km", "article, current at its writing", float(m.group(1)), "km"),
            _fact("metro_article", "city", place[0], place[1], "metro_stations", "article, current at its writing", float(m.group(2)), "stations")]


def _settlements(c, rows):
    """Population per city that has a page, where the source states one; the census year is not given, so the period says so."""
    out = []
    for r in rows:
        place, pop = c.city((r.get("name") or "").strip()), _num(r.get("population"))
        if place and pop and place[0] == "Gujarat":
            out.append(_fact("settlements", "city", place[0], place[1], "population", "as listed, year not stated", pop, "people", label=(r.get("type") or "").strip()))
    return out


def _metro_approved(c, rows):
    by: dict = {}
    for r in rows:
        place = c.city(r.get("city", ""), r.get("state") or None)
        km, cost = _num(r.get("length_km")), _num(r.get("cost_rs_crore"))
        if place:
            a = by.setdefault(place, [0.0, 0.0, 0])
            a[0] += km or 0
            a[1] += cost or 0
            a[2] += 1
    return [_fact("metro_approved", "city", st, ct, ind, "since 2024", val, unit) for (st, ct), (km, cost, n) in by.items()
            for ind, val, unit in (("metro_approved_km", km, "km"), ("metro_approved_cost_cr", cost, "Rs crore"), ("metro_approved_projects", n, "projects")) if val]


_BUILD = {"metro": _metro, "smart_cities": _smart, "pmay": _pmay, "rbi_hpi": _hpi, "residex": _residex, "knight_frank": _knight, "stamp": _stamp,
          "nhb_state": _nhb, "urban_pop": _urban_pop, "nsdp": _nsdp, "gsva_construction": _gsva, "registration": _registration, "census_hh": _census_hh,
          "gift": _gift, "sro": _sro, "metro_approved": _metro_approved, "settlements": _settlements, "audit": _audit, "metro_article": _metro_article}


def near_misses(canon, src: dict) -> list[tuple[str, str, str]]:
    """Rows whose STATE matches a page's state but whose CITY matched no page: (dataset, state, city) candidates for an alias. Pure.
    The report that keeps a name mismatch (NDMC for Delhi) from staying silent."""
    c = _Canon(canon)
    out = set()
    for ds in ("metro", "smart_cities", "pmay", "rbi_hpi", "residex", "knight_frank"):
        for r in src.get(ds, []):
            city, state = r.get("city", ""), r.get("state", "")
            if city and state and c.state(state) and not c.city(city, state):
                out.add((ds, c.state(state), city))
    return sorted(out)


def build_facts(canon, src: dict) -> list[Fact]:
    """canon = [(state, city)] of the pages that exist; src = {dataset: [row dict]}. Pure: no I/O. First fact per key wins."""
    c, out, seen = _Canon(canon), [], set()
    for ds, build in _BUILD.items():
        for f in build(c, src.get(ds, [])):
            k = (f.dataset, f.scope, f.state, f.city, f.indicator, f.period)
            if k not in seen:
                seen.add(k)
                out.append(f)
    return out


def _check_reference(conn, schema: str, drop_id: str, tables: list[str], classes: tuple[str, ...] = ("reference",)) -> None:
    """Fail closed unless the recorded drop owns this schema and every table read has a clean, complete 'reference' receipt."""
    validate_schema(schema)
    row = conn.execute("SELECT status, staging_schema FROM intake.drop WHERE id = %s", (drop_id,)).fetchone()
    if not row or row[1] != schema or row[0] not in ("staged", "merged"):
        raise ValueError(f"refusing to publish: drop {drop_id} is not a staged drop of {schema}")
    for t in tables:
        r = conn.execute("SELECT status, classified_as, pii_columns, rows_expected, rows_loaded, file_sha256 FROM intake.receipt "
                         "WHERE drop_id = %s AND staging_table = %s", (drop_id, staging_table_name(t))).fetchone()
        if not r:
            raise ValueError(f"refusing to publish: no receipt for {t} in drop {drop_id}")
        status, cls, pii, exp, loaded, sha = r
        pii = [x for x in pii.strip("{}").split(",") if x] if isinstance(pii, str) else list(pii or [])
        bad = [m for ok, m in ((status == "ok", f"status {status}"), (cls in classes, f"classified {cls}"), (not pii, "privacy flags"),
                               (int(exp) == int(loaded), "rows differ"), (bool(sha), "no source hash")) if not ok]
        if bad:
            raise ValueError(f"refusing to publish: {t}: " + "; ".join(bad))


def _rows(conn, schema: str, table: str, cols) -> list[dict]:
    sel = ", ".join(f"replace(replace(\"{c}\"::text, chr(13), ' '), chr(10), ' ')" for c in cols)  # a newline inside a cell must not split a row
    return [dict(zip(cols, r, strict=True)) for r in conn.execute(f'SELECT {sel} FROM "{schema}"."{table}"').fetchall()]


def merge_context(conn, schema: str, drop_id: str) -> int:
    """Rebuild this drop's context facts from the reference tables it staged. Returns the fact count."""
    validate_schema(schema)
    have = [ds for ds, (t, _) in SOURCES.items()
            if conn.execute("SELECT 1 FROM intake.receipt WHERE drop_id = %s AND staging_table = %s", (drop_id, staging_table_name(t))).fetchone()]
    if not have:
        raise ValueError(f"refusing to publish: drop {drop_id} staged none of the context reference tables")
    _check_reference(conn, schema, drop_id, [SOURCES[d][0] for d in have])
    # every city that has a page (the area tree), not only the cities of one listings drop: one rule for every place in the country
    canon = [(r[0], r[1]) for r in conn.execute("SELECT DISTINCT st.name, c.name FROM area c JOIN area st ON st.id = c.parent_id "
                                               "WHERE c.level = 'city' AND st.level = 'state'").fetchall()]
    src = {ds: _rows(conn, schema, SOURCES[ds][0], SOURCES[ds][1]) for ds in have}
    facts = build_facts(canon, src)
    steps = [("DELETE FROM ext_macpc.context_fact WHERE drop_id = %s", (drop_id,))]
    for f in facts:
        steps.append(("INSERT INTO ext_macpc.context_fact (drop_id, dataset, scope, state, city, indicator, period, label, value, value2, unit, source) "
                      "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, " + repr(f.value) + ", " + ("NULL" if f.value2 is None else repr(f.value2)) + ", %s, %s)",
                      (drop_id, f.dataset, f.scope, f.state, f.city, f.indicator, f.period, f.label, f.unit, f.source)))
    steps.append(("UPDATE intake.receipt SET note = COALESCE(note || '; ', '') || %s WHERE drop_id = %s AND staging_table = %s",
                  (f"context facts: {len(facts)} from {len(have)} reference tables", drop_id, staging_table_name(SOURCES[have[0]][0]))))
    if hasattr(conn, "script"):
        conn.script(steps)
    else:
        with conn.transaction():
            for sql, params in steps:
                conn.execute(sql, params)
    return len(facts)
