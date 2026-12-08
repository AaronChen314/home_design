"""Shapely pre-solver for stepped coffer ceilings, curtain pockets, floor grooves, rugs, and skirting."""

from __future__ import annotations

import math
from shapely.geometry import LineString, Polygon, box
from shapely.ops import linemerge, substring, unary_union

from hd.blender.build_floor import _extract_polygons, _split_hole_free
from hd.blender.hardscape_tile_light import compute_room_downlights, compute_room_tile_layout
from hd.spatial.geom import item_polygon, wall_unit_vectors
from hd.spatial.solver import ResolvedScene

WET_KEYS = ("卫", "厨", "洗", "宠", "设备", "阳台")
BATH_KEYS = ("卫",)
FLAT_2600_KEYS = ("厨", "洗", "宠", "衣帽")
CORRIDOR_KEYS = ("走廊", "过道", "玄关", "设备")


def _hole_free_rings(geom) -> list[list[list[float]]]:
    return [[[round(x, 1), round(y, 1)] for x, y in ring] for p in _extract_polygons(geom) if p.area > 25.0 for ring in _split_hole_free(p)]


def _largest_poly(geom) -> Polygon | None:
    polys = _extract_polygons(geom)
    return max(polys, key=lambda g: g.area) if polys else None


def _sample_downlights(ring_line: LineString, spacing_mm: float = 1350.0) -> list[list[float]]:
    if (total := ring_line.length) < 600.0:
        return []
    n = max(2, min(10, int(round(total / spacing_mm))))
    return [[round(ring_line.interpolate((i + 0.5) * (total / n)).x, 1), round(ring_line.interpolate((i + 0.5) * (total / n)).y, 1)] for i in range(n)]


def _best_line(geom) -> LineString | None:
    if geom is None or geom.is_empty:
        return None
    merged = geom if geom.geom_type == "LineString" else linemerge(geom)
    if merged.geom_type == "LineString":
        return merged
    lines = [g for g in getattr(merged, "geoms", []) if g.geom_type == "LineString"]
    return max(lines, key=lambda g: g.length) if lines else None


def _chain_gentle_windows(segs: list[LineString], max_gap: float = 180.0, max_turn_deg: float = 44.0) -> list[LineString]:
    """Chain adjacent window segments only across gentle curves/collinear joints (never across 90-deg bay steps)."""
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
                for c_pts in (cur, list(reversed(cur))):
                    for d_pts in (cand, list(reversed(cand))):
                        if _ok(c_pts[-2], c_pts[-1], d_pts[0], d_pts[1]):
                            cur = c_pts + (d_pts[1:] if math.hypot(c_pts[-1][0] - d_pts[0][0], c_pts[-1][1] - d_pts[0][1]) < 5.0 else d_pts)
                            unused.pop(idx)
                            changed = True
                            break
                    if changed:
                        break
                if changed:
                    break
        if len(cur) >= 2:
            chains.append(LineString(cur))
    return chains


def _inscribed_clean_coffer(eroded: Polygon) -> Polygon | None:
    """Find largest clean axis-aligned rectangle inside `eroded`, then round its 4 corners smoothly."""
    minx, miny, maxx, maxy = eroded.bounds
    if maxx - minx < 1200.0 or maxy - miny < 1200.0:
        return None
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
    """Build recessed curtain box polygons + full-span sheer, side-drape & dual-track polylines."""
    ceil_top = float(scene.base_shell.ceiling_height_mm)
    wmap = {w.id: w for w in scene.active_walls}
    room_polys = [(r, Polygon(r.polygon)) for r in scene.rooms]
    sill_benches = [(item_polygon(it), float(it.size_mm[2])) for it in scene.items if it.symbol in {"sill", "tatami"} and min(it.size_mm[0], it.size_mm[1]) >= 340.0 and it.size_mm[2] >= 320.0]
    tall_clip_by_room: dict[str, list[Polygon]] = {}
    for it in scene.items:
        z_top_i = (float(it.computed_transform.z_mm) if it.computed_transform else 0.0) + float(it.size_mm[2])
        if z_top_i >= 2350.0 and it.category in {"cabinet", "wardrobe", "appliance"}:
            tall_clip_by_room.setdefault(it.room_id, []).append(item_polygon(it).buffer(24.0, join_style=2))
    win_groups: dict[str, list[tuple[LineString, float, float]]] = {}
    for op in scene.active_openings:
        w = wmap.get(op.wall_id)
        if op.kind != "window" or w is None or op.width_mm < 280.0 or (op.sill_mm + op.height_mm) < 2000.0:
            continue
        _, ux, uy, _, _ = wall_unit_vectors(w)
        seg = LineString([(w.start[0] + ux * op.offset_mm, w.start[1] + uy * op.offset_mm), (w.start[0] + ux * (op.offset_mm + op.width_mm), w.start[1] + uy * (op.offset_mm + op.width_mm))])
        best_r, best_d = None, 420.0
        for r, rp in room_polys:
            if not any(k in r.name for k in WET_KEYS) and (d := rp.distance(seg)) < best_d:
                best_d, best_r = d, r
        if best_r is not None:
            win_groups.setdefault(best_r.id, []).append((seg, op.sill_mm, w.thickness_mm / 2.0))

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
            drape_a = substring(drape_ln, 0.0, d_len) if with_drapes else LineString()
            drape_b = substring(drape_ln, max(0.0, drape_ln.length - d_len), drape_ln.length) if with_drapes else LineString()
            s_segs = (substring(sheer_ln, 0.0, sheer_ln.length * 0.34), substring(sheer_ln, sheer_ln.length * 0.66, sheer_ln.length)) if sheer_ln.length >= 1350.0 else (sheer_ln,)
            sheer_list = [[[round(x, 1), round(y, 1)] for x, y in g.coords] for g in s_segs if not g.is_empty]
            track_u = unary_union([sheer_ln.buffer(6.5, cap_style=2, join_style=2), drape_ln.buffer(6.5, cap_style=2, join_style=2)]).intersection(rpoly)
            spans.append({"room_id": rid, "z_bot_mm": round(z_bot, 1), "z_top_mm": round(z_top, 1), "sheer_list": sheer_list, "drape_a_pts": [[round(x, 1), round(y, 1)] for x, y in drape_a.coords] if not drape_a.is_empty else [], "drape_b_pts": [[round(x, 1), round(y, 1)] for x, y in drape_b.coords] if not drape_b.is_empty else [], "sheer_track_pts": [[round(x, 1), round(y, 1)] for x, y in sheer_ln.coords], "drape_track_pts": [[round(x, 1), round(y, 1)] for x, y in drape_ln.coords], "track_rings": _hole_free_rings(track_u)})
    return pockets, spans


def _pocket_fields(r_pocket, sof_geom, ceil_top: float) -> tuple[object, dict[str, object]]:
    if r_pocket.is_empty:
        return sof_geom, {"pocket_rings": [], "pocket_top_mm": ceil_top - 14.0, "pocket_lip_rings": [], "pelmet_led_rings": []}
    lip = r_pocket.buffer(22.0, join_style=2).intersection(sof_geom)
    pel = r_pocket.difference(r_pocket.buffer(-12.0, join_style=2)).intersection(sof_geom.buffer(14.0, join_style=2))
    return (sof_geom.difference(lip) if not lip.is_empty else sof_geom), {"pocket_rings": _hole_free_rings(r_pocket), "pocket_top_mm": ceil_top - 14.0, "pocket_lip_rings": _hole_free_rings(lip), "pelmet_led_rings": _hole_free_rings(pel)}


def build_hardscape_data(scene: ResolvedScene) -> dict[str, object]:
    """Compute stepped ceiling slabs, coves, lights, curtains, floor tiles, rugs, and skirting."""
    ceil_top = float(scene.base_shell.ceiling_height_mm)
    pockets, curtain_spans = _collect_window_curtain_spans(scene)
    pocket_union = unary_union(pockets) if pockets else Polygon()
    tall_by_room: dict[str, list[tuple[Polygon, float]]] = {}
    floor_blockers: list[Polygon] = []
    for it in scene.items:
        ip = item_polygon(it)
        z_bot_i = float(it.computed_transform.z_mm) if it.computed_transform else 0.0
        if z_bot_i + float(it.size_mm[2]) >= 2350.0 and it.category in {"cabinet", "wardrobe", "appliance"}:
            tall_by_room.setdefault(it.room_id, []).append((ip.buffer(35.0, join_style=2), z_bot_i + float(it.size_mm[2])))
        if (z_bot_i < 80.0 and it.category in {"cabinet", "wardrobe", "appliance", "sanitary"}) or it.symbol in {"feature_wall", "sill", "fireplace", "tatami", "shower_3panel", "shower_l", "shower_arc"}:
            floor_blockers.append(ip.buffer(25.0, join_style=2))

    wmap = {w.id: w for w in scene.active_walls}
    op_blockers, thresholds = [], []
    for op in scene.active_openings:
        w = wmap.get(op.wall_id)
        if w is None or op.sill_mm > 180.0:
            continue
        _, ux, uy, _, _ = wall_unit_vectors(w)
        seg = LineString([(w.start[0] + ux * op.offset_mm, w.start[1] + uy * op.offset_mm), (w.start[0] + ux * (op.offset_mm + op.width_mm), w.start[1] + uy * (op.offset_mm + op.width_mm))])
        op_blockers.append(seg.buffer(w.thickness_mm / 2.0 + 55.0, cap_style=2, join_style=2))
        if op.kind in {"door", "arch", "sliding_door"}:
            thresholds.extend(_hole_free_rings(seg.buffer(w.thickness_mm / 2.0 - 4.0, cap_style=2, join_style=2)))

    ceilings, skirtings, bath_walls, floor_panels, rugs = [], [], [], [], []
    blocker_u = unary_union(floor_blockers + op_blockers) if (floor_blockers or op_blockers) else Polygon()

    for r in scene.rooms:
        rpoly, rname = Polygon(r.polygon), r.name
        is_bath, is_flat2600 = any(k in rname for k in BATH_KEYS), any(k in rname for k in FLAT_2600_KEYS)
        is_corr, is_wet = any(k in rname for k in CORRIDOR_KEYS), any(k in rname for k in WET_KEYS)
        r_pocket = rpoly.intersection(pocket_union) if (not is_wet and not pocket_union.is_empty) else Polygon()

        if is_bath or is_flat2600 or is_corr:
            z_sof = (ceil_top - 350.0) if is_bath else ((ceil_top - 200.0) if is_flat2600 else (ceil_top - 320.0))
            inner = rpoly.buffer(-95.0 if is_bath else -16.0, join_style=2)
            sof_body, p_fields = _pocket_fields(r_pocket, (inner if not inner.is_empty else rpoly).difference(r_pocket), ceil_top)
            rec_rings = _hole_free_rings((rpoly.difference(inner) if not inner.is_empty else Polygon()).difference(r_pocket))
            bath_led = _hole_free_rings(rpoly.buffer(-30.0, join_style=2).difference(rpoly.buffer(-48.0, join_style=2))) if is_bath else []
            dl_ring = _largest_poly(sof_body.buffer(-min(480.0, math.sqrt(rpoly.area) * 0.25), join_style=2))
            dls = compute_room_downlights(rpoly, r.lighting) if r.lighting is not None else (_sample_downlights(dl_ring.exterior, 1200.0 if is_bath else 1400.0) if dl_ring is not None else [[round(rpoly.centroid.x, 1), round(rpoly.centroid.y, 1)]])
            ceilings.append({"room_id": r.id, "kind": "flat", "soffit_z_mm": z_sof, "ceil_top_mm": ceil_top, "soffit_rings": _hole_free_rings(sof_body), "recess_rings": rec_rings, "coffer_rings": rec_rings, "coffer_z_mm": z_sof + (60.0 if is_bath else 22.0), "cove_lip_rings": [], "led_rings": bath_led, "downlights_mm": dls if r.lighting else dls[:6], "linear_slot": None, **p_fields})
        else:
            talls = tall_by_room.get(r.id, [])
            z_sof = min(ceil_top - 200.0, max([h for _, h in talls], default=ceil_top - 320.0))
            tall_u = unary_union([p for p, _ in talls]) if talls else Polygon()
            avail = rpoly.difference(tall_u).difference(r_pocket)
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
                cc, cb = cof.centroid, cof.bounds
                along_y, max_span = (cb[3] - cb[1]) >= (cb[2] - cb[0]), max(cb[2] - cb[0], cb[3] - cb[1])
                slot_len = min(2800.0, max_span * 0.64) if any(k in rname for k in ("客", "餐", "主卧")) else 0.0
                cof_rings = _hole_free_rings(cof)
                ceilings.append({
                    "room_id": r.id, "kind": "coffer", "soffit_z_mm": z_sof, "ceil_top_mm": ceil_top,
                    "soffit_rings": _hole_free_rings(sof_body), "recess_rings": cof_rings, "coffer_rings": cof_rings, "coffer_z_mm": ceil_top - 80.0,
                    "eye1_rings": _hole_free_rings(sof_body.intersection(rpoly.difference(rpoly.buffer(-48.0, join_style=2)))),
                    "eye2_rings": _hole_free_rings(sof_body.intersection(rpoly.difference(rpoly.buffer(-22.0, join_style=2)))),
                    "cove_lip_rings": _hole_free_rings(cof.difference(cof.buffer(-92.0, quad_segs=10))),
                    "baffle_rings": _hole_free_rings(cof.buffer(-74.0, quad_segs=10).difference(cof.buffer(-92.0, quad_segs=10))),
                    "led_rings": _hole_free_rings(cof.buffer(-44.0, quad_segs=10).difference(cof.buffer(-66.0, quad_segs=10))),
                    "vault_mould_rings": _hole_free_rings(cof.buffer(-125.0, quad_segs=10).difference(cof.buffer(-142.0, quad_segs=10))),
                    "downlights_mm": dls if r.lighting else dls[:8],
                    "linear_slot": [round(cc.x, 1), round(cc.y, 1), round(slot_len, 1), 1 if along_y else 0] if slot_len >= 850.0 else None,
                    **p_fields,
                })
            else:
                sof_body, p_fields = _pocket_fields(r_pocket, rpoly.difference(r_pocket), ceil_top)
                dl_ring = _largest_poly(sof_body.buffer(-min(500.0, math.sqrt(rpoly.area) * 0.24), join_style=2))
                rp_c = sof_body.representative_point()
                dls = compute_room_downlights(rpoly, r.lighting) if r.lighting is not None else (_sample_downlights(dl_ring.exterior, 1450.0) if dl_ring is not None else [[round(rp_c.x, 1), round(rp_c.y, 1)]])
                ceilings.append({"room_id": r.id, "kind": "flat", "soffit_z_mm": z_sof, "ceil_top_mm": ceil_top, "soffit_rings": _hole_free_rings(sof_body), "recess_rings": [], "coffer_rings": [], "coffer_z_mm": z_sof, "cove_lip_rings": [], "downlights_mm": dls if r.lighting else dls[:6], "linear_slot": None, **p_fields})

        if is_bath:
            bw_band = rpoly.difference(rpoly.buffer(-4.0, join_style=2)).difference(unary_union(op_blockers) if op_blockers else Polygon())
            bath_walls.append({"room_id": r.id, "h_mm": ceil_top - 288.0, "rings": _hole_free_rings(bw_band)})
        if not is_wet:
            inset_ring = rpoly.buffer(-6.0, join_style=2)
            if isinstance(inset_ring, Polygon) and not inset_ring.is_empty:
                free_line = inset_ring.exterior.difference(blocker_u)
                segs = [free_line] if free_line.geom_type == "LineString" else [g for g in getattr(free_line, "geoms", []) if g.geom_type == "LineString"]
                for sg in segs:
                    if sg.length >= 120.0:
                        skirtings.extend({"room_id": r.id, "ring": rg} for rg in _hole_free_rings(sg.buffer(6.0, cap_style=2, join_style=2)))

        inner_fl = rpoly.buffer(-4.0, join_style=2)
        if r.tile is not None:
            tl_res = compute_room_tile_layout(inner_fl, r.tile)
            floor_panels.append({"room_id": r.id, "is_wet": is_wet, "tiles": tl_res["tiles"], "tile_stats": {k: v for k, v in tl_res.items() if k != "tiles"}})
        elif not is_wet:
            floor_panels.append({"room_id": r.id, "is_wet": False, "tiles": _hole_free_rings(inner_fl)})
        else:
            sx_t, sy_t, gap = 750.0, 1500.0, 2.0
            minx, miny, maxx, maxy = rpoly.bounds
            tiles: list[list[list[float]]] = []
            for gx in range(int(math.floor(minx / sx_t) * sx_t), int(maxx) + 1, int(sx_t)):
                for gy in range(int(math.floor(miny / sy_t) * sy_t), int(maxy) + 1, int(sy_t)):
                    cell = box(gx + gap, gy + gap, gx + sx_t - gap, gy + sy_t - gap).intersection(inner_fl)
                    if not cell.is_empty and cell.area > 900.0:
                        tiles.extend(_hole_free_rings(cell))
            floor_panels.append({"room_id": r.id, "is_wet": True, "tiles": tiles})

    imap = {it.id: it for it in scene.items}
    for rid_k, iid_k, hw_r, hd1, hd2, rad_r in (("living", "desk_living", 1950, 1450, 1450, 320), ("master", "bed_master", 1500, 1650, 950, 220)):
        if iid_k in imap and imap[iid_k].computed_transform:
            tf = imap[iid_k].computed_transform
            rug_p = box(tf.x_mm - hw_r, tf.y_mm - hd1, tf.x_mm + hw_r, tf.y_mm + hd2).buffer(-rad_r, quad_segs=9).buffer(rad_r, quad_segs=9)
            rugs.append({"id": rid_k, "outer": _hole_free_rings(rug_p), "inner": _hole_free_rings(rug_p.buffer(-150, quad_segs=8))})

    return {"ceilings": ceilings, "curtain_spans": curtain_spans, "skirtings": skirtings, "bath_walls": bath_walls, "floor_panels": floor_panels, "thresholds": thresholds, "rugs": rugs}
