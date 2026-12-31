import pytest

from atlas_engine.delivery import dataset_for, last_watermark, mark_drop, record_delivery


@pytest.mark.parametrize(
    ("name", "expected"),
    [
        (
            "listings_magicbricks_sale_gujarat_observations_2026-11-26.csv",
            ("listings:magicbricks", "id"),
        ),
        (
            "listings_magicbricks_rent_gujarat_observations_2026-11-26.csv",
            ("listings:magicbricks_rent", "id"),
        ),
        (
            "listings_magicbricks_commercial_gujarat_observations_2026-11-26.csv",
            ("listings:magicbricks_commercial", "id"),
        ),
        (
            "listings_squareyards_sale_gujarat_observations_2026-11-26.csv",
            ("listings:squareyards", "id"),
        ),
        (
            "listings_proptiger_sale_projects_gujarat_observations_2026-11-26.csv",
            ("listings:proptiger", "id"),
        ),
        (
            "listings_indiaproperty_sale_gujarat_observations_2026-11-26.csv",
            ("listings:indiaproperty", "id"),
        ),
        (
            "listings_squareyards_rent_gujarat_observations_2026-11-26.csv",
            ("listings:squareyards_rent", "id"),
        ),
        (
            "listings_squareyards_projects_sale_projects_gujarat_observations_2026-11-26.csv",
            ("listings:squareyards_projects", "id"),
        ),
        (
            "listings_houssed_sale_gujarat_observations_2026-11-26.csv",
            ("listings:houssed", "id"),
        ),
        (
            "places_listing_place_gujarat_2026-11-26.csv",
            None,
        ),  # the place layer is rebuilt, always delivered in full
        ("context_auda_gujarat_2026-11-26.csv", ("context:auda", "observed_at")),
        ("gujrera_projects_gujarat_2026-11-26.csv", ("gujrera_projects", "projected_at")),
        ("jantri_rates_gujarat_2026-11-26.csv", ("jantri_rates", "observed_at")),
        (
            "listings_magicbricks_sale_gujarat_latest_2026-11-26.csv",
            None,
        ),  # the latest files are views of the observations
        ("MANIFEST.json", None),
    ],
)
def test_each_drop_file_maps_to_one_dataset_and_its_watermark_column(name, expected):
    assert dataset_for(name) == expected


def test_a_delivered_drop_is_marked_with_the_largest_watermark_per_dataset(
    database_url, schema_name, db, tmp_path
):
    import psycopg

    (tmp_path / "listings_squareyards_sale_gujarat_observations_2026-11-26.csv").write_text(
        "id,title\n5,a\n17,b\n9,c\n"
    )
    (tmp_path / "context_auda_gujarat_2026-11-26.csv").write_text(
        "page_url,observed_at\nx,2026-11-25T10:00:00+00:00\ny,2026-11-25T12:00:00+00:00\n"
    )
    (tmp_path / "MANIFEST.json").write_text("{}")
    with psycopg.connect(database_url, options=f"-c search_path={schema_name}") as conn:
        assert last_watermark(conn, "listings:squareyards") is None
        marked = mark_drop(conn, tmp_path, "data-drop-2026-11-26")
        assert {m[0]: m[1] for m in marked} == {
            "listings:squareyards": "17",
            "context:auda": "2026-11-25T12:00:00+00:00",
        }
        assert last_watermark(conn, "listings:squareyards") == "17"
        record_delivery(
            conn, "data-drop-2026-11-27", "listings:squareyards", "40", 3, "sha", "f.csv"
        )
        conn.commit()
        assert last_watermark(conn, "listings:squareyards") == "40"  # the latest delivery wins
        mark_drop(conn, tmp_path, "data-drop-2026-11-26")  # marking again is idempotent
        assert last_watermark(conn, "listings:squareyards") == "40"


def test_export_refuses_a_stale_gujrera_projection():
    from atlas_engine.delivery import ProjectionStale, assert_projection_current

    assert_projection_current(done=9856, projected=9856)  # current: fine
    assert_projection_current(done=9856, projected=9840)  # a handful of unusable pages is tolerated
    with pytest.raises(ProjectionStale, match="project-gujrera"):
        assert_projection_current(done=9856, projected=3856)
