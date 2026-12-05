"""Headless Blender two-point perspective / birdseye camera solver & render launcher."""

from __future__ import annotations

import json
import math
import subprocess
from pathlib import Path

from shapely.geometry import LineString, Point, Polygon, box
from shapely.ops import polylabel, unary_union

from hd.assets.normalizer import find_blender_binary
from hd.spatial.geom import item_polygon, wall_polygon
from hd.spatial.solver import ResolvedScene

BPY_RUNNER_PATH = Path(__file__).resolve().parent / "bpy_runner.py"


def _room_light_centers_m(scene: ResolvedScene) -> list[list[float]]:
    centers: list[list[float]] = []
    for room in scene.rooms:
        pt = polylabel(Polygon(room.polygon), tolerance=40.0)
        centers.append([round(pt.x / 1000.0, 3), round(pt.y / 1000.0, 3)])
    return centers


def _build_tall_occluders(scene: ResolvedScene):
    geoms = [wall_polygon(w) for w in scene.active_walls]
    for obs in scene.base_shell.fixed_obstacles:
        geoms.append(
            box(
                obs.center[0] - obs.width_mm / 2.0,
                obs.center[1] - obs.depth_mm / 2.0,
                obs.center[0] + obs.width_mm / 2.0,
                obs.center[1] + obs.depth_mm / 2.0,
            )
        )
    for it in scene.items:
        if it.computed_transform is not None and it.size_mm[2] >= 1100.0:
            geoms.append(item_polygon(it))
    return unary_union(geoms) if geoms else Polygon()


def _sample_walkable_candidates(
    room_poly: Polygon,
    tall_occluders,
    fallback_pt: Point,
) -> list[tuple[float, float]]:
    walkable = room_poly.buffer(-420.0)
    if not tall_occluders.is_empty and not walkable.is_empty:
        walkable = walkable.difference(tall_occluders.buffer(250.0))
    if walkable.is_empty:
        walkable = room_poly.buffer(-220.0).difference(tall_occluders)
    if walkable.is_empty:
        return [(fallback_pt.x, fallback_pt.y)]

    geoms = (
        [walkable]
        if walkable.geom_type == "Polygon"
        else [g for g in walkable.geoms if g.geom_type == "Polygon" and not g.is_empty]
    )
    pts: list[tuple[float, float]] = []
    for g in geoms:
        pts.extend((float(x), float(y)) for x, y in g.exterior.coords)
        minx, miny, maxx, maxy = g.bounds
        x = minx + 300.0
        while x < maxx - 100.0:
            y = miny + 300.0
            while y < maxy - 100.0:
                if g.contains(Point(x, y)):
                    pts.append((x, y))
                y += 600.0
            x += 600.0
    return pts or [(fallback_pt.x, fallback_pt.y)]


def _room_target_candidates(room_id: str, room_poly: Polygon, scene: ResolvedScene, tall_occluders) -> tuple[list[tuple[float, float]], list[tuple[float, float]]]:
    free_room = room_poly.difference(tall_occluders) if not tall_occluders.is_empty else room_poly
    if free_room.is_empty:
        free_room = room_poly
    elif free_room.geom_type != "Polygon":
        polys = [g for g in free_room.geoms if g.geom_type == "Polygon" and not g.is_empty]
        free_room = max(polys, key=lambda g: g.area) if polys else room_poly
    fallback = polylabel(free_room, tolerance=40.0)

    room_items = [
        it
        for it in scene.items
        if it.computed_transform is not None and (it.room_id == room_id or room_poly.intersects(item_polygon(it)))
    ]
    item_pts = [(it.computed_transform.x_mm, it.computed_transform.y_mm) for it in room_items]  # type: ignore[union-attr]
    core_items = [
        it for it in room_items if not (it.category in {"cabinet", "wardrobe"} and min(it.size_mm[0], it.size_mm[1]) <= 450.0)
    ] or room_items

    raw_targets: list[tuple[float, float]] = [(fallback.x, fallback.y)]
    if core_items:
        wx = sum(it.computed_transform.x_mm * (it.size_mm[0] * it.size_mm[1]) for it in core_items)  # type: ignore[union-attr]
        wy = sum(it.computed_transform.y_mm * (it.size_mm[0] * it.size_mm[1]) for it in core_items)  # type: ignore[union-attr]
        wsum = sum(it.size_mm[0] * it.size_mm[1] for it in core_items)
        raw_targets.insert(0, (wx / wsum, wy / wsum))
        for it in core_items:
            if it.size_mm[0] * it.size_mm[1] >= 300_000.0:
                raw_targets.append((it.computed_transform.x_mm, it.computed_transform.y_mm))  # type: ignore[union-attr]

    targets: list[tuple[float, float]] = []
    for tx, ty in raw_targets:
        pt = Point(tx, ty)
        if room_poly.contains(pt) and (tall_occluders.is_empty or not tall_occluders.contains(pt)):
            if all(math.hypot(tx - ox, ty - oy) > 150.0 for ox, oy in targets):
                targets.append((tx, ty))
    return (targets or [(fallback.x, fallback.y)]), item_pts


def _frustum_occlusion_area(ex: float, ey: float, tx: float, ty: float, tall_occluders) -> float:
    if tall_occluders.is_empty:
        return 0.0
    dist = math.hypot(tx - ex, ty - ey)
    if dist < 100.0:
        return 1e12
    theta = math.atan2(ty - ey, tx - ex)
    cone_r = min(2200.0, dist)
    cone_pts = [(ex, ey)]
    for deg in (-28.0, -14.0, 0.0, 14.0, 28.0):
        ang = theta + math.radians(deg)
        cone_pts.append((ex + cone_r * math.cos(ang), ey + cone_r * math.sin(ang)))
    near_cone = Polygon(cone_pts)
    los = LineString([(ex, ey), (tx, ty)]).buffer(320.0)
    return float(near_cone.intersection(tall_occluders).area + los.intersection(tall_occluders).area * 2.0)


def compute_camera_pose(
    scene: ResolvedScene,
    view: str,
) -> dict[str, object]:
    """Compute collision- and occlusion-free camera pose for `view` ('birdseye' or room_id)."""
    xs = [pt[0] / 1000.0 for pt in scene.base_shell.outer_boundary]
    ys = [pt[1] / 1000.0 for pt in scene.base_shell.outer_boundary]
    cx, cy = (min(xs) + max(xs)) / 2.0, (min(ys) + max(ys)) / 2.0
    span = max(max(xs) - min(xs), max(ys) - min(ys))
    light_centers = _room_light_centers_m(scene)

    if view == "birdseye":
        return {
            "view": "birdseye",
            "eye_m": [round(cx, 3), round(min(ys) - span * 0.55, 3), round(span * 0.92, 3)],
            "target_m": [round(cx, 3), round(cy, 3), 0.7],
            "focal_mm": 36.0,
            "two_point": False,
            "shift_y": 0.0,
            "hide_room_ceilings": True,
            "room_light_centers_m": light_centers,
        }

    room = next((r for r in scene.rooms if r.id == view), None)
    if room is None:
        avail = [r.id for r in scene.rooms]
        raise ValueError(f"Unknown render view '{view}'; expected 'birdseye' or one of {avail}")

    room_poly = Polygon(room.polygon)
    tall_occluders = _build_tall_occluders(scene)
    targets, item_pts = _room_target_candidates(room.id, room_poly, scene, tall_occluders)
    fallback_pt = polylabel(room_poly, tolerance=40.0)
    candidates = _sample_walkable_candidates(room_poly, tall_occluders, fallback_pt)

    fov_half = math.radians(38.0)
    scored: list[tuple[float, bool, int, float, float, float, float, float]] = []
    for tx, ty in targets:
        for ex, ey in candidates:
            dist = math.hypot(tx - ex, ty - ey)
            if dist < 400.0:
                continue
            occ = _frustum_occlusion_area(ex, ey, tx, ty, tall_occluders)
            theta = math.atan2(ty - ey, tx - ex)
            vis_cnt = sum(
                1
                for ix, iy in item_pts
                if math.hypot(ix - ex, iy - ey) >= 500.0
                and abs((math.atan2(iy - ey, ix - ex) - theta + math.pi) % (2.0 * math.pi) - math.pi) <= fov_half
            )
            scored.append((occ, dist >= 900.0, vis_cnt, dist, ex, ey, tx, ty))

    clear_far = [c for c in scored if c[0] < 1000.0 and c[1]]
    clear_any = clear_far or [c for c in scored if c[0] < 1000.0]
    if clear_any:
        _, _, _, _, ex_mm, ey_mm, tx_mm, ty_mm = max(clear_any, key=lambda c: (c[2], c[3]))
    elif scored:
        _, _, _, _, ex_mm, ey_mm, tx_mm, ty_mm = max(scored, key=lambda c: (-c[0] * 10.0 + c[3], c[2]))
    else:
        ex_mm, ey_mm = fallback_pt.x, fallback_pt.y
        tx_mm, ty_mm = targets[0]

    return {
        "view": view,
        "eye_m": [round(ex_mm / 1000.0, 3), round(ey_mm / 1000.0, 3), 1.38],
        "target_m": [round(tx_mm / 1000.0, 3), round(ty_mm / 1000.0, 3), 1.38],
        "focal_mm": 22.0,
        "two_point": True,
        "shift_y": -0.05,
        "hide_room_ceilings": False,
        "room_light_centers_m": light_centers,
    }


def render_blend_view(
    blend_path: Path,
    resolved_json: Path,
    view: str,
    mode: str,
    out_image: Path,
    *,
    script_only: bool = False,
) -> dict[str, object]:
    """Compute camera pose in `.venv` and invoke Blender `bpy_runner.py render`."""
    if mode not in {"draft", "final"}:
        raise ValueError(f"Invalid render mode '{mode}'; expected 'draft' or 'final'")
    if not resolved_json.exists():
        raise FileNotFoundError(f"Resolved scene JSON not found: {resolved_json}")

    scene = ResolvedScene.model_validate_json(resolved_json.read_text(encoding="utf-8"))
    cam_pose = compute_camera_pose(scene, view)
    out_image.parent.mkdir(parents=True, exist_ok=True)
    cam_cfg_path = out_image.with_suffix(".camera.json")
    cam_cfg_path.write_text(json.dumps({**cam_pose, "mode": mode}, indent=2), encoding="utf-8")

    blender_bin = find_blender_binary()
    if script_only or blender_bin is None:
        return {
            "ok": True,
            "blender_executed": False,
            "blender_binary": blender_bin,
            "camera_json": str(cam_cfg_path),
            "target_image": str(out_image),
            "command": f"blender -b {blend_path} -P {BPY_RUNNER_PATH} -- render {cam_cfg_path} {out_image}",
        }

    if not blend_path.exists():
        raise FileNotFoundError(f"Blend file not found: {blend_path}")

    log_dir = out_image.parent / ".hd_logs"
    log_dir.mkdir(parents=True, exist_ok=True)
    proc = subprocess.run(
        [blender_bin, "-b", str(blend_path), "-P", str(BPY_RUNNER_PATH), "--", "render", str(cam_cfg_path), str(out_image)],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    (log_dir / f"blender_render_{view}_{mode}.log").write_text(
        f"rc={proc.returncode}\nSTDOUT:\n{proc.stdout}\nSTDERR:\n{proc.stderr}\n",
        encoding="utf-8",
    )
    if proc.returncode != 0:
        raise RuntimeError(f"Blender render failed (rc={proc.returncode}); see {log_dir / f'blender_render_{view}_{mode}.log'}")
    return {
        "ok": True,
        "blender_executed": True,
        "camera_json": str(cam_cfg_path),
        "output_image": str(out_image),
    }
