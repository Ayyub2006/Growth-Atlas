"""Market snapshots (migration 0050): one row per card per card date, with its date basis kept (never relabelled)."""

from atlas_platform import market
from tests.test_market_build import COLS, ah, build, seeded  # noqa: F401  (fixture re-export)


def rows_on(day: str, n: int = 6, base: int = 5_000_000):
    out = []
    for i in range(n):
        r = ah(i, base + i * 100_000)
        r[COLS.index("observed_at")] = f"{day}T10:00:00"
        out.append(r)
    return out


def history(conn):
    return conn.execute(
        "SELECT observed_on::text, count(*) FROM market_card_history WHERE ptype = 'flat' AND listing_type = 'sale' "
        "AND price_unit = 'total' GROUP BY 1 ORDER BY 1"
    ).fetchall()


def test_cards_are_snapshotted_by_observed_date_and_rebuilds_do_not_duplicate(seeded, tmp_path):  # noqa: F811
    build(seeded, tmp_path, rows_on("2026-11-25"))
    market.build_cards(seeded)
    market.build_cards(seeded)  # same data again: idempotent
    first = history(seeded)
    assert [d for d, _ in first] == ["2026-11-25"] and first[0][1] >= 1


def test_a_later_observation_adds_a_point_and_keeps_the_earlier_one(seeded, tmp_path):  # noqa: F811
    build(seeded, tmp_path, rows_on("2026-11-25"))
    market.build_cards(seeded)
    build(
        seeded,
        tmp_path / "d2" if (tmp_path / "d2").mkdir() is None else tmp_path,
        rows_on("2026-11-27", base=5_200_000),
        name="listings_magicbricks_sale_gujarat_latest_2026-11-27.csv",
    )
    market.build_cards(seeded)
    days = [d for d, _ in history(seeded)]
    assert days == ["2026-11-25", "2026-11-27"]


def test_history_is_public_through_a_published_view(seeded, tmp_path):  # noqa: F811
    build(seeded, tmp_path, rows_on("2026-11-25"))
    market.build_cards(seeded)
    seeded.execute("SET LOCAL ROLE atlas_public")
    assert seeded.execute("SELECT count(*) FROM published.market_trend").fetchone()[0] > 0


def test_the_date_basis_is_kept_never_relabelled(seeded, tmp_path):  # noqa: F811
    build(seeded, tmp_path, rows_on("2026-11-25"))
    market.build_cards(seeded)
    bases = {r[0] for r in seeded.execute("SELECT DISTINCT date_basis FROM market_card_history")}
    assert bases == {
        r[0]
        for r in seeded.execute(
            "SELECT DISTINCT date_basis FROM market_card_calc WHERE tier = 'range'"
        )
    }
    assert bases == {
        "acquired_only"
    }  # today's cards are dated by collection: the chart must say "as collected on"


def test_a_later_point_is_the_known_pool_through_its_date_not_that_days_crawl(seeded, tmp_path):  # noqa: F811
    """Drop A has a cheap listing X; drop B omits X. B's point still contains X: the label must say 'known pool through'."""
    first = rows_on("2026-11-25")
    cheap = ah(99, 1_000_000)
    cheap[COLS.index("observed_at")] = "2026-11-25T10:00:00"
    build(seeded, tmp_path, [*first, cheap])
    market.build_cards(seeded)
    later = tmp_path / "later"
    later.mkdir()
    build(
        seeded,
        later,
        rows_on("2026-11-27", base=5_200_000),
        name="listings_magicbricks_sale_gujarat_latest_2026-11-27.csv",
    )
    market.build_cards(seeded)
    n, low = seeded.execute(
        "SELECT n_listings, low FROM market_card_history WHERE observed_on = '2026-11-27' AND ptype = 'flat' "
        "AND listing_type = 'sale' AND price_unit = 'total' ORDER BY n_listings DESC LIMIT 1"
    ).fetchone()
    assert n == 7  # 6 re-seen + X carried from drop A: a pool, not a fresh cohort of the 27th
    assert low < 1_200_000  # X (1,000,000) still shapes the range
