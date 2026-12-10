"""Additional ergonomic and area checks: tall-item window block, sliding door, curtain zone, room area."""

from __future__ import annotations

from shapely.geometry import LineString, Polygon

from hd.schema import DiagnosticIssue, Opening, SceneItem, Wall
from hd.spatial.geom import item_polygon, wall_unit_vectors
from hd.spatial.solver import ResolvedScene

_LOW_EXEMPT_TOKENS = ("nightstand", "bedside", "床头柜", "sill", "飘窗", "curtain", "sheer", "窗帘", "纱帘", "rug", "地毯")


def _is_curtain(item: SceneItem) -> bool:
    if item.symbol in {"curtain", "sheer"}:
        return True
    low = f"{item.id} {item.name}".lower()
    return any(k in low for k in ("curtain", "sheer", "窗帘", "纱帘"))


def _is_curtain_exempt(item: SceneItem) -> bool:
    if _is_curtain(item) or item.symbol == "sill":
        return True
    low = f"{item.id} {item.name}".lower()
    return any(k in low for k in _LOW_EXEMPT_TOKENS)


def _opening_segment(op: Opening, wall: Wall) -> tuple[LineString, float, float]:
    _, ux, uy, _, _ = wall_unit_vectors(wall)
    p1 = (wall.start[0] + ux * op.offset_mm, wall.start[1] + uy * op.offset_mm)
    p2 = (wall.start[0] + ux * (op.offset_mm + op.width_mm), wall.start[1] + uy * (op.offset_mm + op.width_mm))
    return LineString([p1, p2]), ux, uy


def check_tall_items_block_window(scene: ResolvedScene) -> list[DiagnosticIssue]:
    """Warn when floor-standing tall cabinets/appliances rise above sill within 400mm of a window."""
    issues: list[DiagnosticIssue] = []
    wall_map = {w.id: w for w in scene.active_walls}
    room_names = {r.id: r.name for r in scene.rooms}
    wins = [
        (op, wall_map[op.wall_id], *_opening_segment(op, wall_map[op.wall_id]))
        for op in scene.active_openings
        if op.kind == "window" and op.wall_id in wall_map
    ]
    if not wins:
        return issues

    curt_polys = [item_polygon(it) for it in scene.items if it.computed_transform is not None and _is_curtain(it)]

    for item in scene.items:
        if item.computed_transform is None or _is_curtain_exempt(item):
            continue
        if item.category not in {"cabinet", "wardrobe", "appliance"}:
            continue
        z0 = float(item.computed_transform.z_mm)
        if z0 >= 1000.0:
            continue
        top_z = z0 + float(item.size_mm[2])
        it_poly = item_polygon(item)
        for op, wall, seg, ux, uy in wins:
            if top_z <= op.sill_mm + 40.0 or z0 >= op.sill_mm + op.height_mm - 40.0:
                continue
            if op.sill_mm <= 450.0 and top_z <= 920.0 and (op.sill_mm + op.height_mm) >= 1800.0:
                continue
            win_box = seg.buffer(wall.thickness_mm / 2.0, cap_style=2)
            dist = it_poly.distance(win_box)
            if dist > 400.0:
                continue
            if dist >= 180.0 and any(cp.distance(win_box) < dist and cp.distance(it_poly) < 120.0 for cp in curt_polys):
                continue
            us = [(vx - wall.start[0]) * ux + (vy - wall.start[1]) * uy for vx, vy in it_poly.exterior.coords]
            ov_a, ov_b = max(min(us), op.offset_mm), min(max(us), op.offset_mm + op.width_mm)
            h_ov = ov_b - ov_a
            if h_ov <= 60.0:
                continue
            at_corner = (ov_a <= op.offset_mm + 25.0) or (ov_b >= op.offset_mm + op.width_mm - 25.0)
            if op.sill_mm <= 450.0 and at_corner and h_ov <= 660.0 and (op.width_mm - h_ov) >= 700.0:
                continue
            issues.append(
                DiagnosticIssue(
                    code="TALL_ITEM_BLOCKS_WINDOW",
                    severity="warning",
                    room=room_names.get(item.room_id, item.room_id),
                    items=[item.id, op.id],
                    actual_mm=round(top_z - op.sill_mm, 1),
                    required_mm=0.0,
                    message=(
                        f"落地高构件 '{item.id}' 顶高 +{round(top_z)}mm 高于窗台 +{round(op.sill_mm)}mm，"
                        f"在窗洞 '{op.id}' 前 400mm 内遮挡采光（水平重叠 {round(h_ov, 1)}mm）"
                    ),
                    fix_suggestions=[
                        f"将 '{item.id}' 沿墙移出窗洞 '{op.id}' 范围至少 {round(h_ov)}mm",
                        f"或降低 '{item.id}' 高度至窗台 +{round(op.sill_mm)}mm 以下",
                    ],
                )
            )
    return issues


def check_sliding_door_blocked(scene: ResolvedScene) -> list[DiagnosticIssue]:
    """Warn when furniture encroaches within 400mm clear passage in front of a sliding door."""
    issues: list[DiagnosticIssue] = []
    wall_map = {w.id: w for w in scene.active_walls}
    room_names = {r.id: r.name for r in scene.rooms}
    item_polys = [(it, item_polygon(it)) for it in scene.items if it.computed_transform is not None and not _is_curtain(it)]

    for op in scene.active_openings:
        if op.kind != "sliding_door" or op.wall_id not in wall_map:
            continue
        wall = wall_map[op.wall_id]
        seg, ux, uy = _opening_segment(op, wall)
        zone = seg.buffer(wall.thickness_mm / 2.0 + 400.0, cap_style=2)
        op_top = float(op.sill_mm + op.height_mm)
        hits: list[tuple[SceneItem, float, float, float]] = []
        for item, it_poly in item_polys:
            z0 = float(item.computed_transform.z_mm) if item.computed_transform else 0.0
            if z0 >= op_top - 10.0 or z0 + float(item.size_mm[2]) <= op.sill_mm + 10.0:
                continue
            inter = zone.intersection(it_poly)
            if inter.area <= 5000.0:
                continue
            ix1, iy1, ix2, iy2 = inter.bounds
            intrude = round(min(ix2 - ix1, iy2 - iy1), 1)
            us = [(vx - wall.start[0]) * ux + (vy - wall.start[1]) * uy for vx, vy in inter.exterior.coords]
            hits.append((item, intrude, max(op.offset_mm, min(us)), min(op.offset_mm + op.width_mm, max(us))))
        if not hits:
            continue
        if op.width_mm >= 1800.0:
            spans = sorted((a, b) for _, _, a, b in hits if b > a)
            pts = [op.offset_mm]
            for a, b in spans:
                if a > pts[-1]:
                    pts.extend([a, b])
                else:
                    pts[-1] = max(pts[-1], b)
            pts.append(op.offset_mm + op.width_mm)
            max_clear = max((pts[i + 1] - pts[i] for i in range(0, len(pts) - 1, 2)), default=0.0)
            if max_clear >= max(900.0, op.width_mm * 0.45):
                continue
        for item, intrude, _, _ in hits:
            issues.append(
                DiagnosticIssue(
                    code="SLIDING_DOOR_BLOCKED",
                    severity="warning",
                    room=room_names.get(item.room_id, item.room_id),
                    items=[op.id, item.id],
                    actual_mm=-intrude,
                    required_mm=400.0,
                    message=f"推拉门 '{op.id}' 前 400mm 通道区被 '{item.id}' 遮挡（侵入约 {intrude}mm）",
                    fix_suggestions=[
                        f"将 '{item.id}' 收进门旁墙垛或退让至少 {round(intrude + 30)}mm",
                    ],
                )
            )
    return issues


def check_curtain_zone_blocked(scene: ResolvedScene) -> list[DiagnosticIssue]:
    """Warn when tall floor furniture (>600mm) blocks a curtain without leaving a >=150mm pocket."""
    issues: list[DiagnosticIssue] = []
    room_names = {r.id: r.name for r in scene.rooms}
    curtains = [(it, item_polygon(it)) for it in scene.items if it.computed_transform is not None and _is_curtain(it)]
    if not curtains:
        return issues

    for item in scene.items:
        if item.computed_transform is None or _is_curtain_exempt(item):
            continue
        z0 = float(item.computed_transform.z_mm)
        if z0 >= 100.0 or float(item.size_mm[2]) <= 600.0:
            continue
        it_poly = item_polygon(item)
        for curt, c_poly in curtains:
            if curt.room_id != item.room_id:
                continue
            inter = c_poly.buffer(150.0, cap_style=2, join_style=2).intersection(it_poly)
            if inter.area <= 2500.0:
                continue
            gap = round(c_poly.distance(it_poly), 1)
            curt_thick = min(float(curt.size_mm[0]), float(curt.size_mm[1]))
            cx1, cy1, cx2, cy2 = c_poly.bounds
            bx1, by1, bx2, by2 = it_poly.bounds
            along_x = (cx2 - cx1) >= (cy2 - cy1)
            raw_span = (min(cx2, bx2) - max(cx1, bx1)) if along_x else (min(cy2, by2) - max(cy1, by1))
            if gap >= 20.0 and curt_thick + gap >= 150.0 and raw_span <= 750.0:
                continue
            issues.append(
                DiagnosticIssue(
                    code="CURTAIN_ZONE_BLOCKED",
                    severity="warning",
                    room=room_names.get(item.room_id, item.room_id),
                    items=[curt.id, item.id],
                    actual_mm=gap,
                    required_mm=150.0,
                    message=f"'{item.id}'（高 {round(item.size_mm[2])}mm）紧贴窗帘 '{curt.id}'（间距 {gap}mm < 150mm）",
                    fix_suggestions=[
                        f"将 '{item.id}' 离窗帘方向退让至少 {round(max(150.0 - gap, 50.0))}mm 以保留窗帘垂坠活动区",
                    ],
                )
            )
    return issues


def check_room_area_mismatch(scene: ResolvedScene) -> list[DiagnosticIssue]:
    """Compare solved room polygon area against optional annotated expected_area_m2."""
    issues: list[DiagnosticIssue] = []
    for room in scene.rooms:
        if room.expected_area_m2 is None:
            continue
        actual_m2 = round(Polygon(room.polygon).area / 1_000_000.0, 2)
        diff = abs(actual_m2 - room.expected_area_m2)
        tol = max(0.4, room.expected_area_m2 * 0.06)
        if diff > tol:
            issues.append(
                DiagnosticIssue(
                    code="ROOM_AREA_MISMATCH",
                    severity="warning",
                    room=room.name,
                    items=[room.id],
                    actual_mm=actual_m2,
                    required_mm=room.expected_area_m2,
                    message=(
                        f"房间 '{room.name}' 实测净面积 {actual_m2}㎡ 与标称 {room.expected_area_m2}㎡ "
                        f"相差 {round(diff, 2)}㎡（超容差 {round(tol, 2)}㎡，核查漏墙合并或墙位偏移）"
                    ),
                    fix_suggestions=[
                        f"核对 '{room.id}' 多边形边界与相邻隔墙厚度/位置，或确认原图是否按建筑面积标注",
                    ],
                )
            )
    return issues


def check_ergo_extra_rules(scene: ResolvedScene) -> list[DiagnosticIssue]:
    """Run all 4 extended ergonomic and area checks."""
    return [
        *check_tall_items_block_window(scene),
        *check_sliding_door_blocked(scene),
        *check_curtain_zone_blocked(scene),
        *check_room_area_mismatch(scene),
    ]
