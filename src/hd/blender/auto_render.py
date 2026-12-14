"""Headless Blender multi-style / multi-angle architectural camera solver & render launcher."""
from __future__ import annotations

import json, math, subprocess
from pathlib import Path
from shapely.geometry import LineString, Point, Polygon, box
from shapely.ops import polylabel, unary_union
from hd.assets.normalizer import find_blender_binary
from hd.spatial.geom import item_polygon, wall_polygon, wall_unit_vectors
from hd.spatial.solver import ResolvedScene

BPY_RUNNER_PATH = Path(__file__).resolve().parent / "bpy_runner.py"
VALID_CAMERA_STYLES = ("auto", "diagonal", "axial", "reverse", "intimate", "presentation")
_MULTI_ROLES = {"auto": ("auto", "diagonal", "intimate"), "diagonal": ("diagonal", "reverse", "intimate"), "axial": ("axial", "reverse", "diagonal"), "reverse": ("reverse", "diagonal", "intimate"), "intimate": ("intimate", "diagonal", "reverse")}

def _ang_diff(a: float, b: float) -> float: return abs((a - b + math.pi) % (2.0 * math.pi) - math.pi)

def _room_light_centers_m(scene: ResolvedScene) -> list[list[float]]: return [[round((pt := polylabel(Polygon(r.polygon), tolerance=40.0)).x / 1000.0, 3), round(pt.y / 1000.0, 3)] for r in scene.rooms]

def _preset_focal(scene: ResolvedScene, view: str) -> tuple[float | None, bool]:
    return next(((float(p.focal_mm), True) for p in scene.variant.style.camera_presets if p.id == view), None) or next(((float(p.focal_mm), False) for p in scene.variant.style.camera_presets if p.room_id == view or (view == "birdseye" and p.kind == "birdseye")), (None, False))

def _style_lens_and_eye(scene: ResolvedScene, room_id: str, room_name: str, area_mm2: float, style: str, *, wall_back: bool) -> tuple[float, float, float]:
    is_bath, (pf, exact) = ("卫" in room_name), _preset_focal(scene, room_id)
    if style == "diagonal": return (pf if (pf is not None and (exact or 28.0 <= pf <= 32.0)) else (28.0 if area_mm2 >= 18_000_000.0 else (30.0 if area_mm2 >= 7_500_000.0 else 29.0))), round(1.24 + 0.02 * (sum(ord(c) for c in room_id) % 5), 2), (-0.06 if is_bath else -0.038)
    if style == "intimate": return (pf if (pf is not None and (exact or 35.0 <= pf <= 42.0)) else (40.0 if area_mm2 >= 22_000_000.0 else (38.0 if area_mm2 >= 8_000_000.0 else 36.0))), 1.18, (-0.045 if is_bath else -0.035)
    if style in {"axial", "reverse"}: return (pf if pf is not None else (29.0 if wall_back else (28.0 if style == "axial" else 27.0))), (1.35 if style == "axial" else 1.32), (-0.07 if is_bath else -0.045)
    return (pf if pf is not None else ((29.0 if is_bath else (32.0 if area_mm2 < 8_000_000.0 else 29.0)) if wall_back else 26.0)), 1.38, (-0.08 if is_bath else -0.05)

def _hero_weight(it) -> float:
    nm, sym, cat = it.name, str(it.symbol or ""), it.category
    if sym in {"curtain", "sheer", "feature_wall"}: return 0.0
    area = min(1_600_000.0, max(350_000.0, float(it.size_mm[0]) * float(it.size_mm[1])))
    if any(k in nm for k in ("浴室柜", "台盆", "洗漱", "餐桌")) or sym in {"sink_cabinet", "cooktop_cabinet"} or cat in {"bed", "sofa"}: return area * 4.2
    if cat in {"table", "desk"} or sym in {"fireplace", "sill", "tatami"} or any(k in nm for k in ("茶几", "书柜")): return area * 2.6
    return area * (0.95 if (sym.startswith("shower") or "淋浴" in nm) else (1.8 if (cat == "sanitary" or "马桶" in nm) else (0.45 if float(it.size_mm[2]) >= 2000.0 else 0.9)))

def _build_tall_occluders(scene: ResolvedScene):
    geoms = [wall_polygon(w) for w in scene.active_walls]
    geoms.extend(box(o.center[0] - o.width_mm / 2.0, o.center[1] - o.depth_mm / 2.0, o.center[0] + o.width_mm / 2.0, o.center[1] + o.depth_mm / 2.0) for o in scene.base_shell.fixed_obstacles if o.soffit_z_mm is None or o.soffit_z_mm < 1900.0)
    geoms.extend(item_polygon(it) for it in scene.items if it.computed_transform is not None and it.computed_transform.z_mm < 1200.0 and (it.computed_transform.z_mm + it.size_mm[2]) >= 1100.0 and not str(it.symbol or "").startswith("shower") and str(it.symbol or "") not in {"curtain", "sheer"})
    return unary_union(geoms) if geoms else Polygon()

def _door_leaf_union(scene: ResolvedScene):
    wmap, polys = {w.id: w for w in scene.active_walls}, []
    for op in scene.active_openings:
        if (w := wmap.get(op.wall_id)) is None or op.kind != "door": continue
        _, ux, uy, _, _ = wall_unit_vectors(w)
        hx, hy, lw = w.start[0] + ux * (op.offset_mm + 16.0), w.start[1] + uy * (op.offset_mm + 16.0), max(200.0, op.width_mm - 24.0)
        ang = math.atan2(uy, ux) + (-1.0 if str(op.swing).endswith("right") else 1.0) * math.radians(8.0)
        polys.append(LineString([(hx, hy), (hx + lw * math.cos(ang), hy + lw * math.sin(ang))]).buffer(52.0))
    return unary_union(polys) if polys else Polygon()

def _window_avoid_and_centers(scene: ResolvedScene) -> tuple[object, dict[str, list[tuple[float, float]]]]:
    wmap, zones, by_room = {w.id: w for w in scene.active_walls}, [], {}
    for op in scene.active_openings:
        if (w := wmap.get(op.wall_id)) is None or op.kind not in {"window", "sliding_door"}: continue
        _, ux, uy, _, _ = wall_unit_vectors(w)
        seg = LineString([(w.start[0] + ux * op.offset_mm, w.start[1] + uy * op.offset_mm), (w.start[0] + ux * (op.offset_mm + op.width_mm), w.start[1] + uy * (op.offset_mm + op.width_mm))])
        zones.append(seg.buffer(w.thickness_mm / 2.0 + 400.0))
        for rid in w.room_ids: by_room.setdefault(rid, []).append((seg.centroid.x, seg.centroid.y))
    return (unary_union(zones) if zones else Polygon()), by_room

def _sample_walkable_candidates(room_poly: Polygon, tall_occluders, fallback_pt: Point, win_avoid=None, *, extra: bool = False) -> list[tuple[float, float]]:
    walkable = room_poly.buffer(-420.0)
    if not tall_occluders.is_empty and not walkable.is_empty: walkable = walkable.difference(tall_occluders.buffer(250.0))
    if win_avoid is not None and not win_avoid.is_empty and not walkable.difference(win_avoid).is_empty: walkable = walkable.difference(win_avoid)
    if walkable.is_empty: walkable = room_poly.buffer(-220.0).difference(tall_occluders)
    if walkable.is_empty: return [(fallback_pt.x, fallback_pt.y)]
    pts, step_p, step_g = [], (520.0 if extra else 420.0), int(560 if extra else 460)
    for g in ([walkable] if walkable.geom_type == "Polygon" else [p for p in walkable.geoms if p.geom_type == "Polygon" and not p.is_empty]):
        ec, (minx, miny, maxx, maxy) = list(g.exterior.coords), g.bounds
        for i in range(len(ec) - 1):
            ns = max(1, int(math.hypot(ec[i + 1][0] - ec[i][0], ec[i + 1][1] - ec[i][1]) // step_p))
            pts.extend((float(ec[i][0] + (ec[i + 1][0] - ec[i][0]) * k / ns), float(ec[i][1] + (ec[i + 1][1] - ec[i][1]) * k / ns)) for k in range(ns))
        pts.extend((float(xi), float(yi)) for xi in range(int(minx + 260.0), int(maxx - 89.0), step_g) for yi in range(int(miny + 260.0), int(maxy - 89.0), step_g) if g.contains(Point(xi, yi)))
    if extra:
        tight = room_poly.buffer(-240.0).difference(tall_occluders.buffer(175.0))
        if win_avoid is not None and not win_avoid.is_empty and not tight.difference(win_avoid).is_empty: tight = tight.difference(win_avoid)
        for tg in ([tight] if tight.geom_type == "Polygon" else [p for p in getattr(tight, "geoms", []) if p.geom_type == "Polygon" and not p.is_empty]):
            ec2 = list(tg.simplify(120.0, preserve_topology=True).exterior.coords)
            for i in range(len(ec2) - 1):
                ns2 = max(1, int(math.hypot(ec2[i + 1][0] - ec2[i][0], ec2[i + 1][1] - ec2[i][1]) // 520.0))
                for k in range(ns2):
                    if all(math.hypot((px := float(ec2[i][0] + (ec2[i + 1][0] - ec2[i][0]) * k / ns2)) - qx, (py := float(ec2[i][1] + (ec2[i + 1][1] - ec2[i][1]) * k / ns2)) - qy) > 220.0 for qx, qy in pts): pts.append((px, py))
    return pts or [(fallback_pt.x, fallback_pt.y)]

def _room_target_candidates(room_id: str, room_poly: Polygon, scene: ResolvedScene, tall_occluders, *, extra: bool = False) -> tuple[list[tuple[float, float]], list[tuple[object, Polygon, float]]]:
    free = room_poly.difference(tall_occluders) if not tall_occluders.is_empty else room_poly
    if free.is_empty or free.geom_type != "Polygon":
        free = max([g for g in getattr(free, "geoms", []) if g.geom_type == "Polygon" and not g.is_empty], key=lambda g: g.area, default=room_poly)
    fb = polylabel(free, tolerance=40.0)
    weighted = [(it, item_polygon(it), hw) for it in scene.items if it.computed_transform is not None and (it.room_id == room_id or room_poly.intersects(item_polygon(it))) and (hw := _hero_weight(it)) > 0.0]
    raw: list[tuple[float, float]] = [(fb.x, fb.y)]
    if weighted:
        wsum = sum(w for _, _, w in weighted)
        raw.insert(0, (sum(it.computed_transform.x_mm * w for it, _, w in weighted) / wsum, sum(it.computed_transform.y_mm * w for it, _, w in weighted) / wsum))  # type: ignore[union-attr]
        for it, _, w in sorted(weighted, key=lambda x: x[2], reverse=True)[:(7 if extra else 5)]:
            if (tf := it.computed_transform) is not None and w >= (320_000.0 if extra else 600_000.0):
                raw.append((tf.x_mm, tf.y_mm))
                if extra: raw.append((tf.x_mm - math.sin(rz := math.radians(float(tf.rot_deg))) * (df := float(it.size_mm[1]) / 2.0 + 260.0), tf.y_mm + math.cos(rz) * df))
    if extra and not (ins := free.buffer(-210.0)).is_empty:
        ig = ins if ins.geom_type == "Polygon" else max([g for g in getattr(ins, "geoms", []) if g.geom_type == "Polygon"], key=lambda g: g.area, default=Polygon())
        if not ig.is_empty: raw.extend((float(px), float(py)) for px, py in list(ig.simplify(320.0, preserve_topology=True).exterior.coords)[:-1][:6])
    targets: list[tuple[float, float]] = []
    for tx, ty in raw:
        if room_poly.contains(pt := Point(tx, ty)) and (tall_occluders.is_empty or not tall_occluders.contains(pt)) and all(math.hypot(tx - ox, ty - oy) > (240.0 if extra else 150.0) for ox, oy in targets): targets.append((tx, ty))
    return (targets or [(fb.x, fb.y)]), weighted

def _frustum_occlusion_area(ex: float, ey: float, tx: float, ty: float, tall_occluders) -> float:
    if tall_occluders.is_empty: return 0.0
    if (dist := math.hypot(tx - ex, ty - ey)) < 100.0: return 1e12
    th, r = math.atan2(ty - ey, tx - ex), min(2200.0, dist)
    cone = Polygon([(ex, ey), *((ex + r * math.cos(th + math.radians(d)), ey + r * math.sin(th + math.radians(d))) for d in (-28.0, -14.0, 0.0, 14.0, 28.0))])
    return float(cone.intersection(tall_occluders).area + LineString([(ex, ey), (tx, ty)]).buffer(300.0, cap_style=2).intersection(tall_occluders).area * 2.0)

def _peripheral_sliver_area(ex: float, ey: float, tx: float, ty: float, tall_occluders, hfov_deg: float) -> float:
    if tall_occluders.is_empty: return 0.0
    if (dist := math.hypot(tx - ex, ty - ey)) < 200.0: return 1e9
    th, r = math.atan2(ty - ey, tx - ex), min(1800.0, dist * 0.85)
    return float(sum(Polygon([(ex, ey), *((ex + r * math.cos(th + math.radians(sgn * d)), ey + r * math.sin(th + math.radians(sgn * d))) for d in (22.0, 28.0, 34.0, max(35.0, hfov_deg + 2.5)))]).intersection(tall_occluders).area for sgn in (-1.0, 1.0)))

def _wall_back_candidates(room_name: str, room_poly: Polygon, scene: ResolvedScene, ritems: list, weighted: list, tall_occ, win_pts: list[tuple[float, float]], focal: float, *, multi: bool = False) -> list[dict[str, object]]:
    is_bath, tan_h, hfov_half = ("卫" in room_name), 18.0 / focal, max(math.radians(30.0), math.atan(18.0 / focal))
    solid_items = [item_polygon(it) for it in ritems if (it.computed_transform.z_mm + it.size_mm[2]) >= 450.0 and it.computed_transform.z_mm < 1650.0 and not str(it.symbol or "").startswith("shower") and str(it.symbol or "") not in {"curtain", "sheer", "feature_wall"}]
    sh_polys = [item_polygon(it) for it in ritems if str(it.symbol or "").startswith("shower") or "淋浴" in it.name]
    sh_u, sh_core = (u := unary_union(sh_polys) if sh_polys else Polygon()), (u.buffer(-35.0) if sh_polys else Polygon())
    total_hw = sum(w for _, _, w in weighted) or 1.0
    hx, hy = (sum(it.computed_transform.x_mm * w for it, _, w in weighted) / total_hw, sum(it.computed_transform.y_mm * w for it, _, w in weighted) / total_hw) if weighted else (room_poly.centroid.x, room_poly.centroid.y)
    inner_rp, d_union, wmap = room_poly.buffer(-18.0, join_style=2), _door_leaf_union(scene), {w.id: w for w in scene.active_walls}
    if inner_rp.is_empty: return []
    op_pts = [(w.start[0] + ux * (op.offset_mm + op.width_mm / 2.0), w.start[1] + uy * (op.offset_mm + op.width_mm / 2.0)) for op in scene.active_openings if (w := wmap.get(op.wall_id)) is not None and op.kind in {"door", "arch", "sliding_door"} for _, ux, uy, _, _ in (wall_unit_vectors(w),)]
    curt_gs = [LineString([(w.start[0] + ux * op.offset_mm, w.start[1] + uy * op.offset_mm), (w.start[0] + ux * (op.offset_mm + op.width_mm), w.start[1] + uy * (op.offset_mm + op.width_mm))]).buffer(w.thickness_mm / 2.0 + 180.0) for op in scene.active_openings if (w := wmap.get(op.wall_id)) is not None and op.kind in {"window", "sliding_door"} and op.width_mm >= 280.0 for _, ux, uy, _, _ in (wall_unit_vectors(w),)] + [item_polygon(it).buffer(80.0) for it in ritems if str(it.symbol or "") in {"curtain", "sheer"}]
    curt_u = unary_union(curt_gs) if curt_gs else Polygon()
    coords = list(room_poly.simplify(60.0, preserve_topology=True).exterior.coords)
    max_el, step_s = max([950.0, *(math.hypot(coords[k + 1][0] - coords[k][0], coords[k + 1][1] - coords[k][1]) for k in range(len(coords) - 1))]), (140.0 if multi else (70.0 if is_bath else 160.0))
    backs = (900.0, 1180.0, 1480.0, 1780.0) if multi else ((900.0, 1040.0, 1180.0, 1320.0, 1480.0, 1780.0, 2080.0) if is_bath else (900.0, 1180.0, 1480.0, 1780.0, 2080.0))
    ang_offs, buckets = ((-30.0, -22.0, -12.0, 12.0, 22.0, 30.0) if multi else (-18.0, -9.0, 9.0, 18.0)), {}
    for i in range(len(coords) - 1):
        (x0, y0), (x1, y1) = coords[i], coords[i + 1]
        if (elen := math.hypot(x1 - x0, y1 - y0)) < 950.0: continue
        ux, uy = (x1 - x0) / elen, (y1 - y0) / elen
        nx, ny = (-uy, ux) if not room_poly.contains(Point((x0 + x1) * 0.5 - uy * 60.0, (y0 + y1) * 0.5 + ux * 60.0)) else (uy, -ux)
        in_ang, n_st = math.atan2(-ny, -nx), max(1, int((elen - 360.0) // step_s) + 1)
        s_vals = ([elen * 0.5] if elen < 1050.0 else [180.0 + k * (elen - 360.0) / max(1, n_st - 1) for k in range(n_st)]) + [proj for ox, oy in op_pts if abs((ox - x0) * nx + (oy - y0) * ny) < 260.0 and 150.0 <= (proj := (ox - x0) * ux + (oy - y0) * uy) <= elen - 150.0]
        for s in s_vals:
            if not curt_u.is_empty and LineString([(x0 + ux * s, y0 + uy * s), (x0 + ux * s - nx * 240.0, y0 + uy * s - ny * 240.0)]).intersects(curt_u): continue
            for back in backs:
                ex, ey = x0 + ux * s + nx * back, y0 + uy * s + ny * back
                if room_poly.contains(e_pt := Point(ex, ey)) or room_poly.distance(e_pt) < 740.0: continue
                ortho_d, diff_h = max(1200.0, (hx - ex) * (-nx) + (hy - ey) * (-ny)), (math.atan2(hy - ey, hx - ex) - in_ang + math.pi) % (2.0 * math.pi) - math.pi
                for th in [in_ang, *(in_ang + math.radians(d) for d in ang_offs), *([in_ang + diff_h] if abs(diff_h) <= math.radians(32.0 if multi else 22.0) else [])]:
                    fx, fy, ok, max_rz, min_fz = math.cos(th), math.sin(th), True, 0.0, 1e9
                    for kr in range(-6, 7):
                        da = (kr / 6.0) * hfov_half
                        inter = (ray := LineString([(ex, ey), (ex + 12000.0 * math.cos(th + da), ey + 12000.0 * math.sin(th + da))])).intersection(inner_rp)
                        if not (segs := [g for g in ([inter] if inter.geom_type == "LineString" else getattr(inter, "geoms", [])) if g.length > 40.0]): ok = False; break
                        fseg = min(segs, key=lambda g: e_pt.distance(g))
                        d_en, d_ex = e_pt.distance(fseg), max(e_pt.distance(Point(p)) for p in fseg.coords)
                        if not d_union.is_empty and not (di := ray.intersection(d_union)).is_empty:
                            for dg in ([di] if not hasattr(di, "geoms") else di.geoms):
                                if e_pt.distance(dg) <= d_en + 220.0 and (dm := max(e_pt.distance(Point(p)) for p in (list(dg.exterior.coords) if dg.geom_type == "Polygon" else list(dg.coords)))) <= d_en + 750.0: d_en = max(d_en, dm)
                        if (z_en := d_en * math.cos(da)) > back + 550.0: ok = False; break
                        max_rz, min_fz = max(max_rz, z_en), (min(min_fz, d_ex * math.cos(da)) if abs(kr) <= 3 else min_fz)
                    if not ok or min_fz < max_rz + 1250.0: continue
                    clip_m = round((max_rz + 55.0) / 1000.0, 3)
                    sz, hw, fhw = clip_m * 1000.0 + 15.0, (clip_m * 1000.0 + 15.0) * tan_h, 9000.0 * tan_h
                    p_l, p_r = (ex + sz * fx - hw * fy, ey + sz * fy + hw * fx), (ex + sz * fx + hw * fy, ey + sz * fy - hw * fx)
                    if not (room_poly.contains(Point(p_l)) and room_poly.contains(Point(p_r))): continue
                    if any(ip.intersection(Polygon([(ex, ey), p_l, p_r]).intersection(room_poly)).area > 120.0 for ip in solid_items): continue
                    frust = Polygon([p_l, p_r, (ex + 9000.0 * fx + fhw * fy, ey + 9000.0 * fy - fhw * fx), (ex + 9000.0 * fx - fhw * fy, ey + 9000.0 * fy + fhw * fx)]).intersection(room_poly)
                    vis_w, vis_cnt = 0.0, 0
                    for _, ip, hw_i in weighted:
                        if (cov := ip.intersection(frust).area / max(1.0, ip.area)) >= 0.22: vis_w, vis_cnt = vis_w + hw_i * (cov + (0.18 if cov >= 0.94 else 0.0)), vis_cnt + 1
                    cov_f, fz2 = ((vis_w / total_hw) if weighted else 1.0), min(min_fz - 120.0, sz + 1750.0)
                    fg_occ = Polygon([p_l, p_r, (ex + fz2 * fx + fz2 * tan_h * fy, ey + fz2 * fy - fz2 * tan_h * fx), (ex + fz2 * fx - fz2 * tan_h * fy, ey + fz2 * fy + fz2 * tan_h * fx)]).intersection(room_poly.buffer(-60.0)).intersection(tall_occ).area if (fz2 > sz + 120.0 and not tall_occ.is_empty) else 0.0
                    sees_w = (not win_pts) or any(_ang_diff(math.atan2(wy - ey, wx - ex), th) <= hfov_half * 1.12 for wx, wy in win_pts)
                    if fg_occ > 35_000.0 or (not multi and win_pts and not is_bath and not sees_w) or cov_f < (0.20 if multi else 0.36): continue
                    sh_pen = (35.0 if (not sh_u.is_empty and sh_u.buffer(80.0).contains(Point(ex + sz * fx, ey + sz * fy))) else 0.0) + (sum(55.0 * hw_i / total_hw for it, _, hw_i in weighted if not (str(it.symbol or "").startswith("shower") or "淋浴" in it.name) and LineString([(ex, ey), (it.computed_transform.x_mm, it.computed_transform.y_mm)]).intersects(sh_core)) if not sh_core.is_empty else 0.0)  # type: ignore[union-attr]
                    sc = cov_f * 55.0 + vis_cnt * 3.5 + (6.5 if sees_w else 0.0) + ((elen / max_el) * 3.0 if is_bath else 0.0) - sh_pen - fg_occ * 1.2e-4 - _ang_diff(math.atan2(hy - ey, hx - ex), th) * 2.2 - _ang_diff(th, in_ang) * (5.5 if is_bath else 1.0) + back * 0.0015
                    if (bkey := (int(round(ex / 380.0)), int(round(ey / 380.0)), int(round(math.degrees(th) / 10.0))) if multi else (0, 0, 0)) not in buckets or sc > float(buckets[bkey]["sc"]):
                        buckets[bkey] = {"kind": "wb", "sc": sc, "cov_f": cov_f, "ex": ex, "ey": ey, "tx": ex + ortho_d * fx, "ty": ey + ortho_d * fy, "th": th, "dist": ortho_d, "focal": focal, "clip_m": clip_m, "occ": fg_occ, "sliv": 0.0, "sh_pen": sh_pen, "sees_w": sees_w}
    return sorted(buckets.values(), key=lambda r: float(r["sc"]), reverse=True)

def _build_candidates(scene: ResolvedScene, room, room_poly: Polygon, tall_occ, win_avoid, wpts: list[tuple[float, float]], style: str, *, multi: bool) -> list[dict[str, object]]:
    rx0, ry0, rx1, ry1 = room_poly.bounds
    rw, rh = rx1 - rx0, ry1 - ry0
    is_narrow = max(rw, rh) >= max(2400.0, min(rw, rh) * 2.2)
    is_compact = (room_poly.area < 14_500_000.0) or (min(rw, rh) < 3400.0)
    ritems = [it for it in scene.items if it.computed_transform is not None and (it.room_id == room.id or room_poly.intersects(item_polygon(it)))]
    targets, weighted = _room_target_candidates(room.id, room_poly, scene, tall_occ, extra=multi)
    total_hw = sum(w for _, _, w in weighted) or 1.0
    if not multi and is_compact and not is_narrow and room_poly.area >= 2_200_000.0:
        wb_f = _style_lens_and_eye(scene, room.id, room.name, room_poly.area, "auto", wall_back=True)[0]
        wbs = _wall_back_candidates(room.name, room_poly, scene, ritems, weighted, tall_occ, wpts, wb_f, multi=False) or (_wall_back_candidates(room.name, room_poly, scene, ritems, weighted, tall_occ, wpts, (29.0 if "卫" in room.name else (32.0 if room_poly.area < 8_000_000.0 else 29.0)), multi=False) if wb_f < 28.0 else [])
        if wbs: return wbs[:1]
    sh_polys = [item_polygon(it) for it in ritems if str(it.symbol or "").startswith("shower") or "淋浴" in it.name] if multi else []
    sh_u, sh_core = (u := unary_union(sh_polys) if sh_polys else Polygon()), (u.buffer(-35.0) if sh_polys else Polygon())
    pool = _wall_back_candidates(room.name, room_poly, scene, ritems, weighted, tall_occ, wpts, _style_lens_and_eye(scene, room.id, room.name, room_poly.area, style, wall_back=True)[0], multi=True) if (multi and (is_compact or style in {"axial", "reverse"}) and room_poly.area >= 1_900_000.0 and style != "intimate") else []
    in_f = _style_lens_and_eye(scene, room.id, room.name, room_poly.area, style, wall_back=False)[0]
    low_head = [item_polygon(it).buffer(580.0) for it in scene.items if it.computed_transform is not None and 1200.0 <= it.computed_transform.z_mm < 1700.0]
    avoid_gs = [g for g in (win_avoid, *low_head, *([sh_u.buffer(110.0)] if not sh_u.is_empty else [])) if g is not None and not g.is_empty]
    walk_poly, has_pull = (room_poly.difference(sh_u.buffer(90.0)) if (not sh_u.is_empty and not room_poly.difference(sh_u.buffer(90.0)).is_empty) else room_poly), False
    if 8_000_000.0 <= room_poly.area < 20_000_000.0:
        walls_u = unary_union([wall_polygon(w) for w in scene.active_walls])
        for adj in scene.rooms:
            if adj.id != room.id and any(k in adj.name for k in ("走廊", "玄关", "过道", "门厅")) and (sh := room_poly.boundary.intersection((ap := Polygon(adj.polygon)).boundary).difference(walls_u.buffer(130.0))).length >= 1800.0:
                walk_poly, has_pull = walk_poly.union(sh.buffer(1950.0, cap_style=2).intersection(ap)), True
    cands, hfov_half = _sample_walkable_candidates(walk_poly, tall_occ, polylabel(room_poly, tolerance=40.0), unary_union(avoid_gs) if avoid_gs else Polygon(), extra=multi), math.atan(18.0 / in_f)
    for tx, ty in targets:
        for ex, ey in cands:
            if (dist := math.hypot(tx - ex, ty - ey)) < (450.0 if multi else 400.0): continue
            occ, sliv, th = _frustum_occlusion_area(ex, ey, tx, ty, tall_occ), _peripheral_sliver_area(ex, ey, tx, ty, tall_occ, math.degrees(hfov_half)), math.atan2(ty - ey, tx - ex)
            vis_w = sum(w for it, _, w in weighted if math.hypot(it.computed_transform.x_mm - ex, it.computed_transform.y_mm - ey) >= (480.0 if multi else 500.0) and _ang_diff(math.atan2(it.computed_transform.y_mm - ey, it.computed_transform.x_mm - ex), th) <= hfov_half)  # type: ignore[union-attr]
            sees_w = (not wpts) or any(_ang_diff(math.atan2(wy - ey, wx - ex), th) <= hfov_half * 1.12 for wx, wy in wpts)
            sh_pen = ((65.0 if LineString([(ex, ey), (tx, ty)]).intersects(sh_core) else 0.0) + sum(55.0 * hw_i / total_hw for it, _, hw_i in weighted if not (str(it.symbol or "").startswith("shower") or "淋浴" in it.name) and LineString([(ex, ey), (it.computed_transform.x_mm, it.computed_transform.y_mm)]).intersects(sh_core))) if not sh_core.is_empty else 0.0  # type: ignore[union-attr]
            ax_ok = (not is_narrow) or ((abs(math.cos(th)) if rw >= rh else abs(math.sin(th))) >= 0.78)
            auto_k = (occ < 1000.0 and dist >= 900.0 and ax_ok, occ < 1000.0 and ax_ok, occ < 1000.0, sliv < 450.0, sees_w, vis_w * 1e-6 + dist / 3500.0 - (0.45 * abs(math.sin(2.0 * th)) if has_pull else 0.0) - occ * 1e-4 - sliv * 3e-5)
            pool.append({"kind": "in", "auto_k": auto_k, "cov_f": vis_w / total_hw if weighted else 1.0, "ex": ex, "ey": ey, "tx": tx, "ty": ty, "th": th, "dist": dist, "focal": in_f, "clip_m": 0.12, "occ": occ, "sliv": sliv, "sh_pen": sh_pen, "sees_w": sees_w})
    return pool

def _score_candidate(c: dict[str, object], style: str, rcent: Point, is_compact: bool, az0: float | None) -> tuple:
    if style == "auto" and "auto_k" in c: return c["auto_k"]  # type: ignore[return-value]
    th, dist, occ, sliv, sh_pen, cov = float(c["th"]), float(c["dist"]), float(c["occ"]), float(c["sliv"]), float(c["sh_pen"]), float(c["cov_f"])  # type: ignore[arg-type]
    diag, is_wb = abs(math.sin(2.0 * th)), (c["kind"] == "wb")
    clean, base_q = ((occ <= (35_000.0 if is_wb else 1100.0)) and sh_pen < 5.0 and dist >= (720.0 if is_compact else 950.0)), (cov * 38.0 + (4.5 if c["sees_w"] else 0.0) - sh_pen - occ * (1.2e-4 if is_wb else 1.5e-4) - sliv * 2.5e-5)
    if style == "diagonal":
        return (clean, diag > 0.55, 23.0 <= (abs(math.degrees(th)) % 90.0) <= 67.0, sliv < 900.0, base_q + diag * 22.0 + min(2.4, dist / 2500.0) * 7.5 + min(1.8, math.hypot(float(c["ex"]) - rcent.x, float(c["ey"]) - rcent.y) / 2800.0) * 4.5 + (8.5 if (az0 is not None and _ang_diff(th, az0) >= math.radians(45.0)) else 0.0))  # type: ignore[arg-type]
    if style == "axial": return (clean, diag < 0.28, sliv < 750.0, base_q + (0.30 - min(0.30, diag)) * 55.0 + min(2.2, dist / 2600.0) * 6.5 + (7.0 if (is_compact and is_wb) else 0.0))
    if style == "reverse": return (clean, (ad := _ang_diff(th, az0) if az0 is not None else math.pi) >= math.radians(110.0), int(ad // math.radians(22.0)), sliv < 950.0, base_q + ad * 6.0 + min(2.2, dist / 2500.0) * 7.5 + (5.0 if (is_compact and is_wb) else 0.0))
    if style == "intimate": return (occ < 950.0 and sh_pen < 5.0 and dist >= 680.0, not is_wb, 850.0 <= dist <= 3400.0, sliv < 800.0, base_q + max(0.0, 14.0 - abs(dist - 1850.0) / 180.0) + diag * 4.0)
    return (clean, sliv < 500.0, base_q + min(2.2, dist / 3000.0) * 6.0)

def _format_pose(scene: ResolvedScene, room_id: str, room_name: str, area_mm2: float, c: dict[str, object], style: str, lights: list[list[float]]) -> dict[str, object]:
    s_focal, eye_z, sh_y = _style_lens_and_eye(scene, room_id, room_name, area_mm2, style, wall_back=(wb := c["kind"] == "wb"))
    ex_m, ey_m, tx_m, ty_m = round(float(c["ex"]) / 1000.0, 3), round(float(c["ey"]) / 1000.0, 3), round(float(c["tx"]) / 1000.0, 3), round(float(c["ty"]) / 1000.0, 3)  # type: ignore[arg-type]
    return {"view": room_id, "camera_style": style, "azimuth_deg": round(math.degrees(math.atan2(ty_m - ey_m, tx_m - ex_m)), 1), "eye_m": [ex_m, ey_m, eye_z], "target_m": [tx_m, ty_m, eye_z], "focal_mm": float(c["focal"]) if wb else s_focal, "clip_start": float(c["clip_m"]), "two_point": True, "shift_y": sh_y, "hide_room_ceilings": False, "room_light_centers_m": lights}  # type: ignore[arg-type]

def compute_camera_pose(scene: ResolvedScene, view: str, *, angle: str = "auto") -> dict[str, object]:
    """Compute collision-, sliver-, and occlusion-free camera pose for `view` ('birdseye' or room_id)."""
    if angle not in VALID_CAMERA_STYLES: raise ValueError(f"Invalid camera angle/style '{angle}'; expected one of {VALID_CAMERA_STYLES}")
    xs, ys = [pt[0] / 1000.0 for pt in scene.base_shell.outer_boundary], [pt[1] / 1000.0 for pt in scene.base_shell.outer_boundary]
    cx, cy, span, lights = (min(xs) + max(xs)) / 2.0, (min(ys) + max(ys)) / 2.0, max(max(xs) - min(xs), max(ys) - min(ys)), _room_light_centers_m(scene)
    if view == "birdseye": return {"view": "birdseye", "camera_style": angle, "azimuth_deg": 90.0, "eye_m": [round(cx, 3), round(min(ys) - span * 0.55, 3), round(span * 0.92, 3)], "target_m": [round(cx, 3), round(cy, 3), 0.7], "focal_mm": _preset_focal(scene, "birdseye")[0] or 36.0, "clip_start": 0.12, "two_point": False, "shift_y": 0.0, "hide_room_ceilings": True, "room_light_centers_m": lights}
    if (room := next((r for r in scene.rooms if r.id == view), None)) is None: raise ValueError(f"Unknown render view '{view}'; expected 'birdseye' or one of {[r.id for r in scene.rooms]}")
    room_poly, tall_occ, (win_avoid, win_by_room) = Polygon(room.polygon), _build_tall_occluders(scene), _window_avoid_and_centers(scene)
    rx0, ry0, rx1, ry1 = room_poly.bounds
    is_compact, wpts = (room_poly.area < 14_500_000.0) or (min(rx1 - rx0, ry1 - ry0) < 3400.0), win_by_room.get(room.id, [])
    apool = _build_candidates(scene, room, room_poly, tall_occ, win_avoid, wpts, "auto", multi=False)
    ac = apool[0] if (len(apool) == 1 and apool[0]["kind"] == "wb") else (max(apool, key=lambda c: c["auto_k"]) if apool else {"kind": "in", "ex": rx0 + (rx1 - rx0) * 0.22, "ey": ry0 + (ry1 - ry0) * 0.22, "tx": rx0 + (rx1 - rx0) * 0.78, "ty": ry0 + (ry1 - ry0) * 0.78, "focal": _style_lens_and_eye(scene, room.id, room.name, room_poly.area, "auto", wall_back=False)[0], "clip_m": 0.12})  # type: ignore[arg-type,return-value]
    auto_p = _format_pose(scene, room.id, room.name, room_poly.area, ac, "auto", lights)
    if angle == "auto" or not (pool := _build_candidates(scene, room, room_poly, tall_occ, win_avoid, wpts, angle, multi=True)): return {**auto_p, "camera_style": angle}
    return _format_pose(scene, room.id, room.name, room_poly.area, max(pool, key=lambda c: _score_candidate(c, angle, room_poly.centroid, is_compact, math.radians(float(auto_p["azimuth_deg"])))), angle, lights)  # type: ignore[arg-type]

def compute_room_camera_poses(scene: ResolvedScene, room_id: str, *, count: int = 1, style: str = "auto") -> list[dict[str, object]]:
    """Compute `count` diverse, unobstructed architectural camera poses (`>= 55°` azimuth separation) for `room_id`."""
    if style not in VALID_CAMERA_STYLES or count < 1: raise ValueError(f"Invalid style='{style}' or count={count}")
    if room_id == "birdseye" or count == 1: return [compute_camera_pose(scene, room_id, angle=style)]
    if (room := next((r for r in scene.rooms if r.id == room_id), None)) is None: raise ValueError(f"Unknown room_id '{room_id}'; expected one of {[r.id for r in scene.rooms]}")
    room_poly, lights, tall_occ, (win_avoid, win_by_room) = Polygon(room.polygon), _room_light_centers_m(scene), _build_tall_occluders(scene), _window_avoid_and_centers(scene)
    rx0, ry0, rx1, ry1 = room_poly.bounds
    is_compact, rcent = (room_poly.area < 14_500_000.0) or (min(rx1 - rx0, ry1 - ry0) < 3400.0), room_poly.centroid
    pool, chosen, roles = _build_candidates(scene, room, room_poly, tall_occ, win_avoid, win_by_room.get(room.id, []), "reverse", multi=True), [compute_camera_pose(scene, room_id, angle=style)], _MULTI_ROLES[style]
    for idx in range(1, count):
        role, prev_az = roles[min(idx, len(roles) - 1)], [math.radians(float(p["azimuth_deg"])) for p in chosen]  # type: ignore[arg-type]
        rcands = [c for c in pool if not (role == "intimate" and c["kind"] == "wb")] or pool
        far = [c for c in rcands if all(_ang_diff(float(c["th"]), pa) >= math.radians(56.0) for pa in prev_az)] or [c for c in rcands if all(math.hypot(float(c["ex"]) / 1000.0 - float(p["eye_m"][0]), float(c["ey"]) / 1000.0 - float(p["eye_m"][1])) >= 1.8 and math.hypot(float(c["tx"]) / 1000.0 - float(p["target_m"][0]), float(c["ty"]) / 1000.0 - float(p["target_m"][1])) >= 0.6 for p in chosen)]  # type: ignore[arg-type,index]
        if not (cands := far or rcands): break
        pick = max(cands, key=lambda c: (*_score_candidate(c, role, rcent, is_compact, prev_az[0]), min(_ang_diff(float(c["th"]), pa) for pa in prev_az)))  # type: ignore[arg-type]
        chosen.append(_format_pose(scene, room.id, room.name, room_poly.area, pick, role, lights))
    return chosen

def render_blend_view(blend_path: Path, resolved_json: Path, view: str, mode: str, out_image: Path, *, script_only: bool = False, angle: str = "auto") -> dict[str, object]:
    """Compute camera pose in `.venv` and invoke Blender `bpy_runner.py render`."""
    if mode not in {"draft", "final"}: raise ValueError(f"Invalid render mode '{mode}'; expected 'draft' or 'final'")
    if not resolved_json.exists(): raise FileNotFoundError(f"Resolved scene JSON not found: {resolved_json}")
    cam_pose = compute_camera_pose(ResolvedScene.model_validate_json(resolved_json.read_text(encoding="utf-8")), view, angle=angle)
    out_image.parent.mkdir(parents=True, exist_ok=True)
    (cam_cfg_path := out_image.with_suffix(".camera.json")).write_text(json.dumps({**cam_pose, "mode": mode}, indent=2), encoding="utf-8")
    if script_only or (blender_bin := find_blender_binary()) is None:
        return {"ok": True, "blender_executed": False, "blender_binary": find_blender_binary(), "camera_json": str(cam_cfg_path), "target_image": str(out_image), "command": f"blender -b {blend_path} -P {BPY_RUNNER_PATH} -- render {cam_cfg_path} {out_image}"}
    if not blend_path.exists(): raise FileNotFoundError(f"Blend file not found: {blend_path}")
    (log_dir := out_image.parent / ".hd_logs").mkdir(parents=True, exist_ok=True)
    proc = subprocess.run([blender_bin, "-b", str(blend_path), "-P", str(BPY_RUNNER_PATH), "--", "render", str(cam_cfg_path), str(out_image)], capture_output=True, text=True, encoding="utf-8", errors="replace")
    (log_fp := log_dir / f"blender_render_{view}_{mode}.log").write_text(f"rc={proc.returncode}\nSTDOUT:\n{proc.stdout}\nSTDERR:\n{proc.stderr}\n", encoding="utf-8")
    if proc.returncode != 0: raise RuntimeError(f"Blender render failed (rc={proc.returncode}); see {log_fp}")
    return {"ok": True, "blender_executed": True, "camera_json": str(cam_cfg_path), "output_image": str(out_image)}
