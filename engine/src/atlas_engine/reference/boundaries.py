"""Administrative boundaries from a shapefile: one state's districts as GeoJSON plus a flat table with bounding boxes and their centres."""

from __future__ import annotations

import io

import shapefile


def state_districts(
    shp: bytes, dbf: bytes, shx: bytes, state: str, state_field: str = "ST_NM"
) -> tuple[dict, list[dict]]:
    reader = shapefile.Reader(shp=io.BytesIO(shp), dbf=io.BytesIO(dbf), shx=io.BytesIO(shx))
    features, rows = [], []
    for shape_record in reader.iterShapeRecords():
        props = shape_record.record.as_dict()
        if str(props.get(state_field, "")).strip().lower() != state.lower():
            continue
        geometry = shape_record.shape.__geo_interface__
        west, south, east, north = shape_record.shape.bbox
        features.append({"type": "Feature", "properties": props, "geometry": geometry})
        rows.append({
            "district": props.get("DISTRICT"), "state": props.get(state_field), "census_code": props.get("censuscode"),
            "bbox_center_lon": round((west + east) / 2, 6), "bbox_center_lat": round((south + north) / 2, 6),
            "bbox_west": west, "bbox_south": south, "bbox_east": east, "bbox_north": north,
        })  # fmt: skip
    return {"type": "FeatureCollection", "features": features}, rows
