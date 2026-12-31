"""First merged dataset: five-city listing snapshot -> gated, aggregated, source- and date-separated asking-price summaries."""

import pytest

from atlas_platform.intake.merge import merge_city_listings

COLS = "(property_id text, source_platform text, transaction_type text, city text, state text, property_type text, sub_type text, bedrooms text, price_inr text, as_of_date text)"


def stage(
    pg,
    schema,
    drop_id,
    rows,
    *,
    status="staged",
    cls="city_listings",
    basis="shape",
    pii="{}",
    loaded=None,
    rec_status="ok",
    table="listings_other_cities",
):
    pg.execute(f'CREATE SCHEMA "{schema}"')
    pg.execute(f'CREATE TABLE "{schema}"."{table}" {COLS}')
    for i, r in enumerate(rows):
        pg.execute(
            f'INSERT INTO "{schema}"."{table}" VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)',
            (str(i), *r),
        )
    n = len(rows) if loaded is None else loaded
    pg.execute(
        "INSERT INTO intake.drop (id, source, staging_schema, status) VALUES (%s, 'macpc', %s, %s)",
        (drop_id, schema, status),
    )
    pg.execute(
        "INSERT INTO intake.receipt (drop_id, table_name, staging_table, file_sha256, bytes, rows_expected, rows_loaded, classified_as, match_basis, "
        "pii_columns, columns, status) VALUES (%s, %s, %s, 'abc', 1, %s, %s, %s, %s, %s, '[]', %s)",
        (drop_id, table, table, len(rows), n, cls, basis, pii, rec_status),
    )


def R(src, tx, city, pt, sub, bhk, price, day, state="Rajasthan"):
    return (src, tx, city, state, pt, sub, bhk, str(price), day)


def good_rows(day="2026-11-26"):
    rows = [
        R("MagicBricks", "Sale", "Jaipur", "Residential", "Apartment", "3.0", p, day)
        for p in (5e6, 6e6, 7e6, 8e6, 9e6)
    ]
    rows += [
        R("MagicBricks", "Sale", "Jaipur", "Residential", "Villa", "3.0", p, day)
        for p in (2e7, 21e6, 22e6, 23e6, 24e6)
    ]
    rows += [
        R("MagicBricks", "Rent", "Jaipur", "Residential", "Apartment", "2.0", 20000 + i, day)
        for i in range(4)
    ]  # under the floor
    rows += [
        R("MagicBricks", "Sale", "Jaipur", "Residential", "Apartment", "3.0", 1, day)
    ]  # 1 rupee: out of bounds
    return rows


def summary(pg, drop):
    return {
        (r[0], r[1], r[2], r[3], r[4], r[5], str(r[6])): r
        for r in pg.execute(
            "SELECT source_platform, city, transaction_type, property_type, sub_type, bedrooms, as_of, n, price_median FROM ext_macpc.city_listing_summary WHERE drop_id = %s",
            (drop,),
        ).fetchall()
    }


def test_slices_by_sub_type_with_a_labelled_mix_and_a_floor(pg):
    stage(pg, "intake_t1", "t1", good_rows())
    merge_city_listings(pg, "intake_t1", "t1")
    s = summary(pg, "t1")
    assert (
        s[("MagicBricks", "Jaipur", "Sale", "Residential", "Apartment", "3", "2026-11-26")][7] == 5
    )  # the 1-rupee listing is not counted
    assert (
        s[("MagicBricks", "Jaipur", "Sale", "Residential", "Villa", "3", "2026-11-26")][8]
        == 22_000_000
    )
    assert (
        s[("MagicBricks", "Jaipur", "Sale", "Residential", "all", "3", "2026-11-26")][7] == 10
    )  # the mix is its own labelled row
    assert not any(k[2] == "Rent" for k in s)  # 4 rentals < 5


def test_two_capture_dates_and_two_sources_stay_separate(pg):
    rows = good_rows("2026-11-26") + good_rows("2026-11-27")[:10]
    rows += [
        R(
            "SquareYards",
            "Sale",
            "Jaipur",
            "Residential",
            "Apartment",
            "3.0",
            4e6 + i * 1e5,
            "2026-11-27",
        )
        for i in range(5)
    ]
    stage(pg, "intake_t2", "t2", rows)
    merge_city_listings(pg, "intake_t2", "t2")
    s = summary(pg, "t2")
    a = ("MagicBricks", "Jaipur", "Sale", "Residential", "Apartment", "3")
    assert (
        a + ("2026-11-26",) in s and a + ("2026-11-27",) in s
    )  # never one row labelled with the newest date
    assert ("SquareYards", "Jaipur", "Sale", "Residential", "Apartment", "3", "2026-11-27") in s
    mixed = pg.execute(
        "SELECT count(*) FROM ext_macpc.city_listing_summary WHERE drop_id = 't2' AND sub_type = 'all' AND bedrooms = 'all' AND source_platform = 'MagicBricks'"
    ).fetchone()[0]
    assert mixed == 2  # one per capture date


def test_malformed_values_exclude_their_row_and_are_counted_not_fatal(pg):
    rows = good_rows()
    rows += [
        R("MagicBricks", "Sale", "Jaipur", "Residential", "Apartment", "three", "9e6", "2026-11-26")
    ]  # bad price + bad bedrooms
    rows += [
        R("MagicBricks", "Sale", "Jaipur", "Residential", "Apartment", "3.0", 7e6, "2026-13-45")
    ]  # impossible date
    rows += [
        R("MagicBricks", "Sale", "Jaipur", "Residential", "Apartment", "3.0", 7e6, "not a date")
    ]
    rows += [
        R("MagicBricks", "Lease", "Jaipur", "Residential", "Apartment", "3.0", 7e6, "2026-11-26")
    ]  # unknown transaction type
    rows += [
        R("MagicBricks", "Sale", "Jaipur", "Residential", "Apartment", "3.0", 9e10, "2026-13-45")
    ]  # BOTH defects: counted once, as invalid
    stage(pg, "intake_t3", "t3", rows)
    merge_city_listings(pg, "intake_t3", "t3")
    tot, used, oob, bad = pg.execute(
        "SELECT sum(rows_total), sum(rows_used), sum(rows_out_of_bounds), sum(rows_invalid) FROM ext_macpc.city_listing_coverage WHERE drop_id = 't3'"
    ).fetchone()
    assert (
        (tot, oob) == (len(rows), 1) and bad == 5 and used + oob + bad == tot
    )  # a partition: no row counted twice
    assert (
        pg.execute(
            "SELECT count(*) FROM ext_macpc.city_listing_summary WHERE drop_id = 't3' AND transaction_type NOT IN ('Sale','Rent')"
        ).fetchone()[0]
        == 0
    )


@pytest.mark.parametrize(
    "kw,why",
    [
        ({"status": "received"}, "is received"),
        ({"cls": "reference"}, "not city_listings"),
        ({"basis": "family"}, "not shape"),
        ({"pii": "{seller}"}, "privacy"),
        ({"loaded": 1}, "differ"),
        ({"rec_status": "row_mismatch"}, "receipt status"),
    ],
)
def test_publication_is_gated_on_the_recorded_drop_and_receipt(pg, kw, why):
    stage(pg, "intake_g1", "g1", good_rows(), **kw)
    with pytest.raises(ValueError, match=why):
        merge_city_listings(pg, "intake_g1", "g1")
    assert (
        pg.execute(
            "SELECT count(*) FROM ext_macpc.city_listing_summary WHERE drop_id = 'g1'"
        ).fetchone()[0]
        == 0
    )


def test_a_drop_cannot_publish_another_drops_schema_or_an_unrecorded_one(pg):
    stage(pg, "intake_o1", "o1", good_rows())
    stage(pg, "intake_o2", "o2", good_rows())
    with pytest.raises(ValueError, match="owns schema"):
        merge_city_listings(pg, "intake_o2", "o1")
    pg.execute('CREATE SCHEMA "intake_rogue"')
    with pytest.raises(ValueError, match="no recorded drop"):
        merge_city_listings(pg, "intake_rogue", "rogue")
    with pytest.raises(ValueError):
        merge_city_listings(pg, "published", "o1")


def test_replaying_an_older_drop_adds_its_history_never_overrides_a_newer_delivery_and_a_rerun_is_idempotent(pg):
    stage(pg, "intake_n1", "newer", good_rows("2026-11-28"))
    stage(pg, "intake_o1x", "older", good_rows("2026-11-26"))
    first = merge_city_listings(pg, "intake_n1", "newer")
    merge_city_listings(pg, "intake_o1x", "older")  # replayed after the newer one
    owners = {str(r[0]): r[1] for r in pg.execute("SELECT as_of, max(drop_id) FROM published.city_listing_summary GROUP BY as_of").fetchall()}
    assert owners == {"2026-11-28": "newer", "2026-11-26": "older"}  # both captures are public, each from its own delivery
    assert (
        pg.execute("SELECT as_of FROM published.dataset_catalog WHERE id = 'city_listing_summary'").fetchone()[0].isoformat() == "2026-11-28"
    )  # the catalog states the newest capture
    assert merge_city_listings(pg, "intake_n1", "newer") == first
    assert pg.execute("SELECT count(*) FROM ext_macpc.city_listing_summary WHERE drop_id = 'newer'").fetchone()[0] == first
    cat = pg.execute("SELECT view_name, source, geo_keys, caveats FROM published.dataset_catalog WHERE id = 'city_listing_summary'").fetchone()
    assert cat[0] == "city_listing_summary" and "MagicBricks" in cat[1] and set(cat[2]) == {"state", "city"} and "not portal coverage" in cat[3]


def test_same_named_cities_in_two_states_do_not_collide(pg):
    rows = good_rows() + [
        R(
            "MagicBricks",
            "Sale",
            "Jaipur",
            "Residential",
            "Apartment",
            "3.0",
            3e6 + i,
            "2026-11-26",
            state="Other State",
        )
        for i in range(5)
    ]
    stage(pg, "intake_c1", "c1", rows)
    merge_city_listings(pg, "intake_c1", "c1")
    assert (
        pg.execute(
            "SELECT count(DISTINCT state) FROM ext_macpc.city_listing_summary WHERE drop_id = 'c1' AND city = 'Jaipur'"
        ).fetchone()[0]
        == 2
    )


def test_a_second_batch_with_other_cities_adds_cities_and_replaces_none(pg):
    """2026-11-30: batch 2 (Delhi ...) is its own drop and its own staged table; visitors see BOTH batches."""
    delhi = [R("MagicBricks", "Sale", "Delhi", "Residential", "Apartment", "3.0", 9e6 + i * 1e5, "2026-11-28", state="Delhi") for i in range(6)]
    stage(pg, "intake_b1", "b1", good_rows("2026-11-27"))
    stage(pg, "intake_b2", "b2", delhi, table="listings_second_cities")
    merge_city_listings(pg, "intake_b1", "b1")
    merge_city_listings(pg, "intake_b2", "b2")
    cities = {r[0]: r[1] for r in pg.execute("SELECT city, max(drop_id) FROM published.city_listing_summary GROUP BY city").fetchall()}
    assert cities == {"Jaipur": "b1", "Delhi": "b2"}  # the newer batch did not hide the older batch's city
    cov = {r[0] for r in pg.execute("SELECT DISTINCT city FROM published.city_listing_coverage").fetchall()}
    assert cov == {"Jaipur", "Delhi"}
    title, src = pg.execute("SELECT title, source FROM published.dataset_catalog WHERE id = 'city_listing_summary'").fetchone()
    assert "(2 cities)" in title and "b1" in src and "b2" in src


def test_every_capture_date_accumulates_and_only_a_redelivery_of_the_same_date_replaces(pg):
    """The same city on a NEW capture date is added (history deepens); the same city and date delivered again replaces that date only."""
    day1 = good_rows("2026-11-26")
    day2 = [R("MagicBricks", "Sale", "Jaipur", "Residential", "Apartment", "3.0", 5e6 + i * 1e5, "2026-11-29") for i in range(6)]
    redo1 = [R("MagicBricks", "Sale", "Jaipur", "Residential", "Apartment", "3.0", 7e6 + i * 1e5, "2026-11-26") for i in range(5)]
    stage(pg, "intake_a1", "a1", day1)
    stage(pg, "intake_a2", "a2", day2)
    for d in ("a1", "a2"):
        merge_city_listings(pg, f"intake_{d}", d)
    dates = {str(r[0]) for r in pg.execute("SELECT DISTINCT as_of FROM published.city_listing_summary").fetchall()}
    assert dates == {"2026-11-26", "2026-11-29"}  # nothing from the older capture is hidden by the newer one
    stage(pg, "intake_a3", "a3", redo1)  # the 26 Nov capture delivered again, later
    merge_city_listings(pg, "intake_a3", "a3")
    owners = {str(r[0]): r[1] for r in pg.execute("SELECT as_of, max(drop_id) FROM published.city_listing_summary GROUP BY as_of").fetchall()}
    assert owners == {"2026-11-26": "a3", "2026-11-29": "a2"}  # only the re-delivered date moved to the newer drop
    med = pg.execute("SELECT price_median FROM published.city_listing_summary WHERE as_of = '2026-11-26' AND sub_type = 'Apartment' AND bedrooms = '3'").fetchone()[0]
    assert med == 7_200_000  # the redelivered slice, not a sum of both deliveries


def test_a_drop_with_no_known_city_table_is_refused(pg):
    stage(pg, "intake_x1", "x1", good_rows(), table="listings_mystery")
    with pytest.raises(ValueError, match="exactly one"):
        merge_city_listings(pg, "intake_x1", "x1")
