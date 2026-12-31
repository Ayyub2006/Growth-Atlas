import io

import shapefile

from atlas_engine.reference.boundaries import state_districts


def _build():
    shp, shx, dbf = io.BytesIO(), io.BytesIO(), io.BytesIO()
    with shapefile.Writer(shp=shp, shx=shx, dbf=dbf, shapeType=shapefile.POLYGON) as w:
        w.field("DISTRICT", "C", 40)
        w.field("ST_NM", "C", 40)
        w.field("censuscode", "N", 6)
        w.poly([[[72.0, 22.0], [73.0, 22.0], [73.0, 23.0], [72.0, 23.0], [72.0, 22.0]]])
        w.record("Ahmadabad", "Gujarat", 474)
        w.poly([[[75.0, 19.0], [76.0, 19.0], [76.0, 20.0], [75.0, 19.0]]])
        w.record("Pune", "Maharashtra", 521)
    return shp.getvalue(), dbf.getvalue(), shx.getvalue()


def test_only_the_requested_states_districts_come_back_with_geometry_and_a_centroid():
    shp, dbf, shx = _build()
    collection, rows = state_districts(shp, dbf, shx, "Gujarat")
    assert [f["properties"]["DISTRICT"] for f in collection["features"]] == ["Ahmadabad"]
    assert collection["features"][0]["geometry"]["type"] == "Polygon"
    assert rows == [
        {
            "district": "Ahmadabad",
            "state": "Gujarat",
            "census_code": 474,
            "bbox_center_lon": 72.5,
            "bbox_center_lat": 22.5,
            "bbox_west": 72.0,
            "bbox_south": 22.0,
            "bbox_east": 73.0,
            "bbox_north": 23.0,
        }
    ]


def test_an_unknown_state_gives_nothing():
    shp, dbf, shx = _build()
    assert state_districts(shp, dbf, shx, "Atlantis") == (
        {"type": "FeatureCollection", "features": []},
        [],
    )
