"""Headless Blender two-point perspective / wall-back architectural camera solver & render launcher."""
from __future__ import annotations

import json
import math
import subprocess
from pathlib import Path

from shapely.geometry import LineString, Point, Polygon, box
from shapely.ops import polylabel, unary_union

from hd.assets.normalizer import find_blender_binary
from hd.spatial.geom import item_polygon, wall_polygon, wall_unit_vectors
from hd.spatial.solver import ResolvedScene

BPY_RUNNER_PATH = Path(__file__).resolve().parent / "bpy_runner.py"


def _room_light_centers_m(scene: ResolvedScene) -> list[list[float]]:
    return [[round((pt := polylabel(Polygon(r.polygon), tolerance=40.0)).x / 1000.0, 3), round(pt.y / 1000.0, 3)] for r in scene.rooms]


def _hero_weight(it) -> float:
    nm, sym, cat = it.name, str(it.symbol or ""), it.category
    if sym in {"curtain", "sheer", "feature_wall"}: return 0.0
    area = min(1_600_000.0, max(350_000.0, float(it.size_mm[0]) * float(it.size_mm[1])))
    if any(k in nm for k in ("浴室柜", "台盆", "洗漱")) or sym in {"sink_cabinet", "cooktop_cabinet"} or cat in {"bed", "sofa"}: return area * 4.2
    if cat in {"table", "desk"} or sym in {"fireplace", "sill", "tatami"} or any(k in nm for k in ("淋浴", "餐桌", "茶几", "书柜", "西厨")): return area * 2.6
    if cat == "sanitary" or "马桶" in nm or sym.startswith("shower"): return area * 2.2
    return area * (0.45 if float(it.size_mm[2]) >= 2000.0 else 0.9)


def _build_tall_occluders(scene: ResolvedScene):
    geoms = [wall_polygon(w) for w in scene.active_walls]
    for obs in scene.base_shell.fixed_obstacles:
        if obs.soffit_z_mm is None or obs.soffit_z_mm < 1900.0:
            hw, hd = obs.width_mm / 2.0, obs.depth_mm / 2.0
            geoms.append(box(obs.center[0] - hw, obs.center[1] - hd, obs.center[0] + hw, obs.center[1] + hd))
    for it in scene.items:
        sym = str(it.symbol or "")
        if it.computed_transform is not None and it.computed_transform.z_mm < 1200.0 and (it.computed_transform.z_mm + it.size_mm[2]) >= 1100.0 and not sym.startswith("shower") and sym not in {"curtain", "sheer"}:
            geoms.append(item_polygon(it))
    return unary_union(geoms) if geoms else Polygon()


def _door_leaf_union(scene: ResolvedScene):
    wmap, polys = {w.id: w for w in scene.active_walls}, []
    for op in scene.active_openings:
        w = wmap.get(op.wall_id)
        if w is None or op.kind != "door": continue
        _, ux, uy, _, _ = wall_unit_vectors(w)
        rz, ow = math.atan2(uy, ux), op.width_mm
        cx, cy = w.start[0] + ux * (op.offset_mm + ow / 2.0), w.start[1] + uy * (op.offset_mm + ow / 2.0)
        lw, ang = max(200.0, ow - 24.0), rz + (-1.0 if str(op.swing).endswith("right") else 1.0) * math.radians(8.0)
        hx, hy = cx - ux * (ow / 2.0 - 16.0), cy - uy * (ow / 2.0 - 16.0)
        polys.append(LineString([(hx, hy), (hx + lw * math.cos(ang), hy + lw * math.sin(ang))]).buffer(52.0))
    return unary_union(polys) if polys else Polygon()


def _window_avoid_and_centers(scene: ResolvedScene) -> tuple[object, dict[str, list[tuple[float, float]]]]:
    wmap, zones, by_room = {w.id: w for w in scene.active_walls}, [], {}
    for op in scene.active_openings:
        w = wmap.get(op.wall_id)
        if w is None or op.kind not in {"window", "sliding_door"}: continue
        _, ux, uy, _, _ = wall_unit_vectors(w)
        seg = LineString([(w.start[0] + ux * op.offset_mm, w.start[1] + uy * op.offset_mm), (w.start[0] + ux * (op.offset_mm + op.width_mm), w.start[1] + uy * (op.offset_mm + op.width_mm))])
        zones.append(seg.buffer(w.thickness_mm / 2.0 + 400.0))
        for rid in w.room_ids: by_room.setdefault(rid, []).append((seg.centroid.x, seg.centroid.y))
    return (unary_union(zones) if zones else Polygon()), by_room


def _sample_walkable_candidates(room_poly: Polygon, tall_occluders, fallback_pt: Point, win_avoid=None) -> list[tuple[float, float]]:
    walkable = room_poly.buffer(-420.0)
    if not tall_occluders.is_empty and not walkable.is_empty: walkable = walkable.difference(tall_occluders.buffer(250.0))
    if win_avoid is not None and not win_avoid.is_empty and not walkable.difference(win_avoid).is_empty: walkable = walkable.difference(win_avoid)
    if walkable.is_empty: walkable = room_poly.buffer(-220.0).difference(tall_occluders)
    if walkable.is_empty: return [(fallback_pt.x, fallback_pt.y)]
    geoms = [walkable] if walkable.geom_type == "Polygon" else [g for g in walkable.geoms if g.geom_type == "Polygon" and not g.is_empty]
    pts: list[tuple[float, float]] = []
    for g in geoms:
        pts.extend((float(x), float(y)) for x, y in g.exterior.coords)
        minx, miny, maxx, maxy = g.bounds
        x = minx + 260.0
        while x < maxx - 90.0:
            y = miny + 260.0
            while y < maxy - 90.0:
                if g.contains(Point(x, y)): pts.append((x, y))
                y += 460.0
            x += 460.0
    return pts or [(fallback_pt.x, fallback_pt.y)]


def _room_target_candidates(room_id: str, room_poly: Polygon, scene: ResolvedScene, tall_occluders) -> tuple[list[tuple[float, float]], list[tuple[object, Polygon, float]]]:
    free_room = room_poly.difference(tall_occluders) if not tall_occluders.is_empty else room_poly
    if free_room.is_empty: free_room = room_poly
    elif free_room.geom_type != "Polygon":
        polys = [g for g in free_room.geoms if g.geom_type == "Polygon" and not g.is_empty]
        free_room = max(polys, key=lambda g: g.area) if polys else room_poly
    fallback = polylabel(free_room, tolerance=40.0)
    room_items = [it for it in scene.items if it.computed_transform is not None and (it.room_id == room_id or room_poly.intersects(item_polygon(it)))]
    weighted = [(it, item_polygon(it), _hero_weight(it)) for it in room_items if _hero_weight(it) > 0.0]
    raw_targets: list[tuple[float, float]] = [(fallback.x, fallback.y)]
    if weighted:
        wsum = sum(w for _, _, w in weighted)
        raw_targets.insert(0, (sum(it.computed_transform.x_mm * w for it, _, w in weighted) / wsum, sum(it.computed_transform.y_mm * w for it, _, w in weighted) / wsum))  # type: ignore[union-attr]
        for it, _, w in sorted(weighted, key=lambda x: x[2], reverse=True)[:5]:
            if w >= 600_000.0: raw_targets.append((it.computed_transform.x_mm, it.computed_transform.y_mm))  # type: ignore[union-attr]
    targets: list[tuple[float, float]] = []
    for tx, ty in raw_targets:
        pt = Point(tx, ty)
        if room_poly.contains(pt) and (tall_occluders.is_empty or not tall_occluders.contains(pt)) and all(math.hypot(tx - ox, ty - oy) > 150.0 for ox, oy in targets):
            targets.append((tx, ty))
    return (targets or [(fallback.x, fallback.y)]), weighted


def _frustum_occlusion_area(ex: float, ey: float, tx: float, ty: float, tall_occluders) -> float:
    if tall_occluders.is_empty: return 0.0
    if (dist := math.hypot(tx - ex, ty - ey)) < 100.0: return 1e12
    theta, cone_r = math.atan2(ty - ey, tx - ex), min(2200.0, dist)
    cone_pts = [(ex, ey), *((ex + cone_r * math.cos(theta + math.radians(d)), ey + cone_r * math.sin(theta + math.radians(d))) for d in (-28.0, -14.0, 0.0, 14.0, 28.0))]
    los = LineString([(ex, ey), (tx, ty)]).buffer(300.0, cap_style=2)
    return float(Polygon(cone_pts).intersection(tall_occluders).area + los.intersection(tall_occluders).area * 2.0)


def _peripheral_sliver_area(ex: float, ey: float, tx: float, ty: float, tall_occluders, hfov_deg: float) -> float:
    if tall_occluders.is_empty: return 0.0
    if (dist := math.hypot(tx - ex, ty - ey)) < 200.0: return 1e9
    th, r, area = math.atan2(ty - ey, tx - ex), min(1800.0, dist * 0.85), 0.0
    for sgn in (-1.0, 1.0):
        pts = [(ex, ey), *((ex + r * math.cos(th + math.radians(sgn * d)), ey + r * math.sin(th + math.radians(sgn * d))) for d in (22.0, 28.0, 34.0, max(35.0, hfov_deg + 2.5)))]
        area += Polygon(pts).intersection(tall_occluders).area
    return float(area)


def _solve_wall_back_pose(room_name: str, room_poly: Polygon, scene: ResolvedScene, ritems: list, weighted: list, tall_occ, win_pts: list[tuple[float, float]]) -> tuple[float, float, float, float, float, float, float] | None:
    focal = 32.0 if ("卫" in room_name or room_poly.area < 8_000_000.0) else 29.0
    tan_h, hfov_half = 18.0 / focal, max(math.radians(30.0), math.atan(18.0 / focal))
    solid_items = [item_polygon(it) for it in ritems if (it.computed_transform.z_mm + it.size_mm[2]) >= 450.0 and it.computed_transform.z_mm < 1650.0 and not str(it.symbol or "").startswith("shower") and str(it.symbol or "") not in {"curtain", "sheer", "feature_wall"}]
    total_hw = sum(w for _, _, w in weighted) or 1.0
    hx = sum(it.computed_transform.x_mm * w for it, _, w in weighted) / total_hw if weighted else room_poly.centroid.x
    hy = sum(it.computed_transform.y_mm * w for it, _, w in weighted) / total_hw if weighted else room_poly.centroid.y
    inner_rp, d_union = room_poly.buffer(-18.0, join_style=2), _door_leaf_union(scene)
    if inner_rp.is_empty: return None

    wmap = {w.id: w for w in scene.active_walls}
    op_pts = [(w.start[0] + ux * (op.offset_mm + op.width_mm / 2.0), w.start[1] + uy * (op.offset_mm + op.width_mm / 2.0)) for op in scene.active_openings if (w := wmap.get(op.wall_id)) is not None and op.kind in {"door", "arch", "sliding_door"} for _, ux, uy, _, _ in (wall_unit_vectors(w),)]
    coords = list(room_poly.simplify(60.0, preserve_topology=True).exterior.coords)
    best: tuple[float, float, float, float, float, float, float, float] | None = None
    for i in range(len(coords) - 1):
        (x0, y0), (x1, y1) = coords[i], coords[i + 1]
        if (elen := math.hypot(x1 - x0, y1 - y0)) < 950.0: continue
        ux, uy = (x1 - x0) / elen, (y1 - y0) / elen
        nx, ny = (-uy, ux) if not room_poly.contains(Point((x0 + x1) * 0.5 - uy * 60.0, (y0 + y1) * 0.5 + ux * 60.0)) else (uy, -ux)
        in_ang, n_st = math.atan2(-ny, -nx), max(1, int((elen - 360.0) // 160.0) + 1)
        s_vals = [elen * 0.5] if elen < 1050.0 else [180.0 + k * (elen - 360.0) / max(1, n_st - 1) for k in range(n_st)]
        for ox, oy in op_pts:
            if abs((ox - x0) * nx + (oy - y0) * ny) < 260.0 and 150.0 <= (proj := (ox - x0) * ux + (oy - y0) * uy) <= elen - 150.0:
                s_vals.append(proj)

        for s in s_vals:
            bx, by = x0 + ux * s, y0 + uy * s
            for back in (900.0, 1180.0, 1480.0, 1780.0, 2080.0):
                ex, ey = bx + nx * back, by + ny * back
                if room_poly.contains(e_pt := Point(ex, ey)) or room_poly.distance(e_pt) < 740.0: continue
                ortho_d = max(1200.0, (hx - ex) * (-nx) + (hy - ey) * (-ny))
                diff_h = (math.atan2(hy - ey, hx - ex) - in_ang + math.pi) % (2.0 * math.pi) - math.pi
                angs = [in_ang, *(in_ang + math.radians(d) for d in (-18.0, -9.0, 9.0, 18.0)), *([in_ang + diff_h] if abs(diff_h) <= math.radians(22.0) else [])]
                for th in angs:
                    fx, fy, ok, max_rz, min_fz = math.cos(th), math.sin(th), True, 0.0, 1e9
                    for kr in range(-6, 7):
                        da = (kr / 6.0) * hfov_half
                        ray = LineString([(ex, ey), (ex + 12000.0 * math.cos(th + da), ey + 12000.0 * math.sin(th + da))])
                        inter = ray.intersection(inner_rp)
                        if not (segs := [g for g in ([inter] if inter.geom_type == "LineString" else getattr(inter, "geoms", [])) if g.length > 40.0]):
                            ok = False
                            break
                        fseg = min(segs, key=lambda g: e_pt.distance(g))
                        d_en, d_ex = e_pt.distance(fseg), max(e_pt.distance(Point(p)) for p in fseg.coords)
                        if not d_union.is_empty and not (di := ray.intersection(d_union)).is_empty:
                            for dg in ([di] if not hasattr(di, "geoms") else di.geoms):
                                if e_pt.distance(dg) <= d_en + 220.0:
                                    pts_d = list(dg.exterior.coords) if dg.geom_type == "Polygon" else list(dg.coords)
                                    if (dm := max(e_pt.distance(Point(p)) for p in pts_d)) <= d_en + 750.0: d_en = max(d_en, dm)
                        if (z_en := d_en * math.cos(da)) > back + 550.0:
                            ok = False
                            break
                        max_rz = max(max_rz, z_en)
                        if abs(kr) <= 3: min_fz = min(min_fz, d_ex * math.cos(da))
                    if not ok or min_fz < max_rz + 1250.0: continue
                    clip_m = round((max_rz + 55.0) / 1000.0, 3)
                    sz, hw, fhw = clip_m * 1000.0 + 15.0, (clip_m * 1000.0 + 15.0) * tan_h, 9000.0 * tan_h
                    p_l, p_r = (ex + sz * fx - hw * fy, ey + sz * fy + hw * fx), (ex + sz * fx + hw * fy, ey + sz * fy - hw * fx)
                    wedge = Polygon([(ex, ey), p_l, p_r]).intersection(room_poly)
                    if any(ip.intersection(wedge).area > 120.0 for ip in solid_items): continue
                    frust = Polygon([p_l, p_r, (ex + 9000.0 * fx + fhw * fy, ey + 9000.0 * fy - fhw * fx), (ex + 9000.0 * fx - fhw * fy, ey + 9000.0 * fy + fhw * fx)]).intersection(room_poly)
                    vis_w, vis_cnt = 0.0, 0
                    for _, ip, hw_i in weighted:
                        if (cov := ip.intersection(frust).area / max(1.0, ip.area)) >= 0.22:
                            vis_w, vis_cnt = vis_w + hw_i * (cov + (0.18 if cov >= 0.94 else 0.0)), vis_cnt + 1
                    cov_f = (vis_w / total_hw) if weighted else 1.0
                    fz2 = min(min_fz - 120.0, sz + 1750.0)
                    fg_occ = Polygon([p_l, p_r, (ex + fz2 * fx + fz2 * tan_h * fy, ey + fz2 * fy - fz2 * tan_h * fx), (ex + fz2 * fx - fz2 * tan_h * fy, ey + fz2 * fy + fz2 * tan_h * fx)]).intersection(room_poly.buffer(-60.0)).intersection(tall_occ).area if (fz2 > sz + 120.0 and not tall_occ.is_empty) else 0.0
                    sees_w = (not win_pts) or any(abs((math.atan2(wy - ey, wx - ex) - th + math.pi) % (2.0 * math.pi) - math.pi) <= hfov_half * 1.12 for wx, wy in win_pts)
                    if fg_occ > 35_000.0 or (win_pts and "卫" not in room_name and not sees_w): continue
                    h_ang = abs((math.atan2(hy - ey, hx - ex) - th + math.pi) % (2.0 * math.pi) - math.pi)
                    t_pen = abs((th - in_ang + math.pi) % (2.0 * math.pi) - math.pi) * 1.0
                    sc = cov_f * 55.0 + vis_cnt * 3.5 + (6.5 if sees_w else 0.0) - fg_occ * 1.2e-4 - h_ang * 2.2 - t_pen + back * 0.0015
                    if best is None or sc > best[0]: best = (sc, cov_f, ex, ey, ex + ortho_d * fx, ey + ortho_d * fy, focal, clip_m)
    return best[1:] if (best is not None and best[1] >= 0.36) else None


def compute_camera_pose(scene: ResolvedScene, view: str) -> dict[str, object]:
    """Compute collision-, sliver-, and occlusion-free camera pose for `view` ('birdseye' or room_id)."""
    xs, ys = [pt[0] / 1000.0 for pt in scene.base_shell.outer_boundary], [pt[1] / 1000.0 for pt in scene.base_shell.outer_boundary]
    cx, cy, span = (min(xs) + max(xs)) / 2.0, (min(ys) + max(ys)) / 2.0, max(max(xs) - min(xs), max(ys) - min(ys))
    light_centers = _room_light_centers_m(scene)
    if view == "birdseye":
        return {"view": "birdseye", "eye_m": [round(cx, 3), round(min(ys) - span * 0.55, 3), round(span * 0.92, 3)], "target_m": [round(cx, 3), round(cy, 3), 0.7], "focal_mm": 36.0, "clip_start": 0.12, "two_point": False, "shift_y": 0.0, "hide_room_ceilings": True, "room_light_centers_m": light_centers}

    room = next((r for r in scene.rooms if r.id == view), None)
    if room is None: raise ValueError(f"Unknown render view '{view}'; expected 'birdseye' or one of {[r.id for r in scene.rooms]}")

    room_poly = Polygon(room.polygon)
    rx0, ry0, rx1, ry1 = room_poly.bounds
    is_compact = (room_poly.area < 14_500_000.0) or (min(rx1 - rx0, ry1 - ry0) < 3400.0)
    tall_occluders = _build_tall_occluders(scene)
    targets, weighted = _room_target_candidates(room.id, room_poly, scene, tall_occluders)
    ritems = [it for it in scene.items if it.computed_transform is not None and (it.room_id == room.id or room_poly.intersects(item_polygon(it)))]

    win_avoid, win_by_room = _window_avoid_and_centers(scene)
    wpts = win_by_room.get(room.id, [])
    if is_compact and room_poly.area >= 2_200_000.0 and (wb := _solve_wall_back_pose(room.name, room_poly, scene, ritems, weighted, tall_occluders, wpts)) is not None:
        _, ex_mm, ey_mm, tx_mm, ty_mm, focal_mm, clip_m = wb
        sh_y = -0.08 if "卫" in room.name else -0.05
        return {"view": view, "eye_m": [round(ex_mm / 1000.0, 3), round(ey_mm / 1000.0, 3), 1.38], "target_m": [round(tx_mm / 1000.0, 3), round(ty_mm / 1000.0, 3), 1.38], "focal_mm": focal_mm, "clip_start": clip_m, "two_point": True, "shift_y": sh_y, "hide_room_ceilings": False, "room_light_centers_m": light_centers}

    low_head = [item_polygon(it).buffer(580.0) for it in scene.items if it.computed_transform is not None and 1200.0 <= it.computed_transform.z_mm < 1700.0]
    avoid_u = unary_union([g for g in (win_avoid, *low_head) if g is not None and not g.is_empty]) if (low_head or (win_avoid is not None and not win_avoid.is_empty)) else Polygon()
    focal_mm = 26.0
    fallback_pt = polylabel(room_poly, tolerance=40.0)
    candidates, hfov_half = _sample_walkable_candidates(room_poly, tall_occluders, fallback_pt, avoid_u), math.atan(18.0 / focal_mm)
    best_int = None
    for tx, ty in targets:
        for ex, ey in candidates:
            if (dist := math.hypot(tx - ex, ty - ey)) < 400.0: continue
            occ, sliv, th = _frustum_occlusion_area(ex, ey, tx, ty, tall_occluders), _peripheral_sliver_area(ex, ey, tx, ty, tall_occluders, math.degrees(hfov_half)), math.atan2(ty - ey, tx - ex)
            vis_w = sum(w for it, _, w in weighted if math.hypot(it.computed_transform.x_mm - ex, it.computed_transform.y_mm - ey) >= 500.0 and abs((math.atan2(it.computed_transform.y_mm - ey, it.computed_transform.x_mm - ex) - th + math.pi) % (2.0 * math.pi) - math.pi) <= hfov_half)  # type: ignore[union-attr]
            sees_win = (not wpts) or any(abs((math.atan2(wy - ey, wx - ex) - th + math.pi) % (2.0 * math.pi) - math.pi) <= hfov_half * 1.12 for wx, wy in wpts)
            key = (occ < 1000.0 and dist >= 900.0, occ < 1000.0, sliv < 450.0, sees_win, vis_w * 1e-6 + dist / 3500.0 - occ * 1e-4 - sliv * 3e-5)
            if best_int is None or key > best_int[0]: best_int = (key, ex, ey, tx, ty)

    _, ex_mm, ey_mm, tx_mm, ty_mm = best_int if best_int is not None else (None, fallback_pt.x, fallback_pt.y, targets[0][0], targets[0][1])
    return {"view": view, "eye_m": [round(ex_mm / 1000.0, 3), round(ey_mm / 1000.0, 3), 1.38], "target_m": [round(tx_mm / 1000.0, 3), round(ty_mm / 1000.0, 3), 1.38], "focal_mm": focal_mm, "clip_start": 0.12, "two_point": True, "shift_y": -0.05, "hide_room_ceilings": False, "room_light_centers_m": light_centers}


def render_blend_view(blend_path: Path, resolved_json: Path, view: str, mode: str, out_image: Path, *, script_only: bool = False) -> dict[str, object]:
    """Compute camera pose in `.venv` and invoke Blender `bpy_runner.py render`."""
    if mode not in {"draft", "final"}: raise ValueError(f"Invalid render mode '{mode}'; expected 'draft' or 'final'")
    if not resolved_json.exists(): raise FileNotFoundError(f"Resolved scene JSON not found: {resolved_json}")
    scene = ResolvedScene.model_validate_json(resolved_json.read_text(encoding="utf-8"))
    cam_pose = compute_camera_pose(scene, view)
    out_image.parent.mkdir(parents=True, exist_ok=True)
    cam_cfg_path = out_image.with_suffix(".camera.json")
    cam_cfg_path.write_text(json.dumps({**cam_pose, "mode": mode}, indent=2), encoding="utf-8")

    blender_bin = find_blender_binary()
    if script_only or blender_bin is None:
        return {"ok": True, "blender_executed": False, "blender_binary": blender_bin, "camera_json": str(cam_cfg_path), "target_image": str(out_image), "command": f"blender -b {blend_path} -P {BPY_RUNNER_PATH} -- render {cam_cfg_path} {out_image}"}
    if not blend_path.exists(): raise FileNotFoundError(f"Blend file not found: {blend_path}")
    log_dir = out_image.parent / ".hd_logs"
    log_dir.mkdir(parents=True, exist_ok=True)
    proc = subprocess.run([blender_bin, "-b", str(blend_path), "-P", str(BPY_RUNNER_PATH), "--", "render", str(cam_cfg_path), str(out_image)], capture_output=True, text=True, encoding="utf-8", errors="replace")
    log_fp = log_dir / f"blender_render_{view}_{mode}.log"
    log_fp.write_text(f"rc={proc.returncode}\nSTDOUT:\n{proc.stdout}\nSTDERR:\n{proc.stderr}\n", encoding="utf-8")
    if proc.returncode != 0: raise RuntimeError(f"Blender render failed (rc={proc.returncode}); see {log_fp}")
    return {"ok": True, "blender_executed": True, "camera_json": str(cam_cfg_path), "output_image": str(out_image)}
