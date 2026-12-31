"""Listing-level fields -> aggregate-only detail datasets (size and price per sq ft, locality, facets). Aggregates only; floors; privacy; bounds."""

from atlas_platform.intake.merge import merge_city_listings

COLS = (
    "(property_id text, source_platform text, transaction_type text, city text, state text, property_type text, sub_type text, bedrooms text, "
    "price_inr text, as_of_date text, locality text, area_sqft text, latitude text, longitude text, seller_type text, transaction_nature text, "
    "possession_status text, furnishing_status text, seller_name text)"
)


def stage(pg, schema, drop_id, rows, table="listings_second_cities"):
    pg.execute(f'CREATE SCHEMA "{schema}"')
    pg.execute(f'CREATE TABLE "{schema}"."{table}" {COLS}')
    for i, r in enumerate(rows):
        pg.execute(f'INSERT INTO "{schema}"."{table}" VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)', (str(i), *r))
    pg.execute("INSERT INTO intake.drop (id, source, staging_schema, status) VALUES (%s, 'macpc', %s, 'staged')", (drop_id, schema))
    pg.execute(
        "INSERT INTO intake.receipt (drop_id, table_name, staging_table, file_sha256, bytes, rows_expected, rows_loaded, classified_as, match_basis, pii_columns, columns, status) "
        "VALUES (%s, %s, %s, 'abc', 1, %s, %s, 'city_listings', 'shape', '{}', '[]', 'ok')", (drop_id, table, table, len(rows), len(rows)))


def L(src="SquareYards", tx="Sale", city="Delhi", sub="Apartment", bhk="2.0", price=10_000_000, area=1000, loc="Saket", lat="28.52", lon="77.21",
      seller="Broker", nature="Resale", poss="Ready To Move", furn="Semi-Furnished", day="2026-11-28", name="A Seller"):
    return (src, tx, city, "Delhi", "Residential", sub, bhk, str(price), day, loc, str(area), lat, lon, seller, nature, poss, furn, name)


def rows_saket(n=6):
    return [L(price=10_000_000 + i * 1_000_000, area=1000) for i in range(n)]  # 10,000 .. 15,000 per sq ft


def q(pg, sql, *p):
    return pg.execute(sql, p).fetchall()


def test_locality_summary_has_price_per_sqft_median_geo_and_a_floor(pg):
    stage(pg, "intake_d1", "d1", rows_saket() + [L(loc="Tiny Colony") for _ in range(4)])  # 4 < 5: no row
    merge_city_listings(pg, "intake_d1", "d1")
    r = q(pg, "SELECT locality, n, psf_median, lat, lon, geo_n FROM ext_macpc.city_locality_summary WHERE drop_id = 'd1'")
    assert [x[0] for x in r] == ["Saket"]
    assert (r[0][1], float(r[0][2])) == (6, 12_500.0)  # median of 10k..15k
    assert (float(r[0][3]), float(r[0][4]), r[0][5]) == (28.52, 77.21, 6)


def test_locality_names_fold_to_one_key_and_junk_localities_are_excluded(pg):
    rows = [L(loc="Greater Kailash I") for _ in range(3)] + [L(loc="Greater Kailash 1 New") for _ in range(3)]
    rows += [L(loc="New") for _ in range(8)] + [L(loc="Delhi") for _ in range(8)] + [L(loc="") for _ in range(8)]
    stage(pg, "intake_d2", "d2", rows)
    merge_city_listings(pg, "intake_d2", "d2")
    r = q(pg, "SELECT locality_key, n FROM ext_macpc.city_locality_summary WHERE drop_id = 'd2'")
    assert r == [("greater kailash 1", 6)]  # I == 1 == "1 New"; "New", the city's own name and blanks are not localities


def test_no_listing_id_seller_name_or_url_reaches_any_detail_table(pg):
    stage(pg, "intake_d3", "d3", rows_saket())
    merge_city_listings(pg, "intake_d3", "d3")
    cols = {x[0] for x in q(pg, "SELECT column_name FROM information_schema.columns WHERE table_schema = 'ext_macpc' AND table_name IN ('city_size_summary','city_locality_summary','city_facet')")}
    assert not ({"property_id", "seller_name", "url", "title", "address", "description", "contact_redacted", "image_url"} & cols)


def test_size_summary_by_type_and_bedrooms_with_area_and_price_per_sqft(pg):
    stage(pg, "intake_d4", "d4", rows_saket() + [L(sub="Builder Floor", price=5_000_000 + i, area=500) for i in range(5)])
    merge_city_listings(pg, "intake_d4", "d4")
    r = {(x[0], x[1]): x for x in q(pg, "SELECT sub_type, bedrooms, n, area_median, psf_median FROM ext_macpc.city_size_summary WHERE drop_id = 'd4' AND transaction_type = 'Sale'")}
    assert (r[("Apartment", "2")][2], float(r[("Apartment", "2")][3]), float(r[("Apartment", "2")][4])) == (6, 1000.0, 12_500.0)
    assert abs(float(r[("Builder Floor", "2")][4]) - 10_000.0) < 0.01
    assert r[("all", "all")][2] == 11  # the labelled mix


def test_listings_without_a_plausible_area_or_price_per_sqft_are_left_out_of_per_sqft_figures_only(pg):
    bad = [L(area=0), L(area=5), L(area=9_999_999), L(price=10_000_000, area=100_000)]  # 100 per sq ft: below the 500 floor
    stage(pg, "intake_d5", "d5", rows_saket() + bad)
    merge_city_listings(pg, "intake_d5", "d5")
    r = q(pg, "SELECT n, psf_median FROM ext_macpc.city_locality_summary WHERE drop_id = 'd5'")
    assert r[0][0] == 6 and float(r[0][1]) == 12_500.0
    cov = q(pg, "SELECT rows_used FROM ext_macpc.city_listing_coverage WHERE drop_id = 'd5'")
    assert cov[0][0] == 10  # the price summary still counts them: only the per-sq-ft figures leave them out


def test_facets_owner_broker_resale_new_possession_furnishing_are_normalised(pg):
    rows = [L(seller="Owner") for _ in range(5)] + [L(seller="Broker", nature="New Property", poss="Poss. by Dec '27", furn="Furnished") for _ in range(6)]
    rows += [L(seller="Seller Name Here", nature="", poss="Semi-Furnished", furn="N/A") for _ in range(3)]  # unknown values are not facets
    stage(pg, "intake_d6", "d6", rows)
    merge_city_listings(pg, "intake_d6", "d6")
    f = {(x[0], x[1], x[2]): x[3] for x in q(pg, "SELECT scope, facet, value, n FROM ext_macpc.city_facet WHERE drop_id = 'd6' AND transaction_type = 'Sale'")}
    assert f[("all", "seller", "Owner")] == 5 and f[("all", "seller", "Broker")] == 6
    assert f[("all", "nature", "New Property")] == 6 and f[("all", "nature", "Resale")] == 5
    assert f[("all", "possession", "Under construction")] == 6 and f[("all", "possession", "Ready to move")] == 5
    assert f[("all", "furnishing", "Furnished")] == 6
    assert {k[2] for k in f if k[1] == "seller"} == {"Owner", "Broker"}  # "Seller Name Here" is not a seller type
    assert not any(k[2] == "N/A" for k in f) and not any(k[1] == "possession" and k[2] == "Semi-Furnished" for k in f)


def test_published_views_accumulate_a_redelivered_day_replaces_only_that_slice(pg):
    stage(pg, "intake_d7", "d7", rows_saket())
    merge_city_listings(pg, "intake_d7", "d7")
    stage(pg, "intake_d8", "d8", [L(loc="Hauz Khas", price=20_000_000 + i) for i in range(6)])  # same source, city, tx, day: replaces the slice
    pg.execute("UPDATE intake.drop SET received_at = now() + interval '1 hour' WHERE id = 'd8'")
    merge_city_listings(pg, "intake_d8", "d8")
    r = q(pg, "SELECT locality FROM published.city_locality_summary WHERE city = 'Delhi'")
    assert [x[0] for x in r] == ["Hauz Khas"]


def test_a_table_without_the_detail_columns_still_merges_its_summaries(pg):
    pg.execute('CREATE SCHEMA "intake_d9"')
    pg.execute('CREATE TABLE "intake_d9".listings_other_cities (property_id text, source_platform text, transaction_type text, city text, state text, property_type text, sub_type text, bedrooms text, price_inr text, as_of_date text)')
    for i in range(6):
        pg.execute('INSERT INTO "intake_d9".listings_other_cities VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)', (str(i), "MagicBricks", "Sale", "Jaipur", "Rajasthan", "Residential", "Apartment", "3.0", "5000000", "2026-11-26"))
    pg.execute("INSERT INTO intake.drop (id, source, staging_schema, status) VALUES ('d9', 'macpc', 'intake_d9', 'staged')")
    pg.execute("INSERT INTO intake.receipt (drop_id, table_name, staging_table, file_sha256, bytes, rows_expected, rows_loaded, classified_as, match_basis, pii_columns, columns, status) VALUES ('d9','listings_other_cities','listings_other_cities','abc',1,6,6,'city_listings','shape','{}','[]','ok')")
    assert merge_city_listings(pg, "intake_d9", "d9") > 0
    assert q(pg, "SELECT count(*) FROM ext_macpc.city_locality_summary WHERE drop_id = 'd9'")[0][0] == 0


def test_the_third_batch_table_name_is_a_known_city_listings_table(pg):
    stage(pg, "intake_d10", "d10", rows_saket(), table="listings_third_cities")
    assert merge_city_listings(pg, "intake_d10", "d10") > 0
    assert q(pg, "SELECT count(*) FROM ext_macpc.city_locality_summary WHERE drop_id = 'd10'")[0][0] == 1
