"""Shapely pre-solver for stepped coffer ceilings, 2D downlight cutouts, monolithic counters, curtains, tiles & rugs."""

from __future__ import annotations

import math
from shapely import snap
from shapely.geometry import LineString, MultiPoint, Point, Polygon, box
from shapely.ops import clip_by_rect, linemerge, substring, unary_union

from hd.blender.build_floor import _extract_polygons
from hd.blender.hardscape_tile_light import compute_room_downlights, compute_room_tile_layout
from hd.spatial.geom import item_polygon, wall_polygon, wall_unit_vectors
from hd.spatial.solver import ResolvedScene

WET_KEYS, BATH_KEYS, NO_CURT_KEYS = ("卫", "厨", "洗", "宠", "设备", "阳台"), ("卫",), ("卫", "厨", "洗", "宠", "设备")
FLAT_2600_KEYS, CORRIDOR_KEYS = ("厨", "洗", "宠", "衣帽"), ("走廊", "过道", "玄关", "设备")
_SKIP_CNT_SYMS = {"fireplace", "screen", "sill", "feature_wall", "integrated_study_desk", "tatami", "tatami_wardrobe", "open_shelf", "wall_cabinet", "hood_wall_cab", "study_wall_cab"}


def _largest_poly(geom) -> Polygon | None:
    return max(polys, key=lambda g: g.area) if (polys := _extract_polygons(geom)) else None


def _split_all_holes(poly: Polygon, depth: int = 0) -> list[Polygon]:
    if not poly.interiors or depth >= 24: return [poly] if poly.area > 4.0 else []
    minx, miny, maxx, maxy = poly.bounds
    hcs = [Polygon(r).centroid for r in poly.interiors]
    if (maxx - minx) >= (maxy - miny):
        cx = sorted(c.x for c in hcs)[len(hcs) // 2]
        halves = (clip_by_rect(poly, minx - 10, miny - 10, cx, maxy + 10), clip_by_rect(poly, cx, miny - 10, maxx + 10, maxy + 10))
    else:
        cy = sorted(c.y for c in hcs)[len(hcs) // 2]
        halves = (clip_by_rect(poly, minx - 10, miny - 10, maxx + 10, cy), clip_by_rect(poly, minx - 10, cy, maxx + 10, maxy + 10))
    return [sp for h in halves for p in _extract_polygons(h) if p.area > 4.0 for sp in _split_all_holes(p, depth + 1)]


def _hole_free_rings(geom) -> list[list[list[float]]]:
    out: list[list[list[float]]] = []
    for poly in _extract_polygons(geom):
        if poly.area <= 25.0: continue
        if len(pieces := _split_all_holes(poly)) > 1:
            pts = MultiPoint([pt for pc in pieces for pt in list(pc.exterior.coords)[:-1]])
            pieces = [_largest_poly(snap(pc, pts, 0.35)) or pc for pc in pieces]
        for pc in pieces:
            raw = [[round(x, 1), round(y, 1)] for x, y in list(pc.exterior.coords)[:-1]]
            if len(ring := [p for k, p in enumerate(raw) if p != raw[k - 1]]) >= 3: out.append(ring)
    return out


def _punch_downlights(sof_body, dls: list[list[float]]):
    return sof_body if (not dls or sof_body.is_empty) else sof_body.difference(unary_union([Point(float(dx), float(dy)).buffer(32.0, quad_segs=10) for dx, dy in dls]))


def _sample_downlights(ring_line: LineString, spacing_mm: float = 1350.0) -> list[list[float]]:
    if (total := ring_line.length) < 600.0: return []
    n = max(2, min(10, int(round(total / spacing_mm))))
    return [[round(ring_line.interpolate((i + 0.5) * (total / n)).x, 1), round(ring_line.interpolate((i + 0.5) * (total / n)).y, 1)] for i in range(n)]


def _best_line(geom) -> LineString | None:
    if geom is None or geom.is_empty: return None
    if (merged := (geom if geom.geom_type == "LineString" else linemerge(geom))).geom_type == "LineString": return merged
    return max(lines, key=lambda g: g.length) if (lines := [g for g in getattr(merged, "geoms", []) if g.geom_type == "LineString"]) else None


def _chain_gentle_windows(segs: list[LineString], max_gap: float = 180.0, max_turn_deg: float = 44.0) -> list[LineString]:
    unused, chains = [list(s.coords) for s in segs if s.length >= 200.0], []
    def _ok(p0, p1, q0, q1) -> bool:
        l0, l1 = math.hypot(p1[0] - p0[0], p1[1] - p0[1]) or 1.0, math.hypot(q1[0] - q0[0], q1[1] - q0[1]) or 1.0
        dot = max(-1.0, min(1.0, ((p1[0] - p0[0]) * (q1[0] - q0[0]) + (p1[1] - p0[1]) * (q1[1] - q0[1])) / (l0 * l1)))
        return math.hypot(p1[0] - q0[0], p1[1] - q0[1]) <= max_gap and math.degrees(math.acos(dot)) <= max_turn_deg
    while unused:
        cur, changed = unused.pop(0), True
        while changed:
            changed = False
            for idx, cand in enumerate(unused):
                hit = next(((cp, dp) for cp in (cur, list(reversed(cur))) for dp in (cand, list(reversed(cand))) if _ok(cp[-2], cp[-1], dp[0], dp[1])), None)
                if hit is not None:
                    cp, dp = hit
                    cur, changed = cp + (dp[1:] if math.hypot(cp[-1][0] - dp[0][0], cp[-1][1] - dp[0][1]) < 5.0 else dp), True
                    unused.pop(idx)
                    break
        if len(cur) >= 2: chains.append(LineString(cur))
    return chains


def _inscribed_clean_coffer(eroded: Polygon) -> Polygon | None:
    minx, miny, maxx, maxy = eroded.bounds
    if maxx - minx < 1200.0 or maxy - miny < 1200.0: return None
    simp = eroded.simplify(35.0, preserve_topology=True)
    vx = sorted({round(minx + (maxx - minx) * i / 12.0, 1) for i in range(13)} | {round(x, 1) for x, _ in simp.exterior.coords if minx <= x <= maxx})
    vy = sorted({round(miny + (maxy - miny) * i / 12.0, 1) for i in range(13)} | {round(y, 1) for _, y in simp.exterior.coords if miny <= y <= maxy})
    prep_p, best_rect, best_area = eroded.buffer(6.0), None, 0.0
    for i, x0 in enumerate(vx):
        for x1 in vx[i + 1 :]:
            if x1 - x0 < 1250.0: continue
            for j, y0 in enumerate(vy):
                for y1 in vy[j + 1 :]:
                    if y1 - y0 >= 1250.0 and (area := (x1 - x0) * (y1 - y0)) > best_area and prep_p.contains(cand := box(x0, y0, x1, y1)):
                        best_area, best_rect = area, cand
    if best_rect is None: return None
    rad = min(320.0, (best_rect.bounds[2] - best_rect.bounds[0]) * 0.22, (best_rect.bounds[3] - best_rect.bounds[1]) * 0.22)
    return _largest_poly(best_rect.buffer(-rad, quad_segs=12).buffer(rad, quad_segs=12)) or best_rect


def _collect_window_curtain_spans(scene: ResolvedScene) -> tuple[list[Polygon], list[dict[str, object]]]:
    ceil_top, wmap = float(scene.base_shell.ceiling_height_mm), {w.id: w for w in scene.active_walls}
    room_polys = [(r, Polygon(r.polygon)) for r in scene.rooms]
    sill_benches = [(item_polygon(it), float(it.size_mm[2])) for it in scene.items if ((it.symbol in {"sill", "tatami"} and min(it.size_mm[0], it.size_mm[1]) >= 340.0 and it.size_mm[2] >= 320.0) or (it.category in {"cabinet", "sanitary"} and (float(it.computed_transform.z_mm) if it.computed_transform else 0.0) < 80.0 and 650.0 <= float(it.size_mm[2]) <= 1150.0))]
    tall_clip_by_room: dict[str, list[Polygon]] = {}
    for it in scene.items:
        if (float(it.computed_transform.z_mm) if it.computed_transform else 0.0) + float(it.size_mm[2]) >= 2350.0 and it.category in {"cabinet", "wardrobe", "appliance"}:
            tall_clip_by_room.setdefault(it.room_id, []).append(item_polygon(it).buffer(24.0, join_style=2))
    win_groups: dict[str, list[tuple[LineString, float, float]]] = {}
    for op in scene.active_openings:
        w = wmap.get(op.wall_id)
        if op.kind not in {"window", "sliding_door"} or w is None or op.width_mm < 280.0 or (op.sill_mm + op.height_mm) < 2000.0: continue
        _, ux, uy, _, _ = wall_unit_vectors(w)
        seg = LineString([(w.start[0] + ux * op.offset_mm, w.start[1] + uy * op.offset_mm), (w.start[0] + ux * (op.offset_mm + op.width_mm), w.start[1] + uy * (op.offset_mm + op.width_mm))])
        min_d = min((rp.distance(seg) for _, rp in room_polys), default=999.0)
        near_hab = [r for r, rp in room_polys if not any(k in r.name for k in ("阳台", "设备")) and rp.distance(seg) <= min_d + 25.0]
        if min_d >= 420.0 or len(near_hab) >= 2 or (op.kind == "sliding_door" and not any("阳台" in r.name for r, rp in room_polys if rp.distance(seg) <= min_d + 25.0)): continue
        cands = near_hab if (op.kind == "sliding_door" and near_hab) else [r for r, rp in room_polys if rp.distance(seg) <= min_d + 25.0]
        best_r = min(((0.0, r) for r in cands if not any(k in r.name for k in NO_CURT_KEYS)), key=lambda t: t[1].id, default=(999.0, None))
        if best_r[0] < 420.0 and best_r[1] is not None:
            win_groups.setdefault(best_r[1].id, []).append((seg, op.sill_mm, w.thickness_mm / 2.0))

    pockets, spans, rmap = [], [], {r.id: Polygon(r.polygon) for r in scene.rooms}
    for rid, entries in win_groups.items():
        rpoly, rcent, half_wt = rmap[rid], rmap[rid].centroid, max(e[2] for e in entries)
        lines = _chain_gentle_windows([e[0] for e in entries])
        max_len, tall_clip = max((ln.length for ln in lines), default=0.0), (unary_union(tall_clip_by_room[rid]) if rid in tall_clip_by_room else Polygon())
        for raw_ln in lines:
            ln = _best_line(raw_ln.difference(tall_clip.buffer(160.0, join_style=2))) if not tall_clip.is_empty else raw_ln
            if ln is None or ln.length < 680.0: continue
            pockets.extend(p for p in _extract_polygons(ln.buffer(half_wt + 250.0, cap_style=2, join_style=2).intersection(rpoly)) if p.area > 5000.0)
            probe_pos, probe_neg = _best_line(ln.offset_curve(half_wt + 90.0, join_style=2)), _best_line(ln.offset_curve(-(half_wt + 90.0), join_style=2))
            sgn = -1.0 if (probe_neg is not None and (probe_pos is None or probe_neg.distance(rpoly) + 5.0 < probe_pos.distance(rpoly) or (rpoly.intersects(probe_neg) and not rpoly.intersects(probe_pos)) or (rpoly.intersects(probe_neg) and probe_neg.distance(rcent) < probe_pos.distance(rcent)))) else 1.0
            sheer_ln, drape_ln = _best_line(ln.offset_curve(sgn * (half_wt + 68.0), join_style=2)), _best_line(ln.offset_curve(sgn * (half_wt + 162.0), join_style=2))
            if sheer_ln is None or drape_ln is None: continue
            hit_sills = [sh for sp, sh in sill_benches if sp.intersects(sheer_ln.buffer(180.0))]
            z_bot, z_top = (max(hit_sills) + 12.0) if hit_sills else 15.0, ceil_top - 20.0
            with_drapes, d_len = ln.length >= max(1650.0, max_len * 0.65), min(650.0, drape_ln.length * 0.20)
            drape_a, drape_b = (substring(drape_ln, 0.0, d_len), substring(drape_ln, max(0.0, drape_ln.length - d_len), drape_ln.length)) if with_drapes else (LineString(), LineString())
            s_segs = (substring(sheer_ln, 0.0, sheer_ln.length * 0.34), substring(sheer_ln, sheer_ln.length * 0.66, sheer_ln.length)) if sheer_ln.length >= 1350.0 else (sheer_ln,)
            track_u = unary_union([sheer_ln.buffer(6.5, cap_style=2, join_style=2), drape_ln.buffer(6.5, cap_style=2, join_style=2)]).intersection(rpoly)
            spans.append({"room_id": rid, "z_bot_mm": round(z_bot, 1), "z_top_mm": round(z_top, 1), "sheer_list": [[[round(x, 1), round(y, 1)] for x, y in g.coords] for g in s_segs if not g.is_empty], "drape_a_pts": [[round(x, 1), round(y, 1)] for x, y in drape_a.coords] if not drape_a.is_empty else [], "drape_b_pts": [[round(x, 1), round(y, 1)] for x, y in drape_b.coords] if not drape_b.is_empty else [], "sheer_track_pts": [[round(x, 1), round(y, 1)] for x, y in sheer_ln.coords], "drape_track_pts": [[round(x, 1), round(y, 1)] for x, y in drape_ln.coords], "track_rings": _hole_free_rings(track_u)})
    return pockets, spans


def _pocket_fields(r_pocket, sof_geom, ceil_top: float) -> tuple[object, dict[str, object]]:
    if r_pocket.is_empty: return sof_geom, {"pocket_rings": [], "pocket_top_mm": ceil_top - 14.0, "pocket_lip_rings": [], "pelmet_led_rings": []}
    lip, pel = r_pocket.buffer(22.0, join_style=2).intersection(sof_geom), r_pocket.difference(r_pocket.buffer(-12.0, join_style=2)).intersection(sof_geom.buffer(14.0, join_style=2))
    return (sof_geom.difference(lip) if not lip.is_empty else sof_geom), {"pocket_rings": _hole_free_rings(r_pocket), "pocket_top_mm": ceil_top - 14.0, "pocket_lip_rings": _hole_free_rings(lip), "pelmet_led_rings": _hole_free_rings(pel)}


def _build_fused_counters(scene: ResolvedScene, rmap: dict[str, Polygon]) -> tuple[list[dict[str, object]], list[str]]:
    by_room, block_by_room = {}, {obs.room_id: [] for obs in scene.base_shell.fixed_obstacles}
    for obs in scene.base_shell.fixed_obstacles: block_by_room[obs.room_id].append(box(obs.center[0] - obs.width_mm / 2, obs.center[1] - obs.depth_mm / 2, obs.center[0] + obs.width_mm / 2, obs.center[1] + obs.depth_mm / 2))
    for it in scene.items:
        if (tf := it.computed_transform) is None: continue
        ip, h_i, fstyle = item_polygon(it), float(it.size_mm[2]), ((it.lod200.front_style if it.lod200 else "") or "")
        is_van = it.category == "sanitary" and "马桶" not in it.name and "淋浴" not in it.name and not (it.symbol or "").startswith("shower")
        if float(tf.z_mm) < 80.0 and h_i > 1200.0 and it.category in {"cabinet", "wardrobe", "appliance"}: block_by_room.setdefault(it.room_id, []).append(ip)
        if (not it.asset_id and not it.polygon_mm and (is_van or (it.category == "cabinet" and not (it.lod200 and it.lod200.bays))) and (it.symbol or "") not in _SKIP_CNT_SYMS
                and fstyle not in {"open_shelf", "curio_grid"} and not any(k in it.name for k in ("多宝", "书柜", "背景墙", "护墙", "壁炉", "屏风")) and float(tf.z_mm) < 80.0 and 700.0 <= h_i <= 1150.0):
            by_room.setdefault(it.room_id, []).append((it, ip))

    counters, fused_ids = [], []
    for rid, cands in by_room.items():
        used = [False] * len(cands)
        for i in range(len(cands)):
            if used[i]: continue
            comp_idx, queue, used[i] = [i], [i], True
            while queue:
                it_c, p_c = cands[queue.pop()]
                for j in range(len(cands)):
                    if not used[j] and abs(float(it_c.size_mm[2]) - float(cands[j][0].size_mm[2])) <= 8.0 and p_c.distance(cands[j][1]) <= 25.0:
                        used[j] = True; comp_idx.append(j); queue.append(j)
            if len(comp_idx) < 2: continue
            comp = [cands[k][0] for k in comp_idx]; fused_ids.extend(it.id for it in comp)
            rpoly, blk_u, has_van = rmap.get(rid), (unary_union(block_by_room[rid]) if rid in block_by_room else Polygon()), any(it.category == "sanitary" for it in comp)
            slab = unary_union([cands[k][1] for k in comp_idx]).buffer(20.0, join_style=2).buffer(-20.0, join_style=2).buffer(2.0 if has_van else 10.0, join_style=2)
            if rpoly is not None: slab = slab.intersection(rpoly)
            if not blk_u.is_empty: slab = slab.difference(blk_u)
            for it in comp:
                if (is_v := it.category == "sanitary") or it.symbol == "sink_cabinet" or "水槽" in it.name or "洗护" in it.name:
                    tf, w_m, d_m = it.computed_transform, float(it.size_mm[0]), float(it.size_mm[1])
                    sw_b, sd_b, cy_c = (min(500.0, w_m * 0.50), min(320.0, d_m * 0.52), 30.0) if is_v else (min(600.0, w_m * 0.50), min(360.0, d_m * 0.58), 35.0)
                    cx0, cx1, cy0, cy1 = max(-w_m / 2 + 50.0, -sw_b / 2), min(w_m / 2 - 50.0, sw_b / 2), max(-d_m / 2 + 60.0, cy_c - sd_b / 2), min(d_m / 2 - 50.0, cy_c + sd_b / 2)
                    c, s = math.cos(math.radians(float(tf.rot_deg))), math.sin(math.radians(float(tf.rot_deg)))
                    slab = slab.difference(Polygon([(tf.x_mm + lx * c - ly * s, tf.y_mm + lx * s + ly * c) for lx, ly in ((cx0, cy0), (cx1, cy0), (cx1, cy1), (cx0, cy1))]))
            is_wet_c = has_van or any(it.symbol in {"sink_cabinet", "cooktop_cabinet"} or any(w in it.name for w in ("水槽", "洗护", "灶")) or any(k in rid for k in ("kit", "laundry", "pet", "bath")) for it in comp)
            counters.append({"id": f"{rid}_{comp[0].id}", "room_id": rid, "item_ids": [it.id for it in comp], "z_top_mm": round(sum(float(it.size_mm[2]) for it in comp) / len(comp), 1), "thick_mm": 80.0 if has_van else 36.0, "mat": "jade_marble" if is_wet_c else "walnut", "rings": _hole_free_rings(slab), "backsplash_rings": []})
    return counters, fused_ids


def build_hardscape_data(scene: ResolvedScene) -> dict[str, object]:
    """Compute stepped ceiling slabs, 2D downlight apertures, coves, curtains, fused counters, floor tiles & rugs."""
    ceil_top = float(scene.base_shell.ceiling_height_mm)
    pockets, curtain_spans = _collect_window_curtain_spans(scene)
    pocket_union = unary_union(pockets) if pockets else Polygon()
    tall_by_room, floor_blockers = {}, []
    for it in scene.items:
        ip, z_bot_i = item_polygon(it), (float(it.computed_transform.z_mm) if it.computed_transform else 0.0)
        if z_bot_i + float(it.size_mm[2]) >= 2350.0 and it.category in {"cabinet", "wardrobe", "appliance"}:
            tall_by_room.setdefault(it.room_id, []).append((ip.buffer(35.0, join_style=2), z_bot_i + float(it.size_mm[2])))
        if (z_bot_i < 80.0 and it.category in {"cabinet", "wardrobe", "appliance", "sanitary"}) or it.symbol in {"feature_wall", "sill", "fireplace", "tatami", "shower_3panel", "shower_l", "shower_arc"}:
            floor_blockers.append(ip.buffer(25.0, join_style=2))

    wmap, op_blockers, thresholds = {w.id: w for w in scene.active_walls}, [], []
    for op in scene.active_openings:
        if (w := wmap.get(op.wall_id)) is None or op.sill_mm > 180.0: continue
        _, ux, uy, _, _ = wall_unit_vectors(w)
        seg = LineString([(w.start[0] + ux * op.offset_mm, w.start[1] + uy * op.offset_mm), (w.start[0] + ux * (op.offset_mm + op.width_mm), w.start[1] + uy * (op.offset_mm + op.width_mm))])
        op_blockers.append(seg.buffer(w.thickness_mm / 2.0 + 55.0, cap_style=2, join_style=2))
        if op.kind in {"door", "arch", "sliding_door"}:
            thresholds.extend(_hole_free_rings(seg.buffer(w.thickness_mm / 2.0 - 4.0, cap_style=2, join_style=2)))

    ceilings, skirtings, bath_walls, floor_panels, rugs = [], [], [], [], []
    wall_near_u = unary_union([wall_polygon(w).buffer(32.0, join_style=2) for w in scene.active_walls]) if scene.active_walls else Polygon()
    blocker_u, rmap = (unary_union(floor_blockers + op_blockers) if (floor_blockers or op_blockers) else Polygon()), {r.id: Polygon(r.polygon) for r in scene.rooms}
    for r in scene.rooms:
        rpoly, rname = rmap[r.id], r.name
        is_bath, is_flat2600, is_corr, is_wet = any(k in rname for k in BATH_KEYS), any(k in rname for k in FLAT_2600_KEYS), any(k in rname for k in CORRIDOR_KEYS), any(k in rname for k in WET_KEYS)
        r_pocket = rpoly.intersection(pocket_union) if (not is_wet and not pocket_union.is_empty) else Polygon()
        if is_bath or is_flat2600 or is_corr:
            z_sof = (ceil_top - 350.0) if is_bath else ((ceil_top - 200.0) if is_flat2600 else (ceil_top - 320.0))
            inner = rpoly.buffer(-95.0 if is_bath else -16.0, join_style=2)
            sof_body, p_fields = _pocket_fields(r_pocket, (inner if not inner.is_empty else rpoly).difference(r_pocket), ceil_top)
            rec_rings = _hole_free_rings((rpoly.difference(inner) if not inner.is_empty else Polygon()).difference(r_pocket))
            bath_led = _hole_free_rings(rpoly.buffer(-30.0, join_style=2).difference(rpoly.buffer(-48.0, join_style=2))) if is_bath else []
            dl_ring = _largest_poly(sof_body.buffer(-min(480.0, math.sqrt(rpoly.area) * 0.25), join_style=2))
            dls = compute_room_downlights(rpoly, r.lighting) if r.lighting is not None else (_sample_downlights(dl_ring.exterior, 1200.0 if is_bath else 1400.0) if dl_ring is not None else [[round(rpoly.centroid.x, 1), round(rpoly.centroid.y, 1)]])
            dls_use = dls if r.lighting else dls[:6]
            ceilings.append({"room_id": r.id, "kind": "flat", "soffit_z_mm": z_sof, "ceil_top_mm": ceil_top, "soffit_rings": _hole_free_rings(_punch_downlights(sof_body, dls_use)), "recess_rings": rec_rings, "coffer_rings": rec_rings, "coffer_z_mm": z_sof + (60.0 if is_bath else 22.0), "cove_lip_rings": [], "led_rings": bath_led, "downlights_mm": dls_use, "linear_slot": None, **p_fields})
        else:
            talls = tall_by_room.get(r.id, [])
            z_sof = min(ceil_top - 200.0, max([h for _, h in talls], default=ceil_top - 320.0))
            avail = rpoly.difference(unary_union([p for p, _ in talls]) if talls else Polygon()).difference(r_pocket)
            if r.id == "r_bed_master":
                minx, miny, maxx, maxy = rpoly.bounds
                avail = avail.intersection(box(minx + 2450.0, miny, maxx, maxy))
            margin = 460.0 if ("客" in rname or "餐" in rname) else 360.0
            raw_cof = _largest_poly(avail.buffer(-margin, join_style=2))
            cof = _inscribed_clean_coffer(raw_cof) if raw_cof is not None and raw_cof.area > 1_800_000.0 else None
            if cof is not None and cof.area > 1_500_000.0:
                sof_body, p_fields = _pocket_fields(r_pocket, rpoly.difference(cof).difference(r_pocket), ceil_top)
                dl_track = cof.buffer(margin * 0.48, join_style=2)
                dls = compute_room_downlights(rpoly, r.lighting) if r.lighting is not None else (_sample_downlights(dl_track.exterior, 1450.0) if isinstance(dl_track, Polygon) else [])
                dls_use, cc, cb, cof_rings = (dls if r.lighting else dls[:8]), cof.centroid, cof.bounds, _hole_free_rings(cof)
                along_y, max_span = (cb[3] - cb[1]) >= (cb[2] - cb[0]), max(cb[2] - cb[0], cb[3] - cb[1])
                slot_len = min(2800.0, max_span * 0.64) if any(k in rname for k in ("客", "餐", "主卧")) else 0.0
                ceilings.append({"room_id": r.id, "kind": "coffer", "soffit_z_mm": z_sof, "ceil_top_mm": ceil_top, "soffit_rings": _hole_free_rings(_punch_downlights(sof_body, dls_use)), "recess_rings": cof_rings, "coffer_rings": cof_rings, "coffer_z_mm": ceil_top - 80.0, "eye1_rings": _hole_free_rings(sof_body.intersection(rpoly.difference(rpoly.buffer(-48.0, join_style=2)))), "eye2_rings": _hole_free_rings(sof_body.intersection(rpoly.difference(rpoly.buffer(-22.0, join_style=2)))), "cove_lip_rings": _hole_free_rings(cof.difference(cof.buffer(-92.0, quad_segs=10))), "baffle_rings": _hole_free_rings(cof.buffer(-74.0, quad_segs=10).difference(cof.buffer(-92.0, quad_segs=10))), "led_rings": _hole_free_rings(cof.buffer(-44.0, quad_segs=10).difference(cof.buffer(-66.0, quad_segs=10))), "vault_mould_rings": _hole_free_rings(cof.buffer(-125.0, quad_segs=10).difference(cof.buffer(-142.0, quad_segs=10))), "downlights_mm": dls_use, "linear_slot": [round(cc.x, 1), round(cc.y, 1), round(slot_len, 1), 1 if along_y else 0] if slot_len >= 850.0 else None, **p_fields})
            else:
                sof_body, p_fields = _pocket_fields(r_pocket, rpoly.difference(r_pocket), ceil_top)
                dl_ring, rp_c = _largest_poly(sof_body.buffer(-min(500.0, math.sqrt(rpoly.area) * 0.24), join_style=2)), sof_body.representative_point()
                dls = compute_room_downlights(rpoly, r.lighting) if r.lighting is not None else (_sample_downlights(dl_ring.exterior, 1450.0) if dl_ring is not None else [[round(rp_c.x, 1), round(rp_c.y, 1)]])
                dls_use = dls if r.lighting else dls[:6]
                ceilings.append({"room_id": r.id, "kind": "flat", "soffit_z_mm": z_sof, "ceil_top_mm": ceil_top, "soffit_rings": _hole_free_rings(_punch_downlights(sof_body, dls_use)), "recess_rings": [], "coffer_rings": [], "coffer_z_mm": z_sof, "cove_lip_rings": [], "downlights_mm": dls_use, "linear_slot": None, **p_fields})

        if is_bath:
            bath_walls.append({"room_id": r.id, "h_mm": ceil_top - 288.0, "rings": _hole_free_rings(rpoly.difference(rpoly.buffer(-4.0, join_style=2)).difference(unary_union(op_blockers) if op_blockers else Polygon()))})
        if not is_wet and isinstance(inset_ring := rpoly.buffer(-6.0, join_style=2), Polygon) and not inset_ring.is_empty:
            free_line = inset_ring.exterior.intersection(wall_near_u).difference(blocker_u)
            for sg in ([free_line] if free_line.geom_type == "LineString" else [g for g in getattr(free_line, "geoms", []) if g.geom_type == "LineString"]):
                if sg.length >= 120.0: skirtings.extend({"room_id": r.id, "ring": rg} for rg in _hole_free_rings(sg.buffer(6.0, cap_style=2, join_style=2)))

        inner_fl = rpoly.buffer(-4.0, join_style=2)
        if r.tile is not None:
            tl_res = compute_room_tile_layout(inner_fl, r.tile)
            floor_panels.append({"room_id": r.id, "is_wet": is_wet, "tiles": tl_res["tiles"], "tile_stats": {k: v for k, v in tl_res.items() if k != "tiles"}})
        elif not is_wet:
            floor_panels.append({"room_id": r.id, "is_wet": False, "tiles": _hole_free_rings(inner_fl)})
        else:
            sx_t, sy_t, gap = 750.0, 1500.0, 0.9
            minx, miny, maxx, maxy = rpoly.bounds
            tiles = [rg for gx in range(int(math.floor(minx / sx_t) * sx_t), int(maxx) + 1, int(sx_t)) for gy in range(int(math.floor(miny / sy_t) * sy_t), int(maxy) + 1, int(sy_t)) if not (cell := box(gx + gap, gy + gap, gx + sx_t - gap, gy + sy_t - gap).intersection(inner_fl)).is_empty and cell.area > 900.0 for rg in _hole_free_rings(cell)]
            floor_panels.append({"room_id": r.id, "is_wet": True, "tiles": tiles})

    imap = {it.id: it for it in scene.items}
    for rid_k, iid_k, hw_r, hd1, hd2, rad_r in (("living", "desk_living", 1950, 1450, 1450, 320), ("master", "bed_master", 1500, 1650, 950, 220)):
        if iid_k in imap and (tf := imap[iid_k].computed_transform):
            rug_p = box(tf.x_mm - hw_r, tf.y_mm - hd1, tf.x_mm + hw_r, tf.y_mm + hd2).buffer(-rad_r, quad_segs=9).buffer(rad_r, quad_segs=9)
            rugs.append({"id": rid_k, "outer": _hole_free_rings(rug_p), "inner": _hole_free_rings(rug_p.buffer(-150, quad_segs=8))})
    fused_counters, fused_counter_item_ids = _build_fused_counters(scene, rmap)
    return {"ceilings": ceilings, "curtain_spans": curtain_spans, "skirtings": skirtings, "bath_walls": bath_walls, "floor_panels": floor_panels, "thresholds": thresholds, "rugs": rugs, "fused_counters": fused_counters, "fused_counter_item_ids": fused_counter_item_ids}
