"""Bill of Materials (BOM) exporter for floor/wall quantities, custom millwork, and quotation summary."""

from __future__ import annotations

import csv
import json
from pathlib import Path

from shapely.geometry import Polygon

from hd.blender.hardscape_prep import WET_KEYS, build_hardscape_data
from hd.schema import SceneItem
from hd.spatial.solver import ResolvedScene

_STONE_TOP_KEYWORDS = ("橱柜", "地柜", "水吧", "岛台", "餐边柜", "西厨", "吧台", "浴室柜", "台盆", "洗手台", "sideboard", "vanity")
_NON_VANITY_SANITARY = ("马桶", "坐便", "淋浴", "花洒", "浴缸", "小便")


def _is_stone_countertop_item(item: SceneItem) -> bool:
    if item.symbol in {"sink_cabinet", "cooktop_cabinet"}:
        return True
    if item.symbol in {"wall_cabinet", "hood_wall_cab", "study_wall_cab", "open_shelf", "shower_3panel", "shower_l", "shower_arc"}:
        return False
    nm = item.name.lower()
    if item.category == "sanitary":
        return not any(k in nm for k in _NON_VANITY_SANITARY)
    return any(k in nm for k in _STONE_TOP_KEYWORDS)


def _compute_quotation_summary(scene: ResolvedScene) -> dict[str, float | int]:
    hs = build_hardscape_data(scene)
    dry_m2, wet_m2 = 0.0, 0.0
    for room in scene.rooms:
        area = Polygon(room.polygon).area / 1_000_000.0
        if any(k in room.name for k in WET_KEYS):
            wet_m2 += area
        else:
            dry_m2 += area

    mw_proj = 0.0
    mw_unfolded = 0.0
    stone_lin_m = 0.0
    for item in scene.items:
        w, d, h = item.size_mm
        if item.category in {"wardrobe", "cabinet"}:
            proj = (w * h) / 1_000_000.0
            mw_proj += proj
            is_wardrobe = item.category == "wardrobe" or item.symbol == "tatami_wardrobe" or "衣柜" in item.name
            factor = 2.85 if (is_wardrobe and d >= 500.0) else (1.95 if d <= 380.0 else 2.45)
            mw_unfolded += factor * proj
        if _is_stone_countertop_item(item):
            stone_lin_m += w / 1000.0

    soffit_m2 = 0.0
    cove_led_m = 0.0
    downlight_cnt = 0
    for c in hs.get("ceilings", []):  # type: ignore[attr-defined]
        soffit_m2 += sum(Polygon(rg).area / 1_000_000.0 for rg in c.get("soffit_rings", []) if len(rg) >= 3)
        led_rings = c.get("led_rings") or c.get("cove_lip_rings") or []
        cove_led_m += sum(0.5 * Polygon(rg).length / 1000.0 for rg in led_rings if len(rg) >= 3)
        downlight_cnt += len(c.get("downlights_mm", []))

    skirting_m = sum(
        max(0.0, (Polygon(sk["ring"]).length - 24.0) / 2.0) / 1000.0
        for sk in hs.get("skirtings", [])  # type: ignore[attr-defined]
        if len(sk.get("ring", [])) >= 3
    )
    door_cnt = sum(1 for op in scene.active_openings if op.kind in {"door", "sliding_door"})

    return {
        "millwork_projection_m2": round(mw_proj, 2),
        "millwork_unfolded_est_m2": round(mw_unfolded, 2),
        "stone_countertop_linear_m": round(stone_lin_m, 2),
        "dry_wood_floor_with_waste_m2": round(dry_m2 * 1.08, 2),
        "wet_tile_floor_with_waste_m2": round(wet_m2 * 1.10, 2),
        "ceiling_soffit_m2": round(soffit_m2, 2),
        "cove_led_strip_linear_m": round(cove_led_m, 2),
        "downlight_count": int(downlight_cnt),
        "skirting_linear_m": round(skirting_m, 2),
        "interior_door_count": int(door_cnt),
    }


def export_bom(scene: ResolvedScene, out_dir: Path) -> dict[str, object]:
    """Compute room floor areas, wall counts, item BOM, and designer quotation summary."""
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

    quotation_summary = _compute_quotation_summary(scene)
    bom_data = {
        "variant_id": scene.variant.variant_id,
        "total_room_floor_m2": round(total_floor_m2, 2),
        "total_cabinet_projection_m2": round(cabinet_proj_m2, 2),
        "demolished_wall_count": len(scene.demolished_walls),
        "new_wall_count": len(scene.variant.new_walls),
        "quotation_summary": quotation_summary,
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
                    "ITEM", ir["id"], ir["name"], ir["category"], ir["room_id"],
                    ir["width_mm"], ir["depth_mm"], ir["height_mm"], ir["cabinet_projection_m2"] or "",
                ]
            )

    quot_csv_path = out_dir / "bom_quotation.csv"
    quot_rows = [
        ("定制木作投影面积", "millwork_projection_m2", quotation_summary["millwork_projection_m2"], "㎡", "衣柜+定制柜立面投影"),
        ("定制木作预估展开面积", "millwork_unfolded_est_m2", quotation_summary["millwork_unfolded_est_m2"], "㎡", "深衣柜×2.85 / 常规柜×2.45 / 薄柜×1.95"),
        ("台面石材延米", "stone_countertop_linear_m", quotation_summary["stone_countertop_linear_m"], "m", "橱柜/水吧/餐边柜/浴室柜台面"),
        ("干区木地板含损耗", "dry_wood_floor_with_waste_m2", quotation_summary["dry_wood_floor_with_waste_m2"], "㎡", "净面积×1.08 (8%损耗)"),
        ("湿区地砖含损耗", "wet_tile_floor_with_waste_m2", quotation_summary["wet_tile_floor_with_waste_m2"], "㎡", "净面积×1.10 (10%损耗)"),
        ("石膏板吊顶面积", "ceiling_soffit_m2", quotation_summary["ceiling_soffit_m2"], "㎡", "跌级边吊+平顶投影面积"),
        ("灯槽LED灯带延米", "cove_led_strip_linear_m", quotation_summary["cove_led_strip_linear_m"], "m", "回光灯槽单圈周长"),
        ("全屋防眩筒灯数量", "downlight_count", quotation_summary["downlight_count"], "盏", "按吊顶回路自动排布"),
        ("全屋踢脚线延米", "skirting_linear_m", quotation_summary["skirting_linear_m"], "m", "扣除门洞与落地柜体净长"),
        ("室内门及移门樘数", "interior_door_count", quotation_summary["interior_door_count"], "樘", "含平开门与移门"),
    ]
    with quot_csv_path.open("w", newline="", encoding="utf-8-sig") as qfh:
        qwriter = csv.writer(qfh)
        qwriter.writerow(["Item", "Key", "Quantity", "Unit", "Notes"])
        for r in quot_rows:
            qwriter.writerow(list(r))

    return {
        "bom_json": str(json_path),
        "bom_csv": str(csv_path),
        "bom_quotation_csv": str(quot_csv_path),
        "total_room_floor_m2": bom_data["total_room_floor_m2"],
        "total_cabinet_projection_m2": bom_data["total_cabinet_projection_m2"],
        "quotation_summary": quotation_summary,
    }
