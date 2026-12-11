"""Apply decoupled QuoteProfile scope switches, craft factors, and millwork pricing paradigms."""

from __future__ import annotations

import math

from shapely.geometry import Point, Polygon
from shapely.ops import unary_union

from hd.quotation.models import CabinetAddonTakeoff, CabinetUnitTakeoff, RateEntry, RawTakeoffLine, TierPriceTriplet
from hd.quotation.profile import QuoteProfile
from hd.quotation.takeoff import _is_bath, _is_kitchen, _is_wet, _opening_boxes, _room_specificity
from hd.schema import Opening, SceneItem
from hd.spatial.geom import item_polygon, wall_polygon
from hd.spatial.solver import ResolvedScene, room_target_soffit_mm


def _mk_line(lid: str, card: dict[str, RateEntry], rid: str, rname: str, key: str, qty: float, fml: str, src: list[str], title: str | None = None) -> RawTakeoffLine:
    ent = card[key]
    return RawTakeoffLine(line_id=lid, pillar=ent.pillar, room_id=rid, room_name=rname, rate_key=key, custom_title=title, quantity=round(float(qty), 2), unit=ent.unit, formula=fml, source_ids=src)


def _window_assemblies(scene: ResolvedScene) -> list[tuple[str, str, list[Opening], float, float, bool]]:
    """Cluster adjacent multi-chord window segments in the same room into physical window assemblies."""
    wmap, rmap = {w.id: w for w in scene.active_walls}, {r.id: r for r in scene.rooms}
    rpolys, outer = {r.id: Polygon(r.polygon) for r in scene.rooms}, Polygon(scene.base_shell.outer_boundary).exterior
    by_room: dict[str, list[tuple[Opening, Polygon, bool]]] = {r.id: [] for r in scene.rooms}
    for op in scene.active_openings:
        if op.kind not in {"window", "sliding_door"} or op.wall_id not in wmap:
            continue
        fbox, pbox = _opening_boxes(op, wmap[op.wall_id])
        adj = [r.id for r in scene.rooms if pbox.distance(rpolys[r.id]) <= 80.0]
        if not adj:
            wp = wall_polygon(wmap[op.wall_id])
            adj = [rid for rid in wmap[op.wall_id].room_ids if rid in rpolys] or [r.id for r in scene.rooms if wp.distance(rpolys[r.id]) <= 80.0]
        if not adj:
            continue
        is_ext = op.kind == "window" or (len(adj) == 1 and pbox.distance(outer) <= 120.0)
        by_room[max(adj, key=lambda rid: (_room_specificity(rmap[rid].name), -round(rpolys[rid].area, 1)))].append((op, fbox, is_ext))

    out: list[tuple[str, str, list[Opening], float, float, bool]] = []
    for rid, items in by_room.items():
        clusters: list[list[tuple[Opening, Polygon, bool]]] = []
        for entry in items:
            placed = False
            for cl in clusters:
                if entry[0].kind == cl[0][0].kind and any(entry[1].distance(other[1]) <= 360.0 for other in cl):
                    cl.append(entry)
                    placed = True
                    break
            if not placed:
                clusters.append([entry])
        for cl in clusters:
            ops = [e[0] for e in cl]
            w_m = round(sum(o.width_mm for o in ops) / 1000.0, 3)
            h_m = round(max(o.height_mm for o in ops) / 1000.0, 3)
            out.append((rid, rmap[rid].name, ops, w_m, h_m, any(e[2] for e in cl)))
    return out


def _exposed_side_count(it: SceneItem | None, wall_u: object, room_cab_polys: list[tuple[str, Polygon]]) -> int:
    """Count exposed left/right cabinet end panels (0..2) via 2D probes against walls and adjacent cabinets."""
    if it is None or it.computed_transform is None or it.size_mm[2] < 750.0:
        return 0
    tr, hw = it.computed_transform, it.size_mm[0] / 2.0 + 75.0
    ux, uy = math.cos(math.radians(tr.rot_deg)), math.sin(math.radians(tr.rot_deg))
    others = [p for oid, p in room_cab_polys if oid != it.id]
    exposed = 0
    for sgn in (-1.0, 1.0):
        probe = Point(tr.x_mm + sgn * ux * hw, tr.y_mm + sgn * uy * hw).buffer(55.0)
        if not probe.intersects(wall_u) and not any(probe.intersects(op) for op in others):  # type: ignore[arg-type]
            exposed += 1
    return exposed


def _emit_archway_and_window_casings(scene: ResolvedScene, card: dict[str, RateEntry], prof: QuoteProfile, asms: list[tuple[str, str, list[Opening], float, float, bool]], wall_u: object) -> list[RawTakeoffLine]:
    extra: list[RawTakeoffLine] = []
    cf = prof.craft_factors
    wmap = {w.id: w for w in scene.active_walls}
    rpolys = {r.id: Polygon(r.polygon) for r in scene.rooms}
    outer = Polygon(scene.base_shell.outer_boundary).exterior

    if cf.include_archway_casings:
        entry_ops = [op for op in scene.active_openings if op.kind == "door" and op.wall_id in wmap and ("entry" in op.id.lower() or "入户" in op.id or _opening_boxes(op, wmap[op.wall_id])[1].distance(outer) <= 80.0)]
        if entry_ops:
            ew, eh = sum(o.width_mm for o in entry_ops) / 1000.0, max(o.height_mm for o in entry_ops) / 1000.0
            em = round((2.0 * eh + ew) * 1.10, 2)
            extra.append(_mk_line("pf_arch_entry", card, "whole_house", "全屋公共与隐蔽工程", "mm_archway_casing", em, f"入户门单面木套 (2×{eh:.2f}+{ew:.2f})×1.10 = {em:.2f}m", [o.id for o in entry_ops], "入户门室内侧单面实木复合门套"))
        for op in scene.active_openings:
            if op.kind == "arch":
                aw, ah = op.width_mm / 1000.0, op.height_mm / 1000.0
                am = round((2.0 * ah + aw) * 1.15, 2)
                extra.append(_mk_line(f"pf_arch_{op.id}", card, "whole_house", "全屋公共与隐蔽工程", "mm_archway_casing", am, f"垭口{op.id}双面木套 (2×{ah:.2f}+{aw:.2f})×1.15 = {am:.2f}m", [op.id]))
        door_pairs: set[tuple[str, str]] = set()
        for op in scene.active_openings:
            if op.wall_id in wmap:
                adj = sorted([r.id for r in scene.rooms if _opening_boxes(op, wmap[op.wall_id])[1].distance(rpolys[r.id]) <= 100.0])
                if len(adj) >= 2:
                    door_pairs.add((adj[0], adj[1]))
        util_tokens = ("设备", "gear", "储", "storage", "洗", "laundry", "宠", "pet", "衣帽", "walkin")
        for i, r1 in enumerate(scene.rooms):
            for r2 in scene.rooms[i + 1:]:
                if tuple(sorted((r1.id, r2.id))) in door_pairs:
                    continue
                n1, n2 = r1.name.lower(), r2.name.lower()
                if (any(k in n1 for k in util_tokens) and any(k in n2 for k in util_tokens)) or any(k in n1 + n2 for k in ("衣帽", "walkin")):
                    continue
                portal = rpolys[r1.id].buffer(140.0).intersection(rpolys[r2.id].buffer(140.0)).difference(wall_u)  # type: ignore[arg-type]
                if portal.area >= 120_000.0:
                    b = portal.bounds
                    span_m = round(min(5.8, max(0.85, max(b[2] - b[0], b[3] - b[1]) / 1000.0)), 2)
                    h_m = round(min(2.45, room_target_soffit_mm(r1.name, r1.id, scene.base_shell) / 1000.0), 2)
                    pm = round((2.0 * h_m + span_m) * 1.10, 2)
                    extra.append(_mk_line(f"pf_portal_{r1.id}_{r2.id}", card, r1.id, r1.name, "mm_archway_casing", pm, f"{r1.name}↔{r2.name}无门双面垭口套 (2×{h_m:.2f}+{span_m:.2f})×1.10 = {pm:.2f}m", [r1.id, r2.id]))

    if cf.include_window_casings:
        for idx, (rid, rname, ops, w_m, h_m, is_ext) in enumerate(asms, start=1):
            if is_ext and any(o.kind == "window" for o in ops) and any(k in rname.lower() for k in ("客", "餐", "living", "dining")):
                wm = round((2.0 * h_m + w_m) * 1.10, 2)
                extra.append(_mk_line(f"pf_wincase_{idx}_{rid}", card, rid, rname, "mm_window_casing", wm, f"{rname}公区木窗套 (2×{h_m:.2f}+{w_m:.2f})×1.10 = {wm:.2f}m", [o.id for o in ops]))
    return extra


def apply_profile_to_takeoff(
    scene: ResolvedScene, hs_lines: list[RawTakeoffLine], cab_units: list[CabinetUnitTakeoff],
    mw_lines: list[RawTakeoffLine], card: dict[str, RateEntry], prof: QuoteProfile,
) -> tuple[list[RawTakeoffLine], list[CabinetUnitTakeoff], list[RawTakeoffLine], dict[str, list[str]]]:
    """Transform raw hardscape/material/millwork takeoffs according to a decoupled QuoteProfile."""
    cf, sw, mp = prof.craft_factors, prof.scope_switches, prof.millwork_pricing
    rmap = {r.id: r for r in scene.rooms}
    rpolys = {r.id: Polygon(r.polygon) for r in scene.rooms}
    wmap = {w.id: w for w in scene.active_walls}
    outer = Polygon(scene.base_shell.outer_boundary).exterior
    asms = _window_assemblies(scene)
    sill_asm_cnt: dict[str, int] = {}
    for rid, _, ops, _, _, _ in asms:
        if any(o.kind == "window" and 0.0 < o.sill_mm <= 1100.0 for o in ops):
            sill_asm_cnt[rid] = sill_asm_cnt.get(rid, 0) + 1

    wet_or_ext_ops: set[str] = set()
    for op in scene.active_openings:
        if op.wall_id not in wmap:
            continue
        _, pbox = _opening_boxes(op, wmap[op.wall_id])
        adj = [r.id for r in scene.rooms if pbox.distance(rpolys[r.id]) <= 90.0]
        if any(_is_wet(rmap[rid].name) for rid in adj) or (len(adj) == 1 and pbox.distance(outer) <= 90.0):
            wet_or_ext_ops.add(op.id)

    new_hs: list[RawTakeoffLine] = []
    cove_by_room: dict[str, float] = {}
    for ln in hs_lines:
        cp = ln.model_copy(deep=True)
        if cp.rate_key == "hs_ceil_cove_trough":
            cove_by_room[cp.room_id] = cp.quantity
        if cp.rate_key == "mm_wood_parquet" and abs(cf.wood_floor_waste_factor - 1.08) > 1e-4:
            cp.quantity = round((cp.quantity / 1.08) * cf.wood_floor_waste_factor, 2)
        elif cp.rate_key == "mm_skirting" and abs(cf.skirting_waste_factor - 1.12) > 1e-4:
            cp.quantity = round((cp.quantity / 1.12) * cf.skirting_waste_factor, 2)
        elif cp.rate_key == "mm_window_sill_stone" and cf.sill_ear_mm > 0.0:
            ears = round(sill_asm_cnt.get(cp.room_id, 1) * (2.0 * cf.sill_ear_mm / 1000.0), 2)
            cp.quantity = round(cp.quantity + ears, 2)
            cp.formula = f"{cp.formula} + 两侧挂耳{ears:.2f}m = {cp.quantity:.2f}m"
        elif cp.rate_key == "mm_threshold_stone" and cf.threshold_mode == "wet_and_entry_only":
            kept = [oid for oid in cp.source_ids if oid in wet_or_ext_ops]
            if not kept:
                continue
            cp.quantity, cp.source_ids = float(len(kept)), kept
            cp.formula = f"干区地板通铺免门槛，仅计湿区/入户过门石 {len(kept)} 樘（{', '.join(kept)}）"
        elif cp.rate_key == "hs_wall_finish" and cf.dry_wall_feature_finish_ratio < 0.999:
            ratio = cf.dry_wall_feature_finish_ratio
            feat_q = round(cp.quantity * ratio, 2)
            base_q = round(cp.quantity - feat_q, 2)
            if base_q > 0.05:
                new_hs.append(_mk_line(f"{cp.line_id}_latex", card, cp.room_id, cp.room_name, "hs_wall_latex_base", base_q, f"净墙面{cp.quantity:.2f}㎡ × {(1.0-ratio)*100:.0f}%大面基础乳胶漆 = {base_q:.2f}㎡", cp.source_ids))
            if feat_q <= 0.05:
                continue
            cp.quantity = feat_q
            cp.formula = f"净墙面局部肌理艺术漆 ({ratio*100:.0f}%配比) = {feat_q:.2f}㎡"
        new_hs.append(cp)

    net_area = round(sum(rpolys[r.id].area / 1e6 for r in scene.rooms), 2)
    all_rids = [r.id for r in scene.rooms]
    if sw.house_condition == "second_hand_renovation":
        new_hs.append(_mk_line("pf_gut_demo", card, "whole_house", "全屋公共与隐蔽工程", "hs_gut_demolition", net_area, f"二手房/旧装整屋拆除清运按套内净面积 {net_area:.2f}㎡", all_rids))
    if sw.exterior_window_mode in {"partial", "full_replace"}:
        ext_asms = [a for a in asms if a[5]]
        full_m2 = round(sum(max(1.5, a[3] * a[4]) for a in ext_asms), 2)
        factor = 1.0 if sw.exterior_window_mode == "full_replace" else 0.5
        wm2 = round(full_m2 * factor, 2)
        if wm2 > 0.1:
            new_hs.append(_mk_line("pf_ext_win", card, "whole_house", "全屋公共与隐蔽工程", "mm_exterior_window", wm2, f"外窗洞口{len(ext_asms)}樘(单樘最低1.5㎡)合计{full_m2:.2f}㎡ × {factor:.2f} = {wm2:.2f}㎡", [o.id for a in ext_asms for o in a[2]]))
    if sw.include_mep_equipment:
        new_hs.append(_mk_line("pf_mep_equip", card, "whole_house", "全屋公共与隐蔽工程", "mm_hvac_water_smart_pkg", net_area, f"中央空调+地暖热源+全屋净水+智能窗帘按套内 {net_area:.2f}㎡", all_rids))

    wall_u = unary_union([wall_polygon(w).buffer(25.0) for w in scene.active_walls]) if scene.active_walls else Polygon()
    new_hs.extend(_emit_archway_and_window_casings(scene, card, prof, asms, wall_u))
    if cf.include_door_overheight:
        for ln in [x for x in new_hs if x.rate_key == "mm_interior_door"]:
            if room_target_soffit_mm(ln.room_name, ln.room_id, scene.base_shell) >= cf.door_overheight_threshold_mm + 180.0:
                new_hs.append(_mk_line(f"pf_overh_{ln.room_id}", card, ln.room_id, ln.room_name, "mm_door_overheight", ln.quantity, f"{ln.room_name}超高门防变形工艺 {int(ln.quantity)} 樘", ln.source_ids))
    if cf.include_gypsum_moulding:
        tall_w: dict[str, float] = {}
        for cu in cab_units:
            if cu.height_mm >= 2100.0 and cu.item_id not in set(mp.reclassify_as_wall_panel_ids):
                tall_w[cu.room_id] = tall_w.get(cu.room_id, 0.0) + cu.width_mm / 1000.0
        for r in scene.rooms:
            if not _is_bath(r.name) and not any(k in r.name.lower() for k in ("洗", "宠", "设备", "阳", "衣帽", "walkin")):
                crown = max(0.0, rpolys[r.id].length / 1000.0 - tall_w.get(r.id, 0.0))
                pm = round(crown + cove_by_room.get(r.id, 0.0), 2)
                if pm > 0.1:
                    new_hs.append(_mk_line(f"pf_gyp_{r.id}", card, r.id, r.name, "mm_gypsum_moulding", pm, f"露明顶角{crown:.2f}m(扣通顶柜{tall_w.get(r.id,0.0):.2f}m) + 灯带线{cove_by_room.get(r.id, 0.0):.2f}m = {pm:.2f}m", [r.id]))
    if cf.include_floor_drains:
        baths = [r for r in scene.rooms if _is_bath(r.name)]
        aux_wet = [r for r in scene.rooms if _is_wet(r.name) and not _is_bath(r.name) and not _is_kitchen(r.name) and not any(k in r.name.lower() for k in ("设备", "gear", "储", "storage"))]
        drains = len(baths) * 2 + len(aux_wet)
        if drains > 0:
            new_hs.append(_mk_line("pf_drains", card, "whole_house", "全屋公共与隐蔽工程", "mm_floor_drain", float(drains), f"卫生间{len(baths)}间×2 + 排水湿区{len(aux_wet)}间×1 = {drains}个", [r.id for r in baths + aux_wet]))
    if cf.include_concealed_valve_install:
        v_cnt = sum(ln.quantity for ln in new_hs if ln.rate_key in {"mm_basin_faucet_set", "mm_shower_rain_set"})
        if v_cnt > 0:
            new_hs.append(_mk_line("pf_valves", card, "whole_house", "全屋公共与隐蔽工程", "hs_concealed_valve_install", v_cnt, f"入墙龙头及花洒暗装阀芯预埋 {int(v_cnt)} 套", ["whole_house"]))

    reclass_set, no_stone_set = set(mp.reclassify_as_wall_panel_ids), set(mp.suppress_stone_top_ids)
    out_cabs: list[CabinetUnitTakeoff] = []
    out_mw: list[RawTakeoffLine] = []
    item_map = {it.id: it for it in scene.items}
    cab_polys_by_room: dict[str, list[tuple[str, Polygon]]] = {}
    for cu in cab_units:
        if cu.item_id not in reclass_set and cu.item_id in item_map and item_map[cu.item_id].computed_transform is not None:
            cab_polys_by_room.setdefault(cu.room_id, []).append((cu.item_id, item_polygon(item_map[cu.item_id])))
    for cu in cab_units:
        if cu.item_id in reclass_set:
            h_eff = min(cu.height_mm, mp.cabinet_ceiling_cap_mm) if mp.cabinet_ceiling_cap_mm else cu.height_mm
            pm2 = round((cu.width_mm * h_eff) / 1e6, 2)
            new_hs.append(_mk_line(f"pf_wp_{cu.item_id}", card, cu.room_id, cu.room_name, "mm_fluted_wall_panel", pm2, f"{cu.name}重分类为造型木饰面 {cu.width_mm/1000:.2f}×{h_eff/1000:.2f}m = {pm2:.2f}㎡", [cu.item_id], f"{cu.name} · 实木复合造型护墙木饰面"))
            continue
        cp_cu = cu.model_copy(deep=True)
        if cp_cu.item_id in no_stone_set:
            cp_cu.addons = [a for a in cp_cu.addons if a.rate_key != "mw_add_luxury_stone_top"]
        if mp.cabinet_ceiling_cap_mm and cp_cu.projection_kind == "vertical_wh" and cp_cu.height_mm > mp.cabinet_ceiling_cap_mm:
            cp_cu.height_mm = mp.cabinet_ceiling_cap_mm
            if cp_cu.base_rate_key not in {"mw_base_study_desk", "mw_base_vanity_cabinet"}:
                cp_cu.projection_area_m2 = round((cp_cu.width_mm * cp_cu.height_mm) / 1e6, 2)
                cp_cu.projection_formula = f"{cp_cu.width_mm/1000:.2f}m × {cp_cu.height_mm/1000:.2f}m = {cp_cu.projection_area_m2:.2f}㎡"
        if mp.paradigm == "unfolded_carcass_plus_door":
            it_obj = item_map.get(cp_cu.item_id)
            has_niche = bool(it_obj and it_obj.lod200 and (it_obj.lod200.front_style == "middle_open" or any(b.kind == "open_niche" for b in (it_obj.lod200.bays or ()))))
            w_m, d_m, h_m = cp_cu.width_mm / 1000.0, cp_cu.depth_mm / 1000.0, cp_cu.height_mm / 1000.0
            if _is_kitchen(cp_cu.room_name):
                if cp_cu.base_rate_key == "mw_base_wall_upper":
                    cp_cu.base_rate_key, cp_cu.projection_area_m2, cp_cu.projection_formula = "mw_kitchen_upper_lin", round(w_m, 2), f"吊柜延米 L = {w_m:.2f}m"
                elif cp_cu.height_mm >= 1800.0 and has_niche:
                    cp_cu.base_rate_key, cp_cu.projection_area_m2, cp_cu.projection_formula = "mw_kitchen_lower_lin", round(w_m, 2), f"地柜延米 L = {w_m:.2f}m"
                    cp_cu.addons.insert(0, CabinetAddonTakeoff(rate_key="mw_kitchen_upper_lin", label="配套上翻/平开吊柜延米", quantity=round(w_m, 2), unit="m", formula=f"上部吊柜延米 L = {w_m:.2f}m"))
                elif cp_cu.height_mm >= 1800.0:
                    cp_cu.base_rate_key, cp_cu.projection_area_m2, cp_cu.projection_formula = "mw_kitchen_tall_lin", round(w_m, 2), f"电器/储物高柜延米 L = {w_m:.2f}m"
                else:
                    cp_cu.base_rate_key, cp_cu.projection_area_m2, cp_cu.projection_formula = "mw_kitchen_lower_lin", round(w_m, 2), f"地柜延米 L = {w_m:.2f}m"
            elif not _is_bath(cp_cu.room_name) and cp_cu.base_rate_key != "mw_base_study_desk":
                proj = round((w_m * d_m) if cp_cu.projection_kind == "horizontal_wd" else (w_m * h_m), 2)
                d_scale = 0.80 if cp_cu.depth_mm <= 380.0 else 1.0
                uf_m2 = round(proj * mp.carcass_unfold_factor * d_scale * (0.88 if has_niche else 1.0), 2)
                fstyle = it_obj.lod200.front_style if (it_obj and it_obj.lod200) else "solid_doors"
                door_cov = 0.56 if fstyle in {"open_shelf", "curio_grid"} else (0.72 if has_niche else 1.0)
                door_m2 = round(proj * door_cov, 2)
                exp_sides = _exposed_side_count(it_obj, wall_u, cab_polys_by_room.get(cp_cu.room_id, []))
                exp_m2 = round(exp_sides * h_m * d_m, 2)
                cp_cu.base_rate_key, cp_cu.unfolded_est_m2 = "mw_carcass_unfolded", uf_m2
                cp_cu.projection_area_m2, cp_cu.projection_formula = uf_m2, f"投影{proj:.2f}㎡ × 展开系数 = {uf_m2:.2f}㎡"
                exp_ad = [CabinetAddonTakeoff(rate_key="mw_exposed_panel", label="同色混油见光侧板及收口", quantity=exp_m2, unit="㎡", formula=f"露明见光面{exp_sides}侧×{h_m:.2f}×{d_m:.2f}m = {exp_m2:.2f}㎡")] if exp_m2 > 0.05 else []
                cp_cu.addons = [CabinetAddonTakeoff(rate_key="mw_door_projection", label="实木复合混油柜门投影", quantity=door_m2, unit="㎡", formula=f"门板投影 {door_m2:.2f}㎡"), *exp_ad, *cp_cu.addons]
        out_cabs.append(cp_cu)
        out_mw.append(_mk_line(f"mw_{cp_cu.item_id}_base", card, cp_cu.room_id, cp_cu.room_name, cp_cu.base_rate_key, cp_cu.projection_area_m2, cp_cu.projection_formula, [cp_cu.item_id], f"{cp_cu.name} · {card[cp_cu.base_rate_key].title}"))
        for idx_a, ad in enumerate(cp_cu.addons, start=1):
            out_mw.append(_mk_line(f"mw_{cp_cu.item_id}_add_{idx_a}_{ad.rate_key}", card, cp_cu.room_id, cp_cu.room_name, ad.rate_key, ad.quantity, ad.formula, [cp_cu.item_id], f"{cp_cu.name} · {ad.label}"))

    notes = {
        "included": [
            f"房屋条件: {'二手旧房整屋拆旧翻新' if sw.house_condition == 'second_hand_renovation' else '毛坯新房局部拆砌'}",
            f"木作计价体系: {'展开柜体 + 混油投影门板分离 + 厨卫延米' if mp.paradigm == 'unfolded_carcass_plus_door' else '门店投影套餐基价 + 五金灯光石材增项'}",
            f"系统外窗: {'包含全屋断桥系统窗更换' if sw.exterior_window_mode == 'full_replace' else ('包含局部外窗更换(50%)' if sw.exterior_window_mode == 'partial' else '不含外窗更换')}",
            f"暖通净水智能设备: {'已纳入设备预估包' if sw.include_mep_equipment else '不含主机设备（仅含水电风口基层配合）'}",
        ],
        "excluded": [
            *([] if sw.exterior_window_mode != "exclude" else ["未含断桥系统外窗更换（若二手翻新换窗建议另预留 8%~15% 预算）"]),
            *([] if sw.include_mep_equipment else ["未含中央空调主机、地暖锅炉、全屋净水增压与全屋智能设备（建议另预留 12万~16万元）"]),
            "未含可移动软装家具（沙发/床/餐桌椅）、独立大家电（冰箱/洗烘/蒸烤/电视）及装饰主灯艺术品",
        ],
    }
    return new_hs, out_cabs, out_mw, notes


def apply_discount_to_rate_card(card: dict[str, RateEntry], discount_factor: float) -> dict[str, RateEntry]:
    """Apply commercial channel discount to main_material and millwork product rates when < 1.0."""
    if abs(discount_factor - 1.0) < 1e-4:
        return card
    return {
        k: ent if ent.pillar == "hardscape" else ent.model_copy(update={"tiers": {t: TierPriceTriplet(labor=tr.labor, aux=tr.aux, main=round(tr.main * discount_factor, 2)) for t, tr in ent.tiers.items()}})
        for k, ent in card.items()
    }
