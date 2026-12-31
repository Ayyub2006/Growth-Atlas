"""GujRERA getproject-details JSON. Personal lists (agents, CAs, engineers) are counted, never kept."""

from __future__ import annotations

from collections.abc import Iterable
from pathlib import Path

from atlas_engine.adapters.base import (
    ParsedSnapshot,
    ParseFailed,
    Record,
    expect_kinds,
    make_record,
)
from atlas_engine.config import SourceConfig
from atlas_engine.formats.jsonlike import parse_json

DETAIL_PATH = "/project_reg/public/getproject-details/{id}"
PROJECT_FIELDS = {
    "id": "prjRegId",
    "project_name": "projectName",
    "project_type": "projectType",
    "status": "projectStatus",
    "start_date": "startDate",
    "completion_date": "completionDate",
    "address": "projectAddress",
    "district": "distName",
    "sub_district": "subDistName",
    "pin_code": "pinCode",
    "tp_no": "tPNo",
    "plot_no": "plotNo",
}
PEOPLE_LISTS = {
    "agent_count": "agentlist",
    "ca_count": "calist",
    "architect_count": "acrchlist",
    "engineer_count": "englist",
    "contractor_count": "contr",
}


ENGINE_ROOT = Path(__file__).resolve().parents[3]


def _ids_from_options(options: dict) -> Iterable[int | str]:
    if options.get("ids_file"):
        lines = (ENGINE_ROOT / options["ids_file"]).read_text().splitlines()
        return [line.strip() for line in lines if line.strip()]
    return range(options["id_start"], options["id_end"] + 1)


class GujreraJsonAdapter:
    name = "gujrera_json"
    version = "1"

    def seeds(self, src: SourceConfig) -> Iterable[str]:
        ids = src.options.get("ids") or _ids_from_options(src.options)
        return [f"https://{src.hosts[0]}{DETAIL_PATH.format(id=i)}" for i in ids]

    def discover(self, snap: ParsedSnapshot, src: SourceConfig | None = None) -> Iterable[str]:
        return []

    def parse(self, snap: ParsedSnapshot, src: SourceConfig | None = None) -> Iterable[Record]:
        expect_kinds(snap, {"json", "ndjson"})
        parsed = parse_json(snap.body.decode("utf-8", errors="replace"))
        if parsed.value is None:
            raise ParseFailed(f"not valid JSON ({parsed.error})")
        payload = parsed.value
        data = payload.get("data") if isinstance(payload, dict) else None
        if not data or not isinstance(data, dict):
            return [
                make_record(self, snap, "no_project", {"id": snap.url.rstrip("/").split("/")[-1]})
            ]
        fields = self._project(data)
        if parsed.method == "repair":
            fields["_repaired"] = (
                True  # projection will never trust numbers from a repaired document
            )
        return [make_record(self, snap, "project", fields)]

    @staticmethod
    def _project(data: dict) -> dict:
        detail = data.get("projectDetail") or {}
        fields = {name: detail.get(key) for name, key in PROJECT_FIELDS.items() if detail.get(key)}
        for name, key in PEOPLE_LISTS.items():
            fields[name] = len(data.get(key) or [])
        fields["inventory"] = [
            {
                "type": row.get("typeOfInventory"),
                "count": row.get("noOfInventory"),
                "carpet_area": row.get("carpetArea"),
            }
            for dev in data.get("dev") or []
            for row in dev.get("internalDev") or []
        ]
        return fields
