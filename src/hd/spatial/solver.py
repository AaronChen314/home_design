"""Deterministic spatial loader and relative-placement coordinate solver."""

from __future__ import annotations

import math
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
from hd.spatial.geom import (
    inward_wall_normal,
    item_front_vector,
    line_intersection_2d,
    wall_unit_vectors,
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

    room_map: dict[str, RoomPoly] = {r.id: r.model_copy(deep=True) for r in base.rooms}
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


def _wall_rot_deg(nx: float, ny: float) -> float:
    return round(math.degrees(math.atan2(-nx, ny)) % 360.0, 3)


def _solve_against_wall(
    item: SceneItem,
    wall: Wall,
    room_poly: Polygon,
    *,
    force_center: bool = False,
) -> Transform3D:
    length, ux, uy, _, _ = wall_unit_vectors(wall)
    nx, ny = inward_wall_normal(wall, room_poly)
    w, d, _ = item.size_mm
    p = item.placement
    if force_center or p.align == "center":
        s = length / 2.0 + p.offset_mm
    elif p.align == "start":
        s = w / 2.0 + p.offset_mm
    else:
        s = length - w / 2.0 - p.offset_mm

    dist = wall.thickness_mm / 2.0 + d / 2.0 + p.gap_mm
    x = wall.start[0] + ux * s + nx * dist
    y = wall.start[1] + uy * s + ny * dist
    return Transform3D(x_mm=round(x, 2), y_mm=round(y, 2), z_mm=0.0, rot_deg=_wall_rot_deg(nx, ny))


def _solve_corner(
    item: SceneItem,
    w1: Wall,
    w2: Wall,
    room_poly: Polygon,
) -> Transform3D:
    _, u1x, u1y, _, _ = wall_unit_vectors(w1)
    _, u2x, u2y, _, _ = wall_unit_vectors(w2)
    n1x, n1y = inward_wall_normal(w1, room_poly)
    n2x, n2y = inward_wall_normal(w2, room_poly)
    w, d, _ = item.size_mm
    p = item.placement

    off1 = w1.thickness_mm / 2.0 + d / 2.0 + p.gap_mm
    off2 = w2.thickness_mm / 2.0 + w / 2.0 + p.offset_mm
    p1 = (w1.start[0] + n1x * off1, w1.start[1] + n1y * off1)
    p2 = (w2.start[0] + n2x * off2, w2.start[1] + n2y * off2)
    pt = line_intersection_2d(p1, (u1x, u1y), p2, (u2x, u2y))
    if pt is None:
        raise ValueError(
            f"Item '{item.id}' corner placement failed: walls '{w1.id}' and '{w2.id}' are parallel"
        )
    return Transform3D(
        x_mm=round(pt[0], 2), y_mm=round(pt[1], 2), z_mm=0.0, rot_deg=_wall_rot_deg(n1x, n1y)
    )


def _solve_single_item(
    item: SceneItem,
    wall_map: dict[str, Wall],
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
        return _solve_against_wall(
            item, wall_map[p.wall_id], room_poly, force_center=(p.mode == "fill_wall")
        )

    if p.mode == "corner":
        if not p.wall_id or p.wall_id not in wall_map:
            raise ValueError(f"Item '{item.id}' (corner) requires valid wall_id, got '{p.wall_id}'")
        if not p.secondary_wall_id or p.secondary_wall_id not in wall_map:
            raise ValueError(
                f"Item '{item.id}' (corner) requires valid secondary_wall_id, got '{p.secondary_wall_id}'"
            )
        return _solve_corner(item, wall_map[p.wall_id], wall_map[p.secondary_wall_id], room_poly)

    if p.mode == "in_front_of":
        if not p.target_item_id or p.target_item_id not in solved_items:
            raise ValueError(
                f"Item '{item.id}' (in_front_of) requires solved target_item_id, got '{p.target_item_id}'"
            )
        target = solved_items[p.target_item_id]
        ttf = target.computed_transform
        assert ttf is not None
        fx, fy = item_front_vector(ttf.rot_deg)
        rx, ry = (fy, -fx)
        dist = target.size_mm[1] / 2.0 + item.size_mm[1] / 2.0 + p.gap_mm
        x = ttf.x_mm + fx * dist + rx * p.offset_mm
        y = ttf.y_mm + fy * dist + ry * p.offset_mm
        return Transform3D(
            x_mm=round(x, 2),
            y_mm=round(y, 2),
            z_mm=0.0,
            rot_deg=round((ttf.rot_deg + p.rot_deg) % 360.0, 3),
        )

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


def solve_scene(scene: ResolvedScene) -> ResolvedScene:
    """Resolve all SceneItem placement specs into global millimeter Transform3D."""
    wall_map = {w.id: w for w in scene.active_walls}
    room_polys = {r.id: Polygon(r.polygon) for r in scene.rooms}
    pending = list(scene.items)
    solved_map: dict[str, SceneItem] = {}

    while pending:
        progressed = False
        next_pending: list[SceneItem] = []
        for item in pending:
            if item.placement.mode == "in_front_of" and not (item.locked_by_user and item.computed_transform):
                tid = item.placement.target_item_id
                if tid and tid not in solved_map and any(x.id == tid for x in scene.items):
                    next_pending.append(item)
                    continue
            item.computed_transform = _solve_single_item(item, wall_map, room_polys, solved_map)
            solved_map[item.id] = item
            progressed = True
        if not progressed:
            ids = [x.id for x in next_pending]
            raise ValueError(f"Cyclic or unresolved in_front_of dependency among items: {ids}")
        pending = next_pending

    scene.variant.items = [solved_map[it.id] for it in scene.items]
    scene.items = list(scene.variant.items)
    return scene
