"""Wall integrity, load-bearing protection, obstacle, and boundary rules."""

from __future__ import annotations

from shapely.geometry import LineString, Polygon, box
from shapely.ops import unary_union

from hd.schema import DiagnosticIssue, Opening
from hd.spatial.geom import item_polygon, wall_polygon, wall_unit_vectors
from hd.spatial.solver import ResolvedScene


def _penetration_hint(a_bounds: tuple[float, float, float, float], b_bounds: tuple[float, float, float, float]) -> str:
    """Compute smallest axis separation shift hint from bounding boxes."""
    ax1, ay1, ax2, ay2 = a_bounds
    bx1, by1, bx2, by2 = b_bounds
    shifts = [
        ("向西(-X)", ax2 - bx1),
        ("向东(+X)", bx2 - ax1),
        ("向南(-Y)", ay2 - by1),
        ("向北(+Y)", by2 - ay1),
    ]
    positive = [(label, d) for label, d in shifts if d > 0]
    if not positive:
        return "调整位置以消除重叠"
    best_label, best_d = min(positive, key=lambda pair: pair[1])
    return f"将物品 {best_label} 平移至少 {round(best_d)}mm"


def check_load_bearing_demolition(scene: ResolvedScene) -> list[DiagnosticIssue]:
    """Reject demolition of any load-bearing wall from BaseShell."""
    issues: list[DiagnosticIssue] = []
    for wall in scene.demolished_walls:
        if wall.load_bearing:
            issues.append(
                DiagnosticIssue(
                    code="LOAD_BEARING_DEMOLITION",
                    severity="error",
                    items=[wall.id],
                    message=f"严禁拆除承重墙 '{wall.id}' (start={wall.start}, end={wall.end})",
                    fix_suggestions=[
                        f"从 demolished_wall_ids 中移除 '{wall.id}'",
                        "若需增加采光或通行感，请保留该承重墙并改用半开放洞口/隔断设计方案",
                    ],
                )
            )
    return issues


def check_wall_and_boundary_collisions(scene: ResolvedScene) -> list[DiagnosticIssue]:
    """Detect items extending outside outer_boundary or intersecting walls/obstacles."""
    issues: list[DiagnosticIssue] = []
    outer_poly = Polygon(scene.base_shell.outer_boundary)
    wall_polys = [(w, wall_polygon(w)) for w in scene.active_walls]
    openings_by_wall: dict[str, list[Opening]] = {}
    for op in scene.active_openings:
        openings_by_wall.setdefault(op.wall_id, []).append(op)
    room_names = {r.id: r.name for r in scene.rooms}

    for item in scene.items:
        it_poly = item_polygon(item)
        rname = room_names.get(item.room_id, item.room_id)
        z0 = item.computed_transform.z_mm if item.computed_transform else 0.0
        z1 = z0 + item.size_mm[2]

        if not outer_poly.buffer(2.0).contains(it_poly):
            outside_area = it_poly.difference(outer_poly).area
            if outside_area > 50.0:
                issues.append(
                    DiagnosticIssue(
                        code="OUT_OF_BOUNDARY",
                        severity="error",
                        room=rname,
                        items=[item.id],
                        message=f"物品 '{item.id}' 超出建筑外轮廓（越界投影面积 {round(outside_area)}mm²）",
                        fix_suggestions=[
                            f"检查 '{item.id}' 所在房间 '{item.room_id}' 的尺寸或缩小 size_mm / 调整 offset_mm"
                        ],
                    )
                )

        for wall, w_poly in wall_polys:
            eff_w_poly = w_poly
            op_cuts = []
            for op in openings_by_wall.get(wall.id, []):
                if op.sill_mm <= z0 + 5.0 and (op.sill_mm + op.height_mm) >= z1 - 5.0:
                    _, ux, uy, _, _ = wall_unit_vectors(wall)
                    p1 = (wall.start[0] + ux * op.offset_mm, wall.start[1] + uy * op.offset_mm)
                    p2 = (wall.start[0] + ux * (op.offset_mm + op.width_mm), wall.start[1] + uy * (op.offset_mm + op.width_mm))
                    op_cuts.append(LineString([p1, p2]).buffer(wall.thickness_mm / 2.0 + 5.0, cap_style=2))
            if op_cuts:
                eff_w_poly = w_poly.difference(unary_union(op_cuts))
            inter = it_poly.intersection(eff_w_poly)
            if inter.area > 50.0:
                ix1, iy1, ix2, iy2 = inter.bounds
                depth_mm = round(min(ix2 - ix1, iy2 - iy1), 1)
                hint = _penetration_hint(it_poly.bounds, eff_w_poly.bounds)
                issues.append(
                    DiagnosticIssue(
                        code="WALL_COLLISION",
                        severity="error",
                        room=rname,
                        items=[item.id, wall.id],
                        actual_mm=-depth_mm,
                        required_mm=0.0,
                        message=f"物品 '{item.id}' 与墙体 '{wall.id}' 发生穿墙碰撞（侵入约 {depth_mm}mm）",
                        fix_suggestions=[
                            f"方案A: {hint}",
                            f"方案B: 若为贴墙摆放，确认 '{item.id}' 的 placement.wall_id 是否设为 '{wall.id}' 并检查 offset_mm",
                        ],
                    )
                )

        item_top_z = (item.computed_transform.z_mm if item.computed_transform else 0.0) + float(item.size_mm[2])
        for obs in scene.base_shell.fixed_obstacles:
            if obs.kind == "beam" and obs.soffit_z_mm is not None and item_top_z <= float(obs.soffit_z_mm):
                continue
            if obs.kind == "column" and (item.symbol == "column_wrap" or "包柱" in item.name or "包圆柱" in item.name):
                continue
            obs_poly = box(
                obs.center[0] - obs.width_mm / 2.0,
                obs.center[1] - obs.depth_mm / 2.0,
                obs.center[0] + obs.width_mm / 2.0,
                obs.center[1] + obs.depth_mm / 2.0,
            )
            inter = it_poly.intersection(obs_poly)
            if inter.area > 50.0:
                ix1, iy1, ix2, iy2 = inter.bounds
                depth_mm = round(min(ix2 - ix1, iy2 - iy1), 1)
                hint = _penetration_hint(it_poly.bounds, obs_poly.bounds)
                issues.append(
                    DiagnosticIssue(
                        code="OBSTACLE_COLLISION",
                        severity="error",
                        room=rname,
                        items=[item.id, obs.id],
                        actual_mm=-depth_mm,
                        required_mm=0.0,
                        message=f"物品 '{item.id}' 与不可移动立管/梁柱 '{obs.id}' 碰撞（侵入 {depth_mm}mm）",
                        fix_suggestions=[
                            f"方案A: {hint}",
                            f"方案B: 缩短 '{item.id}' 对应方向尺寸至少 {round(depth_mm + 20)}mm 避让 '{obs.id}'",
                        ],
                    )
                )

    return issues


def check_floor_closure(scene: ResolvedScene) -> list[DiagnosticIssue]:
    """Verify total room + wall area approximates outer boundary area within 8%."""
    if not scene.rooms:
        return []
    outer_area = Polygon(scene.base_shell.outer_boundary).area
    if outer_area <= 1.0:
        return []
    rooms_union = unary_union([Polygon(r.polygon) for r in scene.rooms])
    walls_union = unary_union([wall_polygon(w) for w in scene.active_walls]) if scene.active_walls else Polygon()
    covered = rooms_union.union(walls_union).intersection(Polygon(scene.base_shell.outer_boundary)).area
    ratio_diff = abs(outer_area - covered) / outer_area
    if ratio_diff > 0.08:
        pct = round(ratio_diff * 100.0, 1)
        return [
            DiagnosticIssue(
                code="TOPOLOGY_AREA_MISMATCH",
                severity="warning",
                message=f"房间与墙体覆盖面积与外轮廓差值达 {pct}% (>8%)，请核对房间多边形是否遗漏或未闭合",
                fix_suggestions=["检查 rooms[] 多边形顶点是否完整覆盖全部户内区域"],
            )
        ]
    return []
