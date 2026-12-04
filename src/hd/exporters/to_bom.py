"""Bill of Materials (BOM) exporter for floor/wall quantities and custom millwork."""

from __future__ import annotations

import csv
import json
from pathlib import Path

from shapely.geometry import Polygon

from hd.spatial.solver import ResolvedScene


def export_bom(scene: ResolvedScene, out_dir: Path) -> dict[str, object]:
    """Compute room floor areas, wall counts, and item/cabinet BOM to CSV and JSON."""
    out_dir.mkdir(parents=True, exist_ok=True)

    room_rows: list[dict[str, object]] = []
    total_floor_m2 = 0.0
    for room in scene.rooms:
        poly = Polygon(room.polygon)
        area_m2 = round(poly.area / 1_000_000.0, 2)
        perim_m = round(poly.length / 1000.0, 2)
        total_floor_m2 += area_m2
        room_rows.append(
            {
                "room_id": room.id,
                "room_name": room.name,
                "floor_area_m2": area_m2,
                "perimeter_m": perim_m,
                "floor_material": room.floor_material or scene.variant.style.floor_material,
            }
        )

    item_rows: list[dict[str, object]] = []
    cabinet_proj_m2 = 0.0
    for item in scene.items:
        w, d, h = item.size_mm
        proj_m2 = round((w * h) / 1_000_000.0, 2) if item.category in {"wardrobe", "cabinet"} else 0.0
        cabinet_proj_m2 += proj_m2
        item_rows.append(
            {
                "id": item.id,
                "name": item.name,
                "category": item.category,
                "room_id": item.room_id,
                "width_mm": round(w),
                "depth_mm": round(d),
                "height_mm": round(h),
                "cabinet_projection_m2": proj_m2,
                "finish": item.lod200.finish if item.lod200 else "",
                "door_count": item.lod200.door_count if item.lod200 else "",
            }
        )

    bom_data = {
        "variant_id": scene.variant.variant_id,
        "total_room_floor_m2": round(total_floor_m2, 2),
        "total_cabinet_projection_m2": round(cabinet_proj_m2, 2),
        "demolished_wall_count": len(scene.demolished_walls),
        "new_wall_count": len(scene.variant.new_walls),
        "rooms": room_rows,
        "items": item_rows,
    }

    json_path = out_dir / "bom.json"
    json_path.write_text(json.dumps(bom_data, ensure_ascii=False, indent=2), encoding="utf-8")

    csv_path = out_dir / "bom.csv"
    with csv_path.open("w", newline="", encoding="utf-8-sig") as fh:
        writer = csv.writer(fh)
        writer.writerow(["Section", "ID", "Name", "Category/Material", "Room", "W_mm", "D_mm", "H_mm", "Area_m2"])
        for rr in room_rows:
            writer.writerow(
                ["ROOM_FLOOR", rr["room_id"], rr["room_name"], rr["floor_material"], rr["room_id"], "", "", "", rr["floor_area_m2"]]
            )
        for ir in item_rows:
            writer.writerow(
                [
                    "ITEM",
                    ir["id"],
                    ir["name"],
                    ir["category"],
                    ir["room_id"],
                    ir["width_mm"],
                    ir["depth_mm"],
                    ir["height_mm"],
                    ir["cabinet_projection_m2"] or "",
                ]
            )

    return {
        "bom_json": str(json_path),
        "bom_csv": str(csv_path),
        "total_room_floor_m2": bom_data["total_room_floor_m2"],
        "total_cabinet_projection_m2": bom_data["total_cabinet_projection_m2"],
    }
