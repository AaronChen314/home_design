"""3D vertical spatial validation rules: soffit dust-trap gaps, window blocking, and Z-overlaps."""

from __future__ import annotations

from shapely.geometry import LineString, Polygon

from hd.schema import DiagnosticIssue, Opening, SceneItem, Wall
from hd.spatial.geom import item_polygon, wall_unit_vectors
from hd.spatial.solver import ResolvedScene, room_target_soffit_mm

__all__ = ["check_vertical_3d_rules", "room_target_soffit_mm"]


def _is_ignored_drape_or_rug(item: SceneItem) -> bool:
    if item.symbol in {"curtain", "sheer"}:
        return True
    low = f"{item.id} {item.name} {item.asset_id or ''}".lower()
    return any(k in low for k in ("curtain", "sheer", "rug", "carpet", "窗帘", "纱帘", "地毯"))


def _build_window_entries(
    scene: ResolvedScene,
) -> list[tuple[Opening, Wall, float, float, Polygon]]:
    wall_map = {w.id: w for w in scene.active_walls}
    entries: list[tuple[Opening, Wall, float, float, Polygon]] = []
    for op in scene.active_openings:
        if op.kind != "window":
            continue
        wall = wall_map.get(op.wall_id)
        if wall is None:
            continue
        _, ux, uy, _, _ = wall_unit_vectors(wall)
        p1 = (wall.start[0] + ux * op.offset_mm, wall.start[1] + uy * op.offset_mm)
        p2 = (
            wall.start[0] + ux * (op.offset_mm + op.width_mm),
            wall.start[1] + uy * (op.offset_mm + op.width_mm),
        )
        win_poly = LineString([p1, p2]).buffer(wall.thickness_mm / 2.0, cap_style=2)
        entries.append((op, wall, ux, uy, win_poly))
    return entries


def check_vertical_3d_rules(scene: ResolvedScene) -> list[DiagnosticIssue]:
    """Validate cabinet-to-soffit dust gaps, wall-cabinet window occlusions, and 3D elevated overlaps."""
    issues: list[DiagnosticIssue] = []
    room_names = {r.id: r.name for r in scene.rooms}
    item_polys = {it.id: item_polygon(it) for it in scene.items if it.computed_transform is not None}
    win_entries = _build_window_entries(scene)

    for item in scene.items:
        if item.computed_transform is None or item.category not in {"cabinet", "wardrobe"}:
            continue
        z0 = float(item.computed_transform.z_mm)
        top_z = z0 + float(item.size_mm[2])
        rname = room_names.get(item.room_id, item.room_id)

        if top_z >= 1900.0:
            soffit_z = room_target_soffit_mm(rname, item.room_id, scene.base_shell)
            raw_gap = soffit_z - top_z
            if 15.0 <= raw_gap <= 180.0:
                gap = round(raw_gap, 1)
                target_h = round(soffit_z - z0, 1)
                issues.append(
                    DiagnosticIssue(
                        code="CABINET_NEAR_SOFFIT_GAP",
                        severity="warning",
                        room=rname,
                        items=[item.id],
                        actual_mm=gap,
                        required_mm=0.0,
                        message=(
                            f"柜体 '{item.id}' 顶面 +{round(top_z)}mm 距吊顶底 +{round(soffit_z)}mm "
                            f"残留 {gap}mm 卫生积灰缝"
                        ),
                        fix_suggestions=[
                            f"方案A: 设置 '{item.id}' 的 lod200.align_top = \"soffit\" 自动齐平吊顶",
                            f"方案B: 将 '{item.id}' 高度 height_mm (size_mm[2]) 调整为 {target_h}mm",
                        ],
                    )
                )

        if z0 >= 1000.0:
            it_poly = item_polys[item.id]
            for op, wall, ux, uy, win_poly in win_entries:
                if it_poly.distance(win_poly) > 280.0:
                    continue
                us = [
                    (vx - wall.start[0]) * ux + (vy - wall.start[1]) * uy
                    for vx, vy in it_poly.exterior.coords
                ]
                h_ov = min(max(us), op.offset_mm + op.width_mm) - max(min(us), op.offset_mm)
                if h_ov <= 60.0:
                    continue
                op_z0 = float(op.sill_mm)
                op_z1 = float(op.sill_mm + op.height_mm)
                z_ov = min(top_z, op_z1) - max(z0, op_z0)
                if z_ov <= 40.0:
                    continue
                h_ov_r, z_ov_r = round(h_ov, 1), round(z_ov, 1)
                issues.append(
                    DiagnosticIssue(
                        code="WALL_CABINET_BLOCKS_WINDOW",
                        severity="warning",
                        room=rname,
                        items=[item.id, op.id],
                        actual_mm=-h_ov_r,
                        required_mm=0.0,
                        message=(
                            f"悬挑柜 '{item.id}' 遮挡窗洞 '{op.id}' "
                            f"（水平重叠 {h_ov_r}mm，竖向重叠 {z_ov_r}mm）"
                        ),
                        fix_suggestions=[
                            f"方案A: 将 '{item.id}' 沿墙水平移出窗洞 '{op.id}' 范围至少 {h_ov_r}mm 或缩短柜宽",
                            f"方案B: 提高 '{item.id}' 底标高至窗顶 +{round(op_z1)}mm 以上或改设无窗墙面",
                        ],
                    )
                )

    elevated = [
        (it, item_polys[it.id], float(it.computed_transform.z_mm))
        for it in scene.items
        if it.computed_transform is not None
        and it.computed_transform.z_mm > 50.0
        and not _is_ignored_drape_or_rug(it)
    ]
    for i in range(len(elevated)):
        it_a, pa, za0 = elevated[i]
        za1 = za0 + float(it_a.size_mm[2])
        for j in range(i + 1, len(elevated)):
            it_b, pb, zb0 = elevated[j]
            if it_a.room_id != it_b.room_id:
                continue
            zb1 = zb0 + float(it_b.size_mm[2])
            z_ov = min(za1, zb1) - max(za0, zb0)
            if z_ov <= 30.0:
                continue
            inter = pa.intersection(pb)
            if inter.area <= 25000.0:
                continue
            z_ov_r = round(z_ov, 1)
            issues.append(
                DiagnosticIssue(
                    code="VERTICAL_3D_OVERLAP",
                    severity="error",
                    room=room_names.get(it_a.room_id, it_a.room_id),
                    items=[it_a.id, it_b.id],
                    actual_mm=-z_ov_r,
                    required_mm=0.0,
                    message=(
                        f"悬空物品 '{it_a.id}' 与 '{it_b.id}' 发生三维立体碰撞 "
                        f"（投影重叠面积 {round(inter.area)}mm²，竖向重叠 {z_ov_r}mm）"
                    ),
                    fix_suggestions=[
                        f"方案A: 调整 '{it_a.id}' 或 '{it_b.id}' 的安装标高 z_mm 错开至少 {round(z_ov + 20)}mm",
                        f"方案B: 沿水平方向错开 '{it_a.id}' 与 '{it_b.id}' 消除重叠",
                    ],
                )
            )
    return issues
