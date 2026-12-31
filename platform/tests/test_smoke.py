def test_postgis_available(db):
    version = db.execute("SELECT PostGIS_Version()").fetchone()[0]
    assert version.startswith("3.4")
