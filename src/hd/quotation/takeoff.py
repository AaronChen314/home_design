"""Deterministic room-by-room hardscape and main-material quantity takeoff (keys 1..34)."""

from __future__ import annotations

from shapely.geometry import LineString, Polygon

from hd.blender.hardscape_prep import WET_KEYS, build_hardscape_data
from hd.quotation.mep_takeoff import emit_structured_mep_takeoff
from hd.quotation.models import RawTakeoffLine, RateEntry
from hd.quotation.rate_card_sh import load_shanghai_rate_card
from hd.schema import Opening, RoomPoly, SceneItem, Wall
from hd.spatial.geom import item_polygon, wall_polygon, wall_unit_vectors
from hd.spatial.solver import ResolvedScene, room_target_soffit_mm, solve_scene

_BATH_TOKENS = ("卫", "浴", "厕", "bath", "wc")
_WET_EXTRA = ("浴", "厕", "bath", "wc", "kitchen", "laundry", "balcony")
_LOOSE_CATS = {"sofa", "bed", "chair", "table", "desk"}


def _is_bath(name: str) -> bool:
    return any(k in name.lower() for k in _BATH_TOKENS)


def _is_wet(name: str) -> bool:
    return any(k in name for k in WET_KEYS) or any(k in name.lower() for k in _WET_EXTRA)


def _is_kitchen(name: str) -> bool:
    return "厨" in name or "kitchen" in name.lower()


def _room_specificity(name: str) -> int:
    low = name.lower()
    if _is_bath(name):
        return 5
    if _is_kitchen(name):
        return 4
    if any(k in low for k in ("洗", "宠", "衣帽", "书", "阳", "设备", "储", "laundry", "walkin", "study", "balcony")):
        return 3
    if "卧" in name or "bed" in low:
        return 2
    if any(k in low for k in ("客", "餐", "living", "dining")):
        return 1
    return 0 if any(k in low for k in ("走廊", "过道", "玄关", "门厅", "corridor", "foyer", "hall")) else 2


def _opening_boxes(op: Opening, wall: Wall) -> tuple[Polygon, Polygon]:
    _, ux, uy, _, _ = wall_unit_vectors(wall)
    ht, s0, s1 = wall.thickness_mm / 2.0, op.offset_mm, op.offset_mm + op.width_mm
    trim = min(60.0, op.width_mm * 0.2)
    full = LineString([(wall.start[0] + ux * s0, wall.start[1] + uy * s0), (wall.start[0] + ux * s1, wall.start[1] + uy * s1)])
    probe = LineString([(wall.start[0] + ux * (s0 + trim), wall.start[1] + uy * (s0 + trim)), (wall.start[0] + ux * (s1 - trim), wall.start[1] + uy * (s1 - trim))])
    return full.buffer(ht, cap_style=2, join_style=2), probe.buffer(ht, cap_style=2, join_style=2)


def _curtain_span_length_m(span: dict[str, object]) -> float:
    sheer_list = span.get("sheer_list")
    if not isinstance(sheer_list, list) or not sheer_list:
        return 0.0
    seg_mm = sum(LineString(pts).length for pts in sheer_list if isinstance(pts, list) and len(pts) >= 2)
    return (seg_mm / (0.68 if len(sheer_list) == 2 else 1.0)) / 1000.0


def _cove_led_length_m(ce: dict[str, object]) -> float:
    led = ce.get("led_rings")
    if isinstance(led, list) and led:
        return sum(Polygon(rg).area for rg in led if len(rg) >= 3) / 22000.0
    lip = ce.get("cove_lip_rings")
    if isinstance(lip, list) and lip:
        return sum(Polygon(rg).area for rg in lip if len(rg) >= 3) / 92000.0
    return 0.0


def _add(lines: list[RawTakeoffLine], card: dict[str, RateEntry], rid: str, rname: str, key: str, qty: float, formula: str, src: list[str]) -> None:
    if (q := round(float(qty), 2)) <= 0.001:
        return
    ent = card[key]
    lines.append(RawTakeoffLine(
        line_id=f"tk_{len(lines) + 1:03d}_{rid}_{key}", pillar=ent.pillar, room_id=rid, room_name=rname,
        rate_key=key, quantity=q, unit=ent.unit, formula=formula, source_ids=list(dict.fromkeys(src)),
    ))


def _wall_list_formula(label: str, walls: list[Wall]) -> tuple[float, str, list[str]]:
    terms = [(w.id, wall_unit_vectors(w)[0] / 1000.0, w.height_mm / 1000.0) for w in walls]
    area = round(sum(l_m * h_m for _, l_m, h_m in terms), 2)
    body = " + ".join(f"{wid}({l_m:.2f}m×{h_m:.2f}m)" for wid, l_m, h_m in terms[:4])
    tail = f" 等{len(terms)}处" if len(terms) > 4 else ""
    return area, f"{label}{len(terms)}处: {body}{tail} = {area:.2f}㎡", [w.id for w in walls]


def _emit_whole_house(lines: list[RawTakeoffLine], card: dict[str, RateEntry], scene: ResolvedScene, areas: dict[str, float]) -> None:
    wh_id, wh_name = "whole_house", "全屋公共与隐蔽工程"
    if scene.demolished_walls:
        _add(lines, card, wh_id, wh_name, "hs_wall_demo", *_wall_list_formula("拆除墙体", scene.demolished_walls))
    if scene.variant.new_walls:
        _add(lines, card, wh_id, wh_name, "hs_wall_new", *_wall_list_formula("新建隔墙", scene.variant.new_walls))
    tot, baths, kit_cnt = round(sum(areas.values()), 2), [r for r in scene.rooms if _is_bath(r.name)], sum(1 for r in scene.rooms if _is_kitchen(r.name))
    all_rids = [r.id for r in scene.rooms]
    used_mep = emit_structured_mep_takeoff(lines, card, scene, tot, all_rids)
    if not used_mep:
        _add(lines, card, wh_id, wh_name, "hs_mep_plumb_elec", tot, f"全屋套内净面积合计 {tot:.2f}㎡（含{len(baths)}卫{kit_cnt}厨水电回路改造）", all_rids)
    pipes = [o for o in scene.base_shell.fixed_obstacles if o.kind in {"pipe", "shaft"}]
    if pipes:
        _add(lines, card, wh_id, wh_name, "hs_pipe_wrap", len(pipes), f"实测排污立管/管井封包 {len(pipes)} 根（{', '.join(o.id for o in pipes)}）", [o.id for o in pipes])
    elif baths:
        _add(lines, card, wh_id, wh_name, "hs_pipe_wrap", len(baths), f"按卫生间数保底包立管: {len(baths)}卫 × 1根/卫 = {len(baths)}根", [r.id for r in baths])
    _add(lines, card, wh_id, wh_name, "hs_protection_clean", tot, f"全屋套内净面积成品保护与精细开荒保洁 {tot:.2f}㎡", all_rids)
    if not used_mep:
        liv_cnt = sum(1 for r in scene.rooms if any(k in r.name.lower() for k in ("客", "餐", "living", "dining")))
        wet_other = sum(1 for r in scene.rooms if _is_wet(r.name) and not _is_bath(r.name) and not _is_kitchen(r.name))
        dry_other, apps = len(scene.rooms) - liv_cnt - kit_cnt - len(baths) - wet_other, [it.id for it in scene.items if it.category == "appliance"]
        pts = liv_cnt * 12 + kit_cnt * 10 + (len(baths) + wet_other) * 5 + dry_other * 6 + len(apps)
        parts = [lbl for cnt, lbl in ((liv_cnt, f"客餐厅{liv_cnt}间×12"), (kit_cnt, f"厨房{kit_cnt}间×10"), (len(baths) + wet_other, f"卫浴湿区{len(baths) + wet_other}间×5"), (dry_other, f"干区房廊{dry_other}间×6"), (len(apps), f"独立电器{len(apps)}台×1")) if cnt > 0]
        _add(lines, card, wh_id, wh_name, "mm_switch_socket_pkg", pts, f"{' + '.join(parts)} = {pts}点位", all_rids + apps)


def _emit_fixtures(lines: list[RawTakeoffLine], card: dict[str, RateEntry], rid: str, rname: str, items: list[SceneItem]) -> None:
    is_kit = _is_kitchen(rname)
    showers = [it for it in items if it.category not in _LOOSE_CATS and (it.symbol in {"shower_3panel", "shower_l", "shower_arc"} or "淋浴" in it.name)]
    if showers:
        sh_m2 = round(sum((((it.size_mm[0] + it.size_mm[1]) if it.symbol in {"shower_l", "shower_arc"} else it.size_mm[0]) * it.size_mm[2]) / 1e6 for it in showers), 2)
        sids = [it.id for it in showers]
        sh_fml = " + ".join(f"{it.id}(({it.size_mm[0]/1000:.2f}+{it.size_mm[1]/1000:.2f})×{it.size_mm[2]/1000:.2f}m)" if it.symbol in {"shower_l", "shower_arc"} else f"{it.id}({it.size_mm[0]/1000:.2f}×{it.size_mm[2]/1000:.2f}m)" for it in showers) + f" = {sh_m2:.2f}㎡"
        _add(lines, card, rid, rname, "mm_shower_enclosure", sh_m2, sh_fml, sids)
        _add(lines, card, rid, rname, "mm_shower_rain_set", len(showers), f"恒温雨淋花洒柱套装 {len(showers)} 套", sids)
    sh_set = {it.id for it in showers}
    toilets = [it for it in items if it.category == "sanitary" and it.id not in sh_set and any(k in it.name.lower() for k in ("马桶", "坐便", "toilet", "wc"))]
    if toilets:
        tids = [it.id for it in toilets]
        _add(lines, card, rid, rname, "mm_toilet_unit", len(toilets), f"一体智能坐便器 {len(toilets)} 套（{', '.join(tids)}）", tids)
    wc_set = {it.id for it in toilets}
    vanities = [it for it in items if it.category == "sanitary" and it.id not in sh_set and it.id not in wc_set]
    if vanities:
        bcnt, vids = sum(2 if it.size_mm[0] >= 1650.0 else 1 for it in vanities), [it.id for it in vanities]
        _add(lines, card, rid, rname, "mm_basin_faucet_set", bcnt, f"台下盆及拉丝黄铜龙头组 {bcnt} 套（{', '.join(vids)}）", vids)
    sinks = [it for it in items if it.category not in _LOOSE_CATS and (it.symbol == "sink_cabinet" or ("水槽" in it.name and is_kit))]
    if sinks:
        sqty = 1.0 if is_kit else float(len(sinks))
        _add(lines, card, rid, rname, "mm_kitchen_sink_faucet", sqty, f"手工大单槽及抽拉龙头 {int(sqty)} 套（{', '.join(it.id for it in sinks)}）", [it.id for it in sinks])


def compute_hardscape_and_material_takeoff(scene: ResolvedScene) -> list[RawTakeoffLine]:
    """Compute geometry-traced room-by-room hardscape & main-material takeoff lines (keys 1..34)."""
    if any(it.computed_transform is None and not it.polygon_mm for it in scene.items):
        scene = solve_scene(scene)
    card, hs = load_shanghai_rate_card(), build_hardscape_data(scene)
    wmap = {w.id: w for w in scene.active_walls}
    rmap: dict[str, RoomPoly] = {r.id: r for r in scene.rooms}
    rpolys = {r.id: Polygon(r.polygon) for r in scene.rooms}
    rorder = {r.id: idx for idx, r in enumerate(scene.rooms)}
    areas = {r.id: round(rpolys[r.id].area / 1e6, 2) for r in scene.rooms}
    outer_ring = Polygon(scene.base_shell.outer_boundary).exterior
    bay_pads = [item_polygon(it) for it in scene.items if it.symbol == "sill" and min(it.size_mm[0], it.size_mm[1]) >= 300.0]

    facing_ops: dict[str, list[Opening]] = {r.id: [] for r in scene.rooms}
    primary_ops: dict[str, list[tuple[Opening, Polygon, bool]]] = {r.id: [] for r in scene.rooms}
    for op in scene.active_openings:
        wall = wmap.get(op.wall_id)
        if wall is None:
            raise ValueError(f"Opening '{op.id}' references unknown active wall_id '{op.wall_id}'")
        fbox, pbox = _opening_boxes(op, wall)
        adj = [r.id for r in scene.rooms if pbox.distance(rpolys[r.id]) <= 80.0]
        if not adj:
            wp = wall_polygon(wall)
            adj = [rid for rid in wall.room_ids if rid in rpolys] or [r.id for r in scene.rooms if wp.distance(rpolys[r.id]) <= 80.0]
        for rid in adj:
            facing_ops[rid].append(op)
        if adj:
            prim = max(adj, key=lambda rid: (_room_specificity(rmap[rid].name), -round(rpolys[rid].area, 1), -rorder[rid]))
            is_ext = op.kind == "door" and len(adj) == 1 and len(scene.rooms) > 1 and ("entry" in op.id.lower() or "入户" in op.id or pbox.distance(outer_ring) <= 80.0)
            primary_ops[prim].append((op, fbox, is_ext))

    ceil_map = {c["room_id"]: c for c in hs["ceilings"] if isinstance(c, dict)}  # type: ignore[index]
    tile_stats_map = {fp["room_id"]: fp["tile_stats"] for fp in hs["floor_panels"] if isinstance(fp, dict) and fp.get("tile_stats")}  # type: ignore[index]
    room_items: dict[str, list[SceneItem]] = {r.id: [] for r in scene.rooms}
    for it in scene.items:
        if it.room_id in room_items:
            room_items[it.room_id].append(it)

    lines: list[RawTakeoffLine] = []
    _emit_whole_house(lines, card, scene, areas)

    for room in scene.rooms:
        rid, rname, area_m2 = room.id, room.name, areas[room.id]
        perim_m = round(rpolys[rid].length / 1000.0, 2)
        soffit_m = round(room_target_soffit_mm(rname, rid, scene.base_shell) / 1000.0, 3)
        is_wet, is_bath, is_kit = _is_wet(rname), _is_bath(rname), _is_kitchen(rname)

        op_m2 = round(sum((o.width_mm / 1000.0) * min(o.height_mm / 1000.0, soffit_m) for o in facing_ops[rid]), 2)
        cab_occ, fw_m2, fp_m2, fw_ids, fp_ids = 0.0, 0.0, 0.0, [], []
        for it in room_items[rid]:
            if it.category in _LOOSE_CATS:
                continue
            wh_m2 = (it.size_mm[0] * it.size_mm[2]) / 1e6
            if it.symbol == "fireplace" or "壁炉" in it.name:
                fp_m2 += wh_m2
                fp_ids.append(it.id)
            elif it.symbol == "feature_wall" or "护墙" in it.name or "背景墙" in it.name:
                fw_m2 += wh_m2
                fw_ids.append(it.id)
            elif it.category in {"wardrobe", "cabinet"} and it.size_mm[2] >= 1800.0:
                cab_occ += wh_m2 * 0.85

        gross_w = round(perim_m * soffit_m, 2)
        min_w = round(gross_w * 0.15, 2)
        cap_occ = max(0.0, max(min_w, gross_w - op_m2) - min_w)
        occ_m2 = round(min(cab_occ + fw_m2 + fp_m2, cap_occ), 2)
        putty_w = round(max(min_w, gross_w - op_m2 - min(fw_m2 + fp_m2, cap_occ)), 2)
        net_w = round(max(min_w, gross_w - op_m2 - occ_m2), 2)

        if not is_wet:
            _add(lines, card, rid, rname, "hs_floor_leveling", area_m2, f"干区地面找平按净面积 {area_m2:.2f}㎡", [rid])
            pq_m2 = round(area_m2 * 1.08, 2)
            _add(lines, card, rid, rname, "mm_wood_parquet", pq_m2, f"净面积{area_m2:.2f}㎡ × 1.08损耗 = {pq_m2:.2f}㎡", [rid])
            sk_net = round(sum(Polygon(sk["ring"]).area / 12000.0 for sk in hs["skirtings"] if isinstance(sk, dict) and sk.get("room_id") == rid and len(sk.get("ring", [])) >= 3), 2)  # type: ignore[index]
            sk_m = round(sk_net * 1.12, 2)
            _add(lines, card, rid, rname, "mm_skirting", sk_m, f"周长扣除门洞及落地柜净长{sk_net:.2f}m × 1.12损耗 = {sk_m:.2f}m", [rid])
            putty_m2 = round(putty_w + area_m2, 2)
            _add(lines, card, rid, rname, "hs_wall_ceil_putty", putty_m2, f"满批基层墙面{putty_w:.2f}㎡(不扣柜背) + 顶面{area_m2:.2f}㎡ = {putty_m2:.2f}㎡", [rid])
            _add(lines, card, rid, rname, "hs_ceil_paint", area_m2, f"干区顶面防霉乳胶漆按净面积 {area_m2:.2f}㎡", [rid])
            _add(lines, card, rid, rname, "hs_wall_finish", net_w, f"墙周长{perim_m:.2f}m×高{soffit_m:.2f}m - 门窗{op_m2:.2f}㎡ - 柜体护墙遮挡{occ_m2:.2f}㎡ = {net_w:.2f}㎡", [rid])
        else:
            wp_m2 = round(area_m2 + perim_m * 0.35 + 1.8 * 2.4, 2) if is_bath else round(area_m2 + perim_m * 0.30, 2)
            wp_fml = f"地面{area_m2:.2f}㎡ + 周长{perim_m:.2f}m×0.35m翻边 + 淋浴高防水1.8m×2.4m = {wp_m2:.2f}㎡" if is_bath else f"地面{area_m2:.2f}㎡ + 周长{perim_m:.2f}m×0.30m防潮翻边 = {wp_m2:.2f}㎡"
            _add(lines, card, rid, rname, "hs_waterproof", wp_m2, wp_fml, [rid])
            _add(lines, card, rid, rname, "hs_tile_lay_floor", area_m2, f"湿区大板地砖薄贴按净面积 {area_m2:.2f}㎡", [rid])
            wt_m2 = net_w if (is_bath or is_kit) else round(net_w * 0.5, 2)
            wt_fml = f"墙周长{perim_m:.2f}m×高{soffit_m:.2f}m - 门窗{op_m2:.2f}㎡ - 柜体遮挡{occ_m2:.2f}㎡ = {wt_m2:.2f}㎡" if (is_bath or is_kit) else f"(净墙面{net_w:.2f}㎡) × 0.50半墙系数 = {wt_m2:.2f}㎡"
            _add(lines, card, rid, rname, "hs_tile_lay_wall", wt_m2, wt_fml, [rid])
            ts = tile_stats_map.get(rid)
            if isinstance(ts, dict):
                fl_m2 = max(area_m2, float(ts["tile_area_m2"]))
                slab_m2 = round(fl_m2 + wt_m2 * 1.10, 2)
                slab_fml = f"实排地砖({ts['whole_tiles']}整+{ts['cut_tiles']}切={fl_m2:.2f}㎡) + 墙砖{wt_m2:.2f}㎡×1.10 = {slab_m2:.2f}㎡"
            else:
                slab_m2 = round((area_m2 + wt_m2) * 1.10, 2)
                slab_fml = f"(地砖{area_m2:.2f}㎡ + 墙砖{wt_m2:.2f}㎡) × 1.10损耗 = {slab_m2:.2f}㎡"
            _add(lines, card, rid, rname, "mm_wet_slab_tile", slab_m2, slab_fml, [rid])

        if fp_ids:
            _add(lines, card, rid, rname, "mm_fireplace_stone", len(fp_ids), f"天然奢石壁炉专项造型 {len(fp_ids)} 套（{', '.join(fp_ids)}）", fp_ids)
        if fw_ids:
            _add(lines, card, rid, rname, "mm_fluted_wall_panel", round(fw_m2, 2), f"真木格栅护墙背景板立面展开 {round(fw_m2, 2):.2f}㎡（{', '.join(fw_ids)}）", fw_ids)
        int_doors = [o for o, _, is_ext in primary_ops[rid] if o.kind == "door" and not is_ext]
        if int_doors:
            _add(lines, card, rid, rname, "mm_interior_door", len(int_doors), f"静音室内木门 {len(int_doors)} 樘（{', '.join(o.id for o in int_doors)}）", [o.id for o in int_doors])
        sl_doors = [o for o, _, _ in primary_ops[rid] if o.kind == "sliding_door"]
        if sl_doors:
            sl_m2 = round(sum((o.width_mm * o.height_mm) / 1e6 for o in sl_doors), 2)
            _add(lines, card, rid, rname, "mm_sliding_glass_door", sl_m2, " + ".join(f"{o.id}({o.width_mm/1000:.2f}×{o.height_mm/1000:.2f}m)" for o in sl_doors) + f" = {sl_m2:.2f}㎡", [o.id for o in sl_doors])
        th_ops = [o for o, _, is_ext in primary_ops[rid] if o.kind in {"door", "sliding_door", "arch"} and not (is_ext and "sub" in o.id.lower())]
        if th_ops:
            _add(lines, card, rid, rname, "mm_threshold_stone", len(th_ops), f"门洞过门石 {len(th_ops)} 樘（{', '.join(o.id for o in th_ops)}）", [o.id for o in th_ops])
        if not is_bath:
            sills = [o for o, fbox, _ in primary_ops[rid] if o.kind == "window" and 0.0 < o.sill_mm <= 1100.0 and not any(bp.distance(fbox) <= 220.0 for bp in bay_pads)]
            if sills:
                sm = round(sum(o.width_mm / 1000.0 for o in sills), 2)
                _add(lines, card, rid, rname, "mm_window_sill_stone", sm, f"天然石材窗台板{len(sills)}段合计 = {sm:.2f}m", [o.id for o in sills])

        ce = ceil_map.get(rid)
        if ce is not None:
            if is_wet:
                _add(lines, card, rid, rname, "hs_ceil_wet_flat", area_m2, f"厨卫湿区防潮平顶按净面积 {area_m2:.2f}㎡", [rid])
            else:
                sa = sum(Polygon(rg).area for rg in ce.get("soffit_rings", []) if len(rg) >= 3) / 1e6
                ra = sum(Polygon(rg).area for rg in ce.get("recess_rings", []) if len(rg) >= 3) / 1e6
                cm2 = round((sa + ra) if (sa + ra) > 0.1 else area_m2, 2)
                cfml = f"叠级边带{sa:.2f}㎡ + 藻井池顶{ra:.2f}㎡ = {cm2:.2f}㎡" if ce.get("kind") == "coffer" and ra > 0.1 else f"轻钢龙骨石膏板平顶按净面积 {cm2:.2f}㎡"
                _add(lines, card, rid, rname, "hs_ceil_gypsum_coffer", cm2, cfml, [rid])
            cove_m = round(_cove_led_length_m(ce), 2)
            if cove_m > 0.001:
                _add(lines, card, rid, rname, "hs_ceil_cove_trough", cove_m, f"藻井叠级回光灯槽周长 {cove_m:.2f}m", [rid])
                _add(lines, card, rid, rname, "mm_cove_led_strip", cove_m, f"藻井暗藏24V漫反射COB灯带 {cove_m:.2f}m", [rid])
            dls = ce.get("downlights_mm")
            if isinstance(dls, list) and dls:
                _add(lines, card, rid, rname, "mm_downlight_cob", len(dls), f"天花防眩COB射灯排布 {len(dls)} 盏", [rid])
            slot = ce.get("linear_slot")
            if isinstance(slot, list) and len(slot) >= 3:
                sm = round(float(slot[2]) / 1000.0, 2)
                _add(lines, card, rid, rname, "mm_ac_linear_diffuser", sm, f"中央空调加长极窄线性风口 {sm:.2f}m", [rid])

        curt_m = round(sum(_curtain_span_length_m(sp) for sp in hs["curtain_spans"] if isinstance(sp, dict) and sp.get("room_id") == rid), 2)  # type: ignore[index]
        if curt_m > 0.001:
            _add(lines, card, rid, rname, "hs_curtain_box", curt_m, f"隐形双轨窗帘盒总长 {curt_m:.2f}m", [rid])

        _emit_fixtures(lines, card, rid, rname, room_items[rid])

    return lines
