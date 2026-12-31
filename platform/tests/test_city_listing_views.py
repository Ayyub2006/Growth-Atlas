"""The city listing views must evaluate their owner list once (migration 0068); inlined, a state+city filter re-ran it per row and timed out."""

import pytest


@pytest.mark.parametrize("view", ["city_listing_summary", "city_listing_coverage"])
def test_owner_cte_is_materialized(pg, view):
    sql = pg.execute("SELECT pg_get_viewdef(%s::regclass)", (f"published.{view}",)).fetchone()[0]
    assert "AS MATERIALIZED" in sql.upper(), f"{view} must keep WITH own AS MATERIALIZED"
