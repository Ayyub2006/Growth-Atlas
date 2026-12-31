"""Gujarat listings adapter: dedupe by source-native listing id (newest observation), source/date separation, coverage as a partition, gated."""

import pytest

from atlas_platform.intake.merge_gujarat import TABLES, merge_gujarat_listings

COLS = "(source_id text, listing_type text, listing_id_native text, listing_key text, city text, property_type text, segment text, price_inr text, observed_at text)"


def stage(
    pg,
    schema,
    drop_id,
    rows_by_table,
    *,
    status="staged",
    cls="listings_latest",
    basis="shape",
    pii="{}",
    tables=TABLES,
):
    pg.execute(f'CREATE SCHEMA "{schema}"')
    pg.execute(
        "INSERT INTO intake.drop (id, source, staging_schema, status) VALUES (%s, 'macpc', %s, %s)",
        (drop_id, schema, status),
    )
    for t in tables:  # every staged table of the drop exists (the merge reads those present); most are empty
        pg.execute(f'CREATE TABLE "{schema}"."{t}" {COLS}')
        rows = rows_by_table.get(t, [])
        for r in rows:
            pg.execute(f'INSERT INTO "{schema}"."{t}" VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s)', r)
        pg.execute(
            "INSERT INTO intake.receipt (drop_id, table_name, staging_table, file_sha256, bytes, rows_expected, rows_loaded, classified_as, match_basis, pii_columns, columns, status) "
            "VALUES (%s, %s, %s, 'abc', 1, %s, %s, %s, %s, %s, '[]', 'ok')",
            (drop_id, t, t, len(rows), len(rows), cls, basis, pii),
        )


def R(src, tx, lid, key, city, pt, price, ts, seg="residential"):
    return (src, tx, lid, key, city, pt, seg, str(price), ts)


MB_SALE = "listings_magicbricks_sale_gujarat_latest"
MB_RENT = "listings_magicbricks_rent_gujarat_latest"
D25, D26 = "2026-11-25 10:00:00+00", "2026-11-26 10:00:00+00"


def rows_good():
    out = []
    for i in range(
        6
    ):  # six distinct flats; each is seen on two search pages (two keys) and on both days
        out.append(
            R(
                "magicbricks",
                "sale",
                f"L{i}",
                f"k{i}a",
                "ahmedabad",
                "flat",
                5_000_000 + i * 1_000_000,
                D25,
            )
        )
        out.append(
            R(
                "magicbricks",
                "sale",
                f"L{i}",
                f"k{i}b",
                "ahmedabad",
                "flat",
                5_000_000 + i * 1_000_000,
                D26,
            )
        )
    return out


def summary(pg, drop):
    return {
        (r[0], r[1], r[2], r[3], r[4], str(r[5])): r
        for r in pg.execute(
            "SELECT source_platform, city, transaction_type, property_type, 'x', as_of, n, price_median FROM ext_macpc.gujarat_listing_summary WHERE drop_id = %s AND segment = 'residential'",
            (drop,),
        ).fetchall()
    }


def test_repeats_of_a_listing_id_count_once_with_its_newest_capture_date(pg):
    stage(pg, "intake_g1", "g1", {MB_SALE: rows_good()})
    merge_gujarat_listings(pg, "intake_g1", "g1")
    s = summary(pg, "g1")
    flat = s[("MagicBricks", "Ahmedabad", "Sale", "flat", "x", "2026-11-26")]
    assert flat[6] == 6  # 12 delivered rows are 6 listings, all counted on their newest day
    assert (
        "MagicBricks",
        "Ahmedabad",
        "Sale",
        "flat",
        "x",
        "2026-11-25",
    ) not in s  # nothing is counted twice, no stale-day cohort
    assert s[("MagicBricks", "Ahmedabad", "Sale", "all", "x", "2026-11-26")][6] == 6
    cov = pg.execute(
        "SELECT rows_total, duplicates_removed, listings, rows_used, rows_out_of_bounds, rows_invalid FROM ext_macpc.gujarat_listing_coverage WHERE drop_id = 'g1'"
    ).fetchone()
    assert (
        cov == (12, 6, 6, 6, 0, 0)
        and cov[1] + cov[2] == cov[0]
        and cov[3] + cov[4] + cov[5] == cov[2]
    )  # a partition


def test_newest_observation_wins_deterministically_and_ties_break_on_listing_key(pg):
    rows = [
        R("magicbricks", "sale", f"M{i}", f"a{i}", "surat", "flat", 4_000_000, D25)
        for i in range(5)
    ]
    rows += [
        R("magicbricks", "sale", f"M{i}", f"b{i}", "surat", "flat", 6_000_000, D26)
        for i in range(5)
    ]  # the same ids, newer, repriced
    rows += [
        R("magicbricks", "sale", "T0", "ka", "surat", "flat", 1_000_000, D26),
        R("magicbricks", "sale", "T0", "kb", "surat", "flat", 2_000_000, D26),
    ]
    stage(pg, "intake_g2", "g2", {MB_SALE: rows})
    merge_gujarat_listings(pg, "intake_g2", "g2")
    s = summary(pg, "g2")
    assert (
        s[("MagicBricks", "Surat", "Sale", "flat", "x", "2026-11-26")][7] == 6_000_000
    )  # the repriced observations, not the old price
    merge_gujarat_listings(pg, "intake_g2", "g2")  # rerun: same rows, same choice
    assert summary(pg, "g2") == s


def test_sources_and_transactions_stay_separate_and_malformed_rows_are_counted_not_fatal(pg):
    sale = [
        R("magicbricks", "sale", f"S{i}", f"s{i}", "rajkot", "flat", 3_000_000 + i, D26)
        for i in range(5)
    ]
    sale += [
        R("magicbricks", "sale", "X1", "x1", "rajkot", "flat", 1, D26),
        R("magicbricks", "sale", "X2", "x2", "rajkot", "flat", "9e10", "not a date"),
        R("magicbricks", "Lease", "X3", "x3", "rajkot", "flat", 3_000_000, D26),
    ]
    rent = [
        R("magicbricks", "rent", f"R{i}", f"r{i}", "rajkot", "flat", 20_000 + i, D26)
        for i in range(5)
    ]
    sy = [
        R("squareyards", "sale", f"Y{i}", f"y{i}", "rajkot", "flat", 2_000_000 + i, D26)
        for i in range(5)
    ]
    stage(
        pg,
        "intake_g3",
        "g3",
        {MB_SALE: sale, MB_RENT: rent, "listings_squareyards_sale_gujarat_latest": sy},
    )
    merge_gujarat_listings(pg, "intake_g3", "g3")
    s = summary(pg, "g3")
    assert ("MagicBricks", "Rajkot", "Sale", "flat", "x", "2026-11-26") in s and (
        "MagicBricks",
        "Rajkot",
        "Rent",
        "flat",
        "x",
        "2026-11-26",
    ) in s
    assert ("SquareYards", "Rajkot", "Sale", "flat", "x", "2026-11-26") in s
    cov = {
        r[0]: r
        for r in pg.execute(
            "SELECT transaction_type, rows_total, listings, rows_used, rows_out_of_bounds, rows_invalid FROM ext_macpc.gujarat_listing_coverage WHERE drop_id = 'g3' AND source_platform = 'MagicBricks'"
        ).fetchall()
    }
    sale_cov = cov["Sale"]
    assert (
        sale_cov[3] == 5
        and sale_cov[4] == 1
        and sale_cov[5] == 1
        and sale_cov[3] + sale_cov[4] + sale_cov[5] == sale_cov[2]
    )  # 1 rupee: oob; bad date: invalid
    assert "Other" in cov  # the unknown transaction type is reported, never summarised


@pytest.mark.parametrize(
    "kw,why",
    [
        ({"status": "received"}, "is received"),
        ({"cls": "reference"}, "not listings_latest"),
        ({"basis": "family"}, "not shape"),
        ({"pii": "{seller_name}"}, "privacy"),
    ],
)
def test_publication_is_gated_on_every_tables_receipt(pg, kw, why):
    stage(pg, "intake_g4", "g4", {MB_SALE: rows_good()}, **kw)
    with pytest.raises(ValueError, match=why):
        merge_gujarat_listings(pg, "intake_g4", "g4")
    assert (
        pg.execute(
            "SELECT count(*) FROM ext_macpc.gujarat_listing_summary WHERE drop_id = 'g4'"
        ).fetchone()[0]
        == 0
    )


def test_catalog_row_and_published_views_state_source_date_and_dedupe(pg):
    stage(pg, "intake_g5", "g5", {MB_SALE: rows_good()})
    merge_gujarat_listings(pg, "intake_g5", "g5")
    cat = pg.execute(
        "SELECT view_name, source, as_of, caveats, geo_keys FROM published.dataset_catalog WHERE id = 'gujarat_listing_summary'"
    ).fetchone()
    assert (
        cat[0] == "gujarat_listing_summary"
        and "MagicBricks" in cat[1]
        and str(cat[2]) == "2026-11-26"
    )
    assert (
        "newest observation" in cat[3]
        and "12 delivered rows" in cat[3]
        and "6 source-deduplicated listings" in cat[3]
        and "not unique properties" in cat[3]
        and set(cat[4]) == {"state", "city"}
    )
    assert pg.execute("SELECT count(*) FROM published.gujarat_listing_summary").fetchone()[0] > 0
    assert pg.execute("SELECT count(*) FROM published.gujarat_listing_coverage").fetchone()[0] == 1


def test_listings_without_an_id_stay_distinct_and_are_counted_invalid_not_duplicates(pg):
    sy = [
        R("squareyards", "sale", "", f"nk{i}", "surat", "flat", 3_000_000 + i, D26)
        for i in range(7)
    ]  # 7 different adverts, no listing id
    sy += [
        R("squareyards", "sale", f"Z{i}", f"z{i}a", "surat", "flat", 3_100_000 + i, D26)
        for i in range(5)
    ]
    sy += [
        R("squareyards", "sale", f"Z{i}", f"z{i}b", "surat", "flat", 3_100_000 + i, D25)
        for i in range(5)
    ]  # real repeats
    stage(pg, "intake_g6", "g6", {"listings_squareyards_sale_gujarat_latest": sy})
    merge_gujarat_listings(pg, "intake_g6", "g6")
    cov = pg.execute(
        "SELECT rows_total, duplicates_removed, listings, rows_used, rows_invalid FROM ext_macpc.gujarat_listing_coverage WHERE drop_id = 'g6'"
    ).fetchone()
    assert cov == (
        17,
        5,
        12,
        5,
        7,
    )  # only the 5 real repeats are duplicates; the 7 id-less rows are invalid, none collapsed


def test_commercial_sale_is_a_sale_and_source_labels_are_clean_with_transaction_and_segment_separate(
    pg,
):
    com = [
        R(
            "magicbricks_commercial",
            "commercial_sale",
            f"C{i}",
            f"c{i}",
            "vadodara",
            "shop",
            9_000_000 + i,
            D26,
            seg="commercial",
        )
        for i in range(5)
    ]
    rent = [
        R("magicbricks_rent", "rent", f"E{i}", f"e{i}", "vadodara", "flat", 15_000 + i, D26)
        for i in range(5)
    ]
    stage(
        pg,
        "intake_g7",
        "g7",
        {"listings_magicbricks_commercial_gujarat_latest": com, MB_RENT: rent},
    )
    merge_gujarat_listings(pg, "intake_g7", "g7")
    rows = pg.execute(
        "SELECT source_platform, transaction_type, segment, property_type, n FROM ext_macpc.gujarat_listing_summary WHERE drop_id = 'g7' AND property_type <> 'all' ORDER BY 2"
    ).fetchall()
    assert rows == [
        ("MagicBricks", "Rent", "residential", "flat", 5),
        ("MagicBricks", "Sale", "commercial", "shop", 5),
    ]  # no magicbricks_rent / _commercial labels
    assert (
        pg.execute(
            "SELECT count(*) FROM ext_macpc.gujarat_listing_coverage WHERE drop_id = 'g7' AND rows_invalid > 0"
        ).fetchone()[0]
        == 0
    )


def test_drop_status_moves_to_merged_and_the_receipts_carry_the_count(pg):
    stage(pg, "intake_g8", "g8", {MB_SALE: rows_good()})
    assert pg.execute("SELECT status FROM intake.drop WHERE id = 'g8'").fetchone()[0] == "staged"
    merge_gujarat_listings(pg, "intake_g8", "g8")
    assert pg.execute("SELECT status FROM intake.drop WHERE id = 'g8'").fetchone()[0] == "merged"
    notes = {
        r[0]
        for r in pg.execute(
            "SELECT note FROM intake.receipt WHERE drop_id = 'g8' AND note LIKE 'merged gujarat_listing_summary:%'"
        ).fetchall()
    }
    assert len(notes) == 1 and "published drops: g8" in next(iter(notes))


def test_coverage_is_at_the_same_grain_as_the_cards_residential_and_commercial_are_separate(pg):
    res = [
        R("magicbricks", "sale", f"A{i}", f"a{i}", "ahmedabad", "flat", 5_000_000 + i, D26)
        for i in range(6)
    ]
    com = [
        R(
            "magicbricks_commercial",
            "commercial_sale",
            f"B{i}",
            f"b{i}",
            "ahmedabad",
            "shop",
            9_000_000 + i,
            D26,
            seg="commercial",
        )
        for i in range(8)
    ]
    com += [
        R(
            "magicbricks_commercial",
            "commercial_sale",
            "B-bad",
            "bb",
            "ahmedabad",
            "shop",
            2,
            D26,
            seg="commercial",
        )
    ]  # out of bounds, commercial only
    stage(
        pg, "intake_g9", "g9", {MB_SALE: res, "listings_magicbricks_commercial_gujarat_latest": com}
    )
    merge_gujarat_listings(pg, "intake_g9", "g9")
    cov = {
        r[0]: r[1:]
        for r in pg.execute(
            "SELECT segment, rows_total, listings, rows_used, rows_out_of_bounds, rows_invalid FROM published.gujarat_listing_coverage WHERE drop_id = 'g9' AND city = 'Ahmedabad' AND transaction_type = 'Sale'"
        ).fetchall()
    }
    assert cov["residential"] == (
        6,
        6,
        6,
        0,
        0,
    )  # a residential card's denominator contains no commercial advert
    assert cov["commercial"] == (9, 9, 8, 1, 0)


def test_a_delta_drop_with_only_some_listing_tables_merges_and_adds_to_the_published_set(pg):
    """2026-11-30: the v6.2 delta carried only MagicBricks tables. A drop merges the tables it has; imports accumulate rather than refuse."""
    mb = (MB_SALE, MB_RENT)
    full = [R("magicbricks_sale", "sale", f"a{i}", f"ka{i}", "surat", "flat", 6_000_000 + i * 100_000, D25) for i in range(6)]
    delta = [R("magicbricks_sale", "sale", f"b{i}", f"kb{i}", "rajkot", "flat", 5_000_000 + i * 100_000, D26) for i in range(6)]
    stage(pg, "intake_gfull", "gfull", {MB_SALE: full})
    stage(pg, "intake_gdelta", "gdelta", {MB_SALE: delta}, tables=mb)  # two of the seven tables only
    merge_gujarat_listings(pg, "intake_gfull", "gfull")
    merge_gujarat_listings(pg, "intake_gdelta", "gdelta")
    cities = {r[0] for r in pg.execute("SELECT DISTINCT city FROM published.gujarat_listing_summary").fetchall()}
    assert cities == {"Surat", "Rajkot"}  # the partial delta added Rajkot and hid nothing


def test_a_drop_with_no_listing_table_is_refused(pg):
    stage(pg, "intake_gnone", "gnone", {}, tables=())
    with pytest.raises(ValueError, match="none of the Gujarat listing tables"):
        merge_gujarat_listings(pg, "intake_gnone", "gnone")
