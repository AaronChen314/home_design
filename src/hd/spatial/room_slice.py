"""Context-saving single-room slice inspector and single-item state patcher."""

from __future__ import annotations

from pathlib import Path

from shapely.geometry import Polygon

from hd.schema import DiagnosticIssue, SceneItem, VariantState
from hd.spatial.geom import wall_polygon, wall_unit_vectors
from hd.spatial.solver import ResolvedScene, load_scene, room_target_soffit_mm, solve_scene
from hd.spatial.validator import run_solve_check, validate_scene


def _deep_merge(base: dict[str, object], patch: dict[str, object]) -> dict[str, object]:
    merged = dict(base)
    for key, val in patch.items():
        cur = merged.get(key)
        if isinstance(val, dict) and isinstance(cur, dict):
            merged[key] = _deep_merge(cur, val)
        else:
            merged[key] = val
    return merged


def _issue_belongs_to_room(
    iss: DiagnosticIssue,
    room_id: str,
    room_name: str,
    item_room_map: dict[str, str],
    room_struct_ids: set[str],
) -> bool:
    referenced_items = [eid for eid in iss.items if eid in item_room_map]
    if referenced_items:
        return any(item_room_map[eid] == room_id for eid in referenced_items)
    if iss.items and (set(iss.items) & room_struct_ids):
        return True
    return iss.room in {room_id, room_name}


def inspect_room_slice(state_path: Path, room_id: str) -> dict[str, object]:
    """Load and solve scene, returning compact single-room walls, items, soffit, and issues."""
    scene: ResolvedScene = solve_scene(load_scene(state_path))
    room = next((r for r in scene.rooms if r.id == room_id), None)
    if room is None:
        avail = [r.id for r in scene.rooms]
        raise ValueError(
            f"Room '{room_id}' not found in {state_path}. Available room IDs: {avail}"
        )

    rpoly = Polygon(room.polygon)
    soffit_z = room_target_soffit_mm(room.name, room.id, scene.base_shell)
    ceil_h = round(float(scene.base_shell.ceiling_height_mm), 1)
    floor_area_m2 = round(rpoly.area / 1_000_000.0, 2)

    ops_by_wall: dict[str, list[dict[str, object]]] = {}
    for op in scene.active_openings:
        ops_by_wall.setdefault(op.wall_id, []).append(
            {
                "id": op.id,
                "kind": op.kind,
                "offset_mm": round(float(op.offset_mm), 1),
                "width_mm": round(float(op.width_mm), 1),
                "sill_mm": round(float(op.sill_mm), 1),
                "top_mm": round(float(op.sill_mm + op.height_mm), 1),
            }
        )

    walls_out: list[dict[str, object]] = []
    room_struct_ids: set[str] = set()
    for w in scene.active_walls:
        if room_id in w.room_ids or wall_polygon(w).distance(rpoly) <= 120.0:
            w_len = round(wall_unit_vectors(w)[0], 1)
            w_ops = ops_by_wall.get(w.id, [])
            walls_out.append(
                {
                    "id": w.id,
                    "length_mm": w_len,
                    "load_bearing": w.load_bearing,
                    "openings": w_ops,
                }
            )
            room_struct_ids.add(w.id)
            room_struct_ids.update(str(o["id"]) for o in w_ops)

    items_out: list[dict[str, object]] = []
    for it in scene.items:
        if it.room_id != room_id:
            continue
        z0 = round(float(it.computed_transform.z_mm), 1) if it.computed_transform else 0.0
        items_out.append(
            {
                "id": it.id,
                "name": it.name,
                "category": it.category,
                "size_mm": [round(float(x), 1) for x in it.size_mm],
                "z_mm": z0,
                "top_z_mm": round(z0 + float(it.size_mm[2]), 1),
                "symbol": it.symbol,
                "asset_id": it.asset_id,
                "align_top": it.lod200.align_top if it.lod200 else None,
            }
        )

    item_room_map = {it.id: it.room_id for it in scene.items}
    room_issues = [
        iss.model_dump()
        for iss in validate_scene(scene)
        if _issue_belongs_to_room(iss, room.id, room.name, item_room_map, room_struct_ids)
    ]

    return {
        "room_id": room.id,
        "room_name": room.name,
        "soffit_z_mm": soffit_z,
        "ceiling_height_mm": ceil_h,
        "floor_area_m2": floor_area_m2,
        "walls": walls_out,
        "items": items_out,
        "room_issues": room_issues,
    }


def patch_scene_item(
    state_path: Path,
    item_id: str,
    patch_data: dict[str, object],
) -> dict[str, object]:
    """Deep-patch or insert a single SceneItem, save VariantState, and run solve-check."""
    if not state_path.exists():
        raise FileNotFoundError(f"Variant state file not found: {state_path}")
    variant = VariantState.model_validate_json(state_path.read_text(encoding="utf-8"))

    idx = next((i for i, it in enumerate(variant.items) if it.id == item_id), None)
    if idx is not None:
        merged = _deep_merge(variant.items[idx].model_dump(), patch_data)
        merged["id"] = item_id
        variant.items[idx] = SceneItem.model_validate(merged)
    elif "category" in patch_data and "room_id" in patch_data:
        raw_new = dict(patch_data)
        raw_new["id"] = item_id
        raw_new.setdefault("name", item_id)
        variant.items.append(SceneItem.model_validate(raw_new))
    else:
        existing = [it.id for it in variant.items]
        raise ValueError(
            f"Item '{item_id}' not found in {state_path} "
            f"(provide 'category' and 'room_id' to create a new item). Existing: {existing}"
        )

    variant = VariantState.model_validate(variant.model_dump())
    state_path.write_text(variant.model_dump_json(indent=2), encoding="utf-8")

    report = run_solve_check(state_path)
    solved_variant = VariantState.model_validate_json(state_path.read_text(encoding="utf-8"))
    solved_item = next(it for it in solved_variant.items if it.id == item_id)

    return {
        "ok": report.ok,
        "item_id": item_id,
        "computed_transform": (
            solved_item.computed_transform.model_dump()
            if solved_item.computed_transform is not None
            else None
        ),
        "size_mm": [round(float(x), 1) for x in solved_item.size_mm],
        "error_count": report.error_count,
        "warning_count": report.warning_count,
        "item_issues": [iss.model_dump() for iss in report.issues if item_id in iss.items],
    }
