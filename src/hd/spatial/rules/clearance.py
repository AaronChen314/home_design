"""Door swing, item-to-item overlap, and ergonomic front clearance rules."""

from __future__ import annotations

from shapely.geometry import Polygon

from hd.schema import DiagnosticIssue, SceneItem
from hd.spatial.geom import (
    door_swing_polygon,
    item_front_vector,
    item_front_zone,
    item_polygon,
    wall_polygon,
)
from hd.spatial.solver import ResolvedScene

DEFAULT_FRONT_CLEARANCE_MM: dict[str, float] = {
    "wardrobe": 750.0,
    "cabinet": 650.0,
    "bed": 600.0,
    "desk": 700.0,
    "sanitary": 550.0,
    "appliance": 650.0,
}


def _spare_room_along_dir(
    item: SceneItem,
    direction: tuple[float, float],
    blockers: list[tuple[str, Polygon]],
    outer_poly: Polygon,
) -> float:
    """Measure available free space (mm) before `item` hits nearest wall/blocker along `direction`."""
    poly = item_polygon(item)
    dx, dy = direction
    best = 3000.0
    for step in range(50, 3050, 50):
        from shapely.affinity import translate

        shifted = translate(poly, xoff=dx * step, yoff=dy * step)
        if not outer_poly.buffer(2.0).contains(shifted):
            best = float(step - 50)
            break
        hit = any(shifted.intersection(b_poly).area > 50.0 for _, b_poly in blockers)
        if hit:
            best = float(step - 50)
            break
    return max(0.0, best)


def check_item_overlaps(scene: ResolvedScene) -> list[DiagnosticIssue]:
    """Detect physical intersection between pairs of SceneItems."""
    issues: list[DiagnosticIssue] = []
    polys = [(it, item_polygon(it)) for it in scene.items]
    room_names = {r.id: r.name for r in scene.rooms}
    outer_poly = Polygon(scene.base_shell.outer_boundary)
    wall_blockers = [(w.id, wall_polygon(w)) for w in scene.active_walls]

    for i in range(len(polys)):
        it_a, pa = polys[i]
        for j in range(i + 1, len(polys)):
            it_b, pb = polys[j]
            za0 = it_a.computed_transform.z_mm if it_a.computed_transform else 0.0
            zb0 = it_b.computed_transform.z_mm if it_b.computed_transform else 0.0
            if za0 + it_a.size_mm[2] <= zb0 + 1.0 or zb0 + it_b.size_mm[2] <= za0 + 1.0:
                continue
            inter = pa.intersection(pb)
            if inter.area <= 100.0:
                continue
            ix1, iy1, ix2, iy2 = inter.bounds
            overlap_mm = round(min(ix2 - ix1, iy2 - iy1), 1)
            same_group = it_a.group_id is not None and it_a.group_id == it_b.group_id
            is_chair_table = (
                (it_a.category == "chair" and it_b.category in {"table", "desk"})
                or (it_b.category == "chair" and it_a.category in {"table", "desk"})
            )
            if same_group and is_chair_table and overlap_mm <= 200.0:
                continue
            ax1, ay1, ax2, ay2 = pa.bounds
            bx1, by1, bx2, by2 = pb.bounds
            candidates = [
                ("西(-X)", (-1.0, 0.0), ax2 - bx1),
                ("东(+X)", (1.0, 0.0), bx2 - ax1),
                ("南(-Y)", (0.0, -1.0), ay2 - by1),
                ("北(+Y)", (0.0, 1.0), by2 - ay1),
            ]
            other_blockers = wall_blockers + [(o.id, op) for o, op in polys if o.id != it_a.id]
            suggestions: list[str] = []
            for label, vec, need in sorted(candidates, key=lambda c: c[2]):
                if need <= 0:
                    continue
                spare = _spare_room_along_dir(it_a, vec, other_blockers, outer_poly)
                if spare >= need:
                    suggestions.append(
                        f"将 '{it_a.id}' 向{label}平移至少 {round(need)}mm（该侧富余空间 {round(spare)}mm，平移后安全）"
                    )
            if not suggestions:
                suggestions.append(
                    f"缩小 '{it_a.id}' 或 '{it_b.id}' 对应边尺寸至少 {round(overlap_mm + 20)}mm"
                )
            issues.append(
                DiagnosticIssue(
                    code="ITEM_COLLISION",
                    severity="error",
                    room=room_names.get(it_a.room_id, it_a.room_id),
                    items=[it_a.id, it_b.id],
                    actual_mm=-overlap_mm,
                    required_mm=0.0,
                    message=f"物品 '{it_a.id}' 与 '{it_b.id}' 发生重叠碰撞（侵入 {overlap_mm}mm）",
                    fix_suggestions=suggestions[:2],
                )
            )
    return issues


def check_door_swing_collisions(scene: ResolvedScene) -> list[DiagnosticIssue]:
    """Detect 90-degree door swing sectors blocked by furniture or cabinets."""
    issues: list[DiagnosticIssue] = []
    wall_map = {w.id: w for w in scene.active_walls}
    room_names = {r.id: r.name for r in scene.rooms}
    item_polys = [(it, item_polygon(it)) for it in scene.items]

    for op in scene.active_openings:
        wall = wall_map.get(op.wall_id)
        if wall is None:
            continue
        swing_poly = door_swing_polygon(op, wall)
        if swing_poly is None:
            continue
        op_top = float(op.sill_mm + op.height_mm)
        for item, it_poly in item_polys:
            iz0 = item.computed_transform.z_mm if item.computed_transform else 0.0
            if iz0 >= op_top - 1.0 or iz0 + item.size_mm[2] <= op.sill_mm + 1.0:
                continue
            inter = swing_poly.intersection(it_poly)
            if inter.area <= 100.0:
                continue
            ix1, iy1, ix2, iy2 = inter.bounds
            intrude = round(min(ix2 - ix1, iy2 - iy1), 1)
            issues.append(
                DiagnosticIssue(
                    code="DOOR_SWING_COLLISION",
                    severity="error",
                    room=room_names.get(item.room_id, item.room_id),
                    items=[op.id, item.id],
                    actual_mm=-intrude,
                    required_mm=0.0,
                    message=f"门洞 '{op.id}' 开启扇形与 '{item.id}' 发生碰撞（扫撞侵入 {intrude}mm）",
                    fix_suggestions=[
                        f"方案A: 将 '{item.id}' 移出 '{op.id}' 半径 {round(op.width_mm)}mm 扇形区域（至少退让 {round(intrude + 30)}mm）",
                        f"方案B: 将 '{op.id}' 改为反向开启或更换为推拉门 (sliding_door)",
                    ],
                )
            )
    return issues


def check_front_clearances(scene: ResolvedScene) -> list[DiagnosticIssue]:
    """Verify ergonomic front clearances and compute spare room for actionable fixes."""
    issues: list[DiagnosticIssue] = []
    room_names = {r.id: r.name for r in scene.rooms}
    outer_poly = Polygon(scene.base_shell.outer_boundary)
    wall_polys = [(w.id, wall_polygon(w)) for w in scene.active_walls]
    item_polys = {it.id: item_polygon(it) for it in scene.items}

    paired_targets: dict[str, set[str]] = {}
    for it in scene.items:
        if it.placement.target_item_id:
            paired_targets.setdefault(it.placement.target_item_id, set()).add(it.id)
            paired_targets.setdefault(it.id, set()).add(it.placement.target_item_id)

    for item in scene.items:
        req = (
            item.min_front_clearance_mm
            if item.min_front_clearance_mm is not None
            else DEFAULT_FRONT_CLEARANCE_MM.get(item.category, 0.0)
        )
        if req <= 0.0:
            continue
        assert item.computed_transform is not None
        zone = item_front_zone(item, req)
        it_poly = item_polys[item.id]
        fx, fy = item_front_vector(item.computed_transform.rot_deg)
        ignored = set(paired_targets.get(item.id, set()))
        if item.group_id is not None:
            ignored.update(
                other.id for other in scene.items if other.id != item.id and other.group_id == item.group_id
            )

        iz0 = item.computed_transform.z_mm if item.computed_transform else 0.0
        iz1 = iz0 + item.size_mm[2]
        blockers: list[tuple[str, Polygon]] = list(wall_polys)
        for other in scene.items:
            if other.id != item.id and other.id not in ignored:
                oz0 = other.computed_transform.z_mm if other.computed_transform else 0.0
                if iz1 <= oz0 + 1.0 or oz0 + other.size_mm[2] <= iz0 + 1.0:
                    continue
                blockers.append((other.id, item_polys[other.id]))

        worst_gap = req
        worst_id: str | None = None
        for bid, b_poly in blockers:
            if zone.intersection(b_poly).area <= 50.0:
                continue
            gap = round(it_poly.distance(b_poly), 1)
            if gap < worst_gap:
                worst_gap = gap
                worst_id = bid

        if worst_id is not None:
            deficit = round(req - worst_gap, 1)
            blocker_item = next((x for x in scene.items if x.id == worst_id), None)
            suggestions: list[str] = []
            if blocker_item is not None:
                other_blockers = wall_polys + [
                    (o.id, item_polys[o.id]) for o in scene.items if o.id != blocker_item.id
                ]
                spare = _spare_room_along_dir(blocker_item, (fx, fy), other_blockers, outer_poly)
                suggestions.append(
                    f"方案A: 将 '{worst_id}' 沿主方向平移至少 {round(deficit)}mm（当前后方富余空间 {round(spare)}mm）"
                )
            suggestions.append(
                f"方案B: 缩减 '{item.id}' 进深 {round(deficit)}mm 或改用推拉门/移位避让 '{worst_id}'"
            )
            issues.append(
                DiagnosticIssue(
                    code="CLEARANCE_INSUFFICIENT",
                    severity="error",
                    room=room_names.get(item.room_id, item.room_id),
                    items=[item.id, worst_id],
                    actual_mm=worst_gap,
                    required_mm=req,
                    message=(
                        f"'{item.id}' 前方与 '{worst_id}' 净距仅 {worst_gap}mm，"
                        f"低于人体工学要求 {req}mm（差 {deficit}mm）"
                    ),
                    fix_suggestions=suggestions,
                )
            )
    return issues
