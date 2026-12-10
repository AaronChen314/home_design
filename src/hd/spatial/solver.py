"""Deterministic spatial loader and relative-placement coordinate solver."""

from __future__ import annotations

from pathlib import Path

from pydantic import BaseModel
from shapely.geometry import Polygon

from hd.schema import (
    BaseShell,
    Opening,
    RoomPoly,
    SceneItem,
    Transform3D,
    VariantState,
    Wall,
)
from hd.spatial.placement import (
    ITEM_RELATIVE_MODES,
    solve_against_wall,
    solve_corner,
    solve_in_opening,
    solve_relative_to_item,
)


class ResolvedScene(BaseModel):
    """Merged structural + variant scene ready for validation, SVG, and export."""

    state_path: Path
    base_shell_path: Path
    base_shell: BaseShell
    variant: VariantState
    active_walls: list[Wall]
    demolished_walls: list[Wall]
    active_openings: list[Opening]
    rooms: list[RoomPoly]
    items: list[SceneItem]


def resolve_base_shell_path(state_path: Path, raw_ref: str) -> Path:
    """Resolve `base_shell_path` from variant state file location."""
    ref = Path(raw_ref)
    if ref.is_absolute():
        if not ref.exists():
            raise FileNotFoundError(
                f"BaseShell not found at '{ref}' (from {state_path}:base_shell_path)"
            )
        return ref
    candidates = [
        (state_path.parent / ref).resolve(),
        (state_path.parent.parent.parent / ref).resolve(),
    ]
    for cand in candidates:
        if cand.exists():
            return cand
    raise FileNotFoundError(
        f"BaseShell '{raw_ref}' not found (checked {candidates}) for {state_path}"
    )


def load_scene(state_path: Path) -> ResolvedScene:
    """Load VariantState + BaseShell and merge active walls, openings, and rooms."""
    if not state_path.exists():
        raise FileNotFoundError(f"Variant state file not found: {state_path}")
    variant = VariantState.model_validate_json(state_path.read_text(encoding="utf-8"))
    base_path = resolve_base_shell_path(state_path, variant.base_shell_path)
    base = BaseShell.model_validate_json(base_path.read_text(encoding="utf-8"))

    base_wall_map = {w.id: w for w in base.walls}
    for demo_id in variant.demolished_wall_ids:
        if demo_id not in base_wall_map:
            raise ValueError(
                f"{state_path}:demolished_wall_ids references unknown wall_id '{demo_id}'"
            )

    demo_set = set(variant.demolished_wall_ids)
    demolished_walls = [w for w in base.walls if w.id in demo_set]
    active_walls = [w for w in base.walls if w.id not in demo_set] + list(variant.new_walls)
    active_wall_ids = {w.id for w in active_walls}

    demo_open_set = set(variant.demolished_opening_ids)
    active_openings = [
        op
        for op in base.openings
        if op.id not in demo_open_set and op.wall_id in active_wall_ids
    ] + list(variant.new_openings)
    for op in variant.new_openings:
        if op.wall_id not in active_wall_ids:
            raise ValueError(
                f"{state_path}:new_openings['{op.id}'] references inactive wall_id '{op.wall_id}'"
            )

    from shapely.ops import unary_union
    from hd.spatial.geom import wall_polygon

    full_repartition = False
    if variant.rooms and len(base.outer_boundary) >= 3:
        outer_p = Polygon(base.outer_boundary)
        if outer_p.area > 1.0:
            v_cov = unary_union([Polygon(r.polygon) for r in variant.rooms] + [wall_polygon(w) for w in active_walls])
            full_repartition = (v_cov.intersection(outer_p).area / outer_p.area) >= 0.85

    if full_repartition:
        room_map: dict[str, RoomPoly] = {r.id: r.model_copy(deep=True) for r in variant.rooms}
    else:
        room_map = {r.id: r.model_copy(deep=True) for r in base.rooms}
        for r in variant.rooms:
            room_map[r.id] = r.model_copy(deep=True)
    for rid, new_name in variant.room_overrides.items():
        if rid not in room_map:
            raise ValueError(
                f"{state_path}:room_overrides references unknown room_id '{rid}'"
            )
        room_map[rid].name = new_name

    return ResolvedScene(
        state_path=state_path,
        base_shell_path=base_path,
        base_shell=base,
        variant=variant,
        active_walls=active_walls,
        demolished_walls=demolished_walls,
        active_openings=active_openings,
        rooms=list(room_map.values()),
        items=[item.model_copy(deep=True) for item in variant.items],
    )


def _solve_single_item(
    item: SceneItem,
    wall_map: dict[str, Wall],
    opening_map: dict[str, Opening],
    room_polys: dict[str, Polygon],
    solved_items: dict[str, SceneItem],
) -> Transform3D:
    if item.locked_by_user and item.computed_transform is not None:
        return item.computed_transform
    if item.room_id not in room_polys:
        raise ValueError(f"Item '{item.id}' references unknown room_id '{item.room_id}'")
    room_poly = room_polys[item.room_id]
    p = item.placement

    if p.mode in ("against_wall", "fill_wall"):
        if not p.wall_id or p.wall_id not in wall_map:
            raise ValueError(f"Item '{item.id}' ({p.mode}) requires valid wall_id, got '{p.wall_id}'")
        return solve_against_wall(
            item, wall_map[p.wall_id], room_poly, force_center=(p.mode == "fill_wall")
        )

    if p.mode == "in_opening":
        if not p.opening_id or p.opening_id not in opening_map:
            raise ValueError(f"Item '{item.id}' (in_opening) requires valid opening_id, got '{p.opening_id}'")
        op = opening_map[p.opening_id]
        if op.wall_id not in wall_map:
            raise ValueError(f"Opening '{op.id}' on item '{item.id}' references unknown wall_id '{op.wall_id}'")
        return solve_in_opening(item, op, wall_map[op.wall_id], room_poly)

    if p.mode == "corner":
        if not p.wall_id or p.wall_id not in wall_map:
            raise ValueError(f"Item '{item.id}' (corner) requires valid wall_id, got '{p.wall_id}'")
        if not p.secondary_wall_id or p.secondary_wall_id not in wall_map:
            raise ValueError(
                f"Item '{item.id}' (corner) requires valid secondary_wall_id, got '{p.secondary_wall_id}'"
            )
        return solve_corner(item, wall_map[p.wall_id], wall_map[p.secondary_wall_id], room_poly)

    if p.mode in ITEM_RELATIVE_MODES:
        if not p.target_item_id or p.target_item_id not in solved_items:
            raise ValueError(
                f"Item '{item.id}' ({p.mode}) requires solved target_item_id, got '{p.target_item_id}'"
            )
        return solve_relative_to_item(item, solved_items[p.target_item_id])

    if p.mode == "center":
        c = room_poly.centroid
        return Transform3D(
            x_mm=round(c.x + p.offset_mm, 2),
            y_mm=round(c.y + p.gap_mm, 2),
            z_mm=0.0,
            rot_deg=round(p.rot_deg % 360.0, 3),
        )

    if p.mode == "absolute":
        if p.position_mm is None:
            raise ValueError(f"Item '{item.id}' (absolute) requires placement.position_mm")
        return Transform3D(
            x_mm=round(p.position_mm[0], 2),
            y_mm=round(p.position_mm[1], 2),
            z_mm=round(p.position_mm[2], 2),
            rot_deg=round(p.rot_deg % 360.0, 3),
        )

    raise ValueError(f"Unsupported placement mode '{p.mode}' on item '{item.id}'")


def room_target_soffit_mm(room_name: str, room_id: str, base_shell: BaseShell) -> float:
    """Compute room dropped-ceiling soffit elevation (mm) matching hardscape_prep convention."""
    ceil = float(base_shell.ceiling_height_mm)
    rlow = room_name.lower()
    if any(k in rlow for k in ("卫", "浴", "厕", "bath", "wc")):
        sof = ceil - 350.0
    elif any(k in rlow for k in ("厨", "阳", "家政", "洗衣", "储", "kitchen", "balcony")):
        sof = ceil - 200.0
    else:
        sof = ceil - 320.0
    for obs in base_shell.fixed_obstacles:
        if obs.kind == "beam" and obs.room_id == room_id and obs.soffit_z_mm:
            sof = min(sof, float(obs.soffit_z_mm))
    return round(sof, 1)


def _align_item_millwork(item: SceneItem, room_names: dict[str, str], base_shell: BaseShell) -> None:
    if item.locked_by_user or item.lod200 is None or item.computed_transform is None:
        return
    lod = item.lod200
    if lod.align_top in ("soffit", "ceiling"):
        rname = room_names.get(item.room_id, item.room_id)
        target_top = (
            float(base_shell.ceiling_height_mm)
            if lod.align_top == "ceiling"
            else room_target_soffit_mm(rname, item.room_id, base_shell)
        )
        new_h = round(max(200.0, target_top - item.computed_transform.z_mm), 1)
        item.size_mm = (item.size_mm[0], item.size_mm[1], new_h)
    if lod.bays:
        stretch = [b for b in lod.bays if b.height_mm is None]
        if stretch:
            known = sum(b.height_mm for b in lod.bays if b.height_mm is not None)
            rem = item.size_mm[2] - lod.toe_kick_mm - known
            each_h = round(max(120.0, rem / len(stretch)), 1)
            for b in stretch:
                b.height_mm = each_h


def solve_scene(scene: ResolvedScene) -> ResolvedScene:
    """Resolve all SceneItem placement specs into global millimeter Transform3D."""
    wall_map = {w.id: w for w in scene.active_walls}
    opening_map = {op.id: op for op in scene.active_openings}
    room_polys = {r.id: Polygon(r.polygon) for r in scene.rooms}
    room_names = {r.id: r.name for r in scene.rooms}
    pending = list(scene.items)
    solved_map: dict[str, SceneItem] = {}

    while pending:
        progressed = False
        next_pending: list[SceneItem] = []
        for item in pending:
            if item.placement.mode in ITEM_RELATIVE_MODES and not (item.locked_by_user and item.computed_transform):
                tid = item.placement.target_item_id
                if tid and tid not in solved_map and any(x.id == tid for x in scene.items):
                    next_pending.append(item)
                    continue
            item.computed_transform = _solve_single_item(item, wall_map, opening_map, room_polys, solved_map)
            _align_item_millwork(item, room_names, scene.base_shell)
            solved_map[item.id] = item
            progressed = True
        if not progressed:
            ids = [x.id for x in next_pending]
            raise ValueError(f"Cyclic or unresolved item-relative dependency among items: {ids}")
        pending = next_pending

    scene.variant.items = [solved_map[it.id] for it in scene.items]
    scene.items = list(scene.variant.items)
    return scene
