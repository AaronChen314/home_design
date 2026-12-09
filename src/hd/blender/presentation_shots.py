"""Designer client-presentation camera solver: strict orthogonal frontal hero views + 45-deg shallow-DOF macro vignettes."""
from __future__ import annotations

import math
from shapely.geometry import LineString, Point, Polygon
from shapely.ops import polylabel

from hd.blender.auto_render import _build_tall_occluders, _hero_weight, _room_light_centers_m
from hd.spatial.geom import item_polygon
from hd.spatial.solver import ResolvedScene

CARDINAL_DIRS: tuple[tuple[str, float, float, float], ...] = (
    ("N", 0.0, 1.0, 90.0),
    ("S", 0.0, -1.0, -90.0),
    ("E", 1.0, 0.0, 0.0),
    ("W", -1.0, 0.0, 180.0),
)


def _room_items(scene: ResolvedScene, room_id: str, room_poly: Polygon) -> list:
    return [
        it for it in scene.items
        if it.computed_transform is not None
        and (it.room_id == room_id or room_poly.intersects(item_polygon(it)))
        and str(it.symbol or "") not in {"curtain", "sheer", "feature_wall"}
    ]


def _pick_frontal_pose(
    room_id: str, room_name: str, room_poly: Polygon, ritems: list, lights: list[list[float]], *, dir_index: int = 0
) -> dict[str, object]:
    """Compute a strictly orthogonal (0/90/180/270 deg) wall-backed frontal hero pose for a room."""
    rx0, ry0, rx1, ry1 = room_poly.bounds
    rcx, rcy, span_x, span_y = (rx0 + rx1) * 0.5, (ry0 + ry1) * 0.5, rx1 - rx0, ry1 - ry0
    is_bath = "卫" in room_name

    # Score each cardinal look direction by total hero weight near the target wall
    scored: list[tuple[float, str, float, float, float]] = []
    for tag, dx, dy, az in CARDINAL_DIRS:
        w_score = 0.0
        for it in ritems:
            tf = it.computed_transform
            hw = _hero_weight(it)
            if tf is None or hw <= 0.0:
                continue
            proj = ((tf.x_mm - rcx) * dx + (tf.y_mm - rcy) * dy) / max(400.0, (span_x if abs(dx) > 0.5 else span_y) * 0.5)
            if proj >= -0.15:
                w_score += hw * (1.0 + max(0.0, proj))
        # Prefer looking along the shorter span only if wide enough, otherwise along longer axis for baths/corridors
        axis_span = span_x if abs(dx) > 0.5 else span_y
        cross_span = span_y if abs(dx) > 0.5 else span_x
        if is_bath:
            w_score *= 1.35 if axis_span <= cross_span * 0.85 else 0.75
        scored.append((w_score, tag, dx, dy, az))
    scored.sort(key=lambda x: x[0], reverse=True)
    _, tag, dx, dy, az = scored[min(dir_index, len(scored) - 1)]

    # Anchor camera on the room centerline (weighted slightly toward hero items along cross axis)
    cross_items = [(it, _hero_weight(it)) for it in ritems if it.computed_transform is not None and _hero_weight(it) > 0.0]
    if cross_items:
        wsum = sum(w for _, w in cross_items)
        hcx = sum(it.computed_transform.x_mm * w for it, w in cross_items) / wsum
        hcy = sum(it.computed_transform.y_mm * w for it, w in cross_items) / wsum
        ax_x = rcx * 0.65 + hcx * 0.35 if abs(dy) > 0.5 else rcx
        ax_y = rcy * 0.65 + hcy * 0.35 if abs(dx) > 0.5 else rcy
    else:
        ax_x, ax_y = rcx, rcy

    # Back camera behind opposite wall to achieve distortion-free 24-28mm full-wall framing
    back_wall_pos = (ry0 if dy > 0 else ry1) if abs(dy) > 0.5 else (rx0 if dx > 0 else rx1)
    target_wall_pos = (ry1 if dy > 0 else ry0) if abs(dy) > 0.5 else (rx1 if dx > 0 else rx0)
    axis_span = abs(target_wall_pos - back_wall_pos)
    pull_back = 1350.0 if axis_span < 3200.0 else (1050.0 if axis_span < 5200.0 else 750.0)

    # Check depth of any tall cabinet sitting against the back wall so clip_start clears it cleanly
    back_cab_depth = 0.0
    for it in ritems:
        if it.computed_transform is None or (it.computed_transform.z_mm + it.size_mm[2]) < 750.0:
            continue
        bx0, by0, bx1, by1 = item_polygon(it).bounds
        if abs(dy) > 0.5:
            dist_to_back = (by0 - ry0) if dy > 0 else (ry1 - by1)
            if dist_to_back < 180.0 and (by1 - by0) < axis_span * 0.35:
                back_cab_depth = max(back_cab_depth, (by1 - ry0) if dy > 0 else (ry1 - by0))
        else:
            dist_to_back = (bx0 - rx0) if dx > 0 else (rx1 - bx1)
            if dist_to_back < 180.0 and (bx1 - bx0) < axis_span * 0.35:
                back_cab_depth = max(back_cab_depth, (bx1 - rx0) if dx > 0 else (rx1 - bx0))

    if abs(dy) > 0.5:
        ex, ey = ax_x, back_wall_pos - dy * pull_back
        tx, ty = ax_x, target_wall_pos - dy * 220.0
    else:
        ex, ey = back_wall_pos - dx * pull_back, ax_y
        tx, ty = target_wall_pos - dx * 220.0, ax_y

    clip_m = round(max(0.15, (pull_back + back_cab_depth + 90.0) / 1000.0), 3)
    focal = 28.0 if is_bath else (24.0 if axis_span >= 4500.0 else 25.0)
    eye_z = 1.24 if (is_bath or "餐" in room_name or "厨" in room_name) else 1.22
    shift_y = -0.05 if is_bath else -0.04
    return {
        "view": room_id, "camera_style": "presentation", "shot_role": f"frontal_{tag}",
        "azimuth_deg": az, "eye_m": [round(ex / 1000.0, 3), round(ey / 1000.0, 3), eye_z],
        "target_m": [round(tx / 1000.0, 3), round(ty / 1000.0, 3), eye_z],
        "focal_mm": focal, "clip_start": clip_m, "two_point": True, "shift_y": shift_y,
        "hide_room_ceilings": False, "room_light_centers_m": lights,
    }


def _pick_macro_pose(
    scene: ResolvedScene, room_id: str, room_name: str, room_poly: Polygon, ritems: list, lights: list[list[float]]
) -> dict[str, object] | None:
    """Compute a 45-deg telephoto shallow-DOF macro vignette pose targeting the room's hero detail."""
    ranked = sorted(
        [(it, _hero_weight(it)) for it in ritems if it.computed_transform is not None and _hero_weight(it) > 0.0],
        key=lambda x: x[1], reverse=True,
    )
    if not ranked:
        return None
    hero = ranked[0][0]
    tf = hero.computed_transform
    hx, hy = float(tf.x_mm), float(tf.y_mm)
    hz_m = max(0.58, min(1.48, (float(tf.z_mm) + min(float(hero.size_mm[2]) * 0.65, 920.0)) / 1000.0))
    tall_occ = _build_tall_occluders(scene)
    walk = room_poly.buffer(-220.0)
    if not tall_occ.is_empty and not walk.is_empty:
        walk_free = walk.difference(tall_occ.buffer(140.0))
        if not walk_free.is_empty:
            walk = walk_free

    best: tuple[float, float, float, float] | None = None
    for deg in (45.0, 135.0, -45.0, -135.0):
        rad = math.radians(deg)
        for dist_mm in (1850.0, 1600.0, 2150.0, 1350.0):
            ex, ey = hx + dist_mm * math.cos(rad), hy + dist_mm * math.sin(rad)
            pt = Point(ex, ey)
            if not walk.contains(pt):
                continue
            occ = LineString([(ex, ey), (hx, hy)]).buffer(140.0).intersection(tall_occ).area if not tall_occ.is_empty else 0.0
            score = -occ - abs(dist_mm - 1850.0) * 0.5
            if best is None or score > best[0]:
                best = (score, ex, ey, dist_mm)
    if best is None:
        pt = polylabel(walk if not walk.is_empty else room_poly, tolerance=40.0)
        ex, ey = float(pt.x), float(pt.y)
        dist_mm = max(1200.0, math.hypot(hx - ex, hy - ey))
    else:
        _, ex, ey, dist_mm = best

    eye_z = round(min(1.48, max(0.90, hz_m + 0.16)), 2)
    dist_m = round(math.hypot(hx - ex, hy - ey, (hz_m - eye_z) * 1000.0) / 1000.0, 2)
    return {
        "view": room_id, "camera_style": "presentation", "shot_role": "macro_45",
        "azimuth_deg": round(math.degrees(math.atan2(hy - ey, hx - ex)), 1),
        "eye_m": [round(ex / 1000.0, 3), round(ey / 1000.0, 3), eye_z],
        "target_m": [round(hx / 1000.0, 3), round(hy / 1000.0, 3), round(hz_m, 2)],
        "focal_mm": 54.0 if "卫" not in room_name else 52.0, "clip_start": 0.12,
        "two_point": False, "shift_y": 0.0, "dof_fstop": 3.2, "focus_distance_m": dist_m,
        "hide_room_ceilings": False, "room_light_centers_m": lights,
    }


def compute_presentation_views(
    scene: ResolvedScene, target_room_ids: list[str], *, angles_per_room: int = 2
) -> list[dict[str, object]]:
    """Generate designer client-presentation views: strict orthogonal frontal hero views + 45-deg shallow-DOF macros."""
    lights = _room_light_centers_m(scene)
    room_map = {r.id: r for r in scene.rooms}
    poses: list[dict[str, object]] = []
    for rid in target_room_ids:
        room = room_map.get(rid)
        if room is None:
            continue
        poly = Polygon(room.polygon)
        if poly.area < 2_200_000.0:
            continue
        ritems = _room_items(scene, rid, poly)
        frontal = _pick_frontal_pose(rid, room.name, poly, ritems, lights, dir_index=0)
        poses.append({**frontal, "label": f"{room.name} ({rid}) · 正视大场景", "angle_badge": "正视大场景"})
        if angles_per_room >= 2:
            if (macro := _pick_macro_pose(scene, rid, room.name, poly, ritems, lights)) is not None:
                poses.append({**macro, "label": f"{room.name} ({rid}) · 45° 微距特写", "angle_badge": "45° 微距 · f/3.2"})
        if angles_per_room >= 3 and poly.area >= 16_000_000.0:
            frontal2 = _pick_frontal_pose(rid, room.name, poly, ritems, lights, dir_index=1)
            poses.append({**frontal2, "label": f"{room.name} ({rid}) · 对向正视", "angle_badge": "对向正视"})
    return poses
