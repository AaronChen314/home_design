"""Pure Blender (`bpy`) precision millwork: 2mm craft reveals, beveled doors, flutes & recessed sinks (stdlib only)."""

from __future__ import annotations

import math

import bpy_bevel  # type: ignore[import-not-found]
from bpy_bespoke import build_dual_oven_stack, build_tatami_suite_3d, build_wall_cabinet_3d, build_water_bar_tall  # type: ignore[import-not-found]
from bpy_bevel import bevel_mesh_object  # type: ignore[import-not-found]

DOOR_GAP_M = 0.002


def set_no_shadow(obj) -> None:
    if obj is not None and hasattr(obj, "visible_shadow"): obj.visible_shadow = False


def build_undermount_counter(part, cyl, tag: str, w: float, d: float, z_top: float, top_t: float, cut_x: float, cut_y: float, cut_w: float, cut_d: float, mk_stone: str, *, skip_slab: bool = False) -> None:
    """Build monolithic seamless beveled stone countertop with rectangular hole + 175mm recessed ceramic basin."""
    zc, x0, x1, y0, y1 = z_top - top_t / 2.0, -w / 2.0, w / 2.0, -d / 2.0, d / 2.0
    cx0, cx1 = max(x0 + 0.05, cut_x - cut_w / 2.0), min(x1 - 0.05, cut_x + cut_w / 2.0)
    cy0, cy1 = max(y0 + 0.06, cut_y - cut_d / 2.0), min(y1 - 0.05, cut_y + cut_d / 2.0)
    if not skip_slab:
        cut_fn, ox = getattr(part, "cutout_slab", None), 0.0
        if cut_fn is None and getattr(part, "__closure__", None):
            fmap = dict(zip(part.__code__.co_freevars, (c.cell_contents for c in part.__closure__)))
            cut_fn = getattr(fmap.get("part"), "cutout_slab", None)
            ox = float(fmap.get("nx", 0.0)) if cut_fn is not None else 0.0
        if callable(cut_fn):
            cut_fn(f"{tag}CntMono", ox, 0.0, zc, w, d, top_t, cx0, cx1, cy0, cy1, mk_stone)
        else:
            for ctag, lx, ly, sx, sy in (("CntBack", 0.0, (y0 + cy0) / 2.0, w, max(0.04, cy0 - y0)), ("CntFront", 0.0, (cy1 + y1) / 2.0, w, max(0.04, y1 - cy1)), ("CntLeft", (x0 + cx0) / 2.0, (cy0 + cy1) / 2.0, max(0.04, cx0 - x0), cy1 - cy0), ("CntRight", (cx1 + x1) / 2.0, (cy0 + cy1) / 2.0, max(0.04, x1 - cx1), cy1 - cy0)):
                bevel_mesh_object(part(f"{tag}{ctag}", lx, ly, zc, sx, sy, top_t, mk_stone), width_m=0.0022, segments=2)
    sink_dep, bcx, bcy = 0.175, (cx0 + cx1) / 2.0, (cy0 + cy1) / 2.0
    bz_bot, bw_i, bd_i = z_top - top_t - sink_dep, (cx1 - cx0) + 0.040, (cy1 - cy0) + 0.040
    part(f"{tag}BasBot", bcx, bcy, bz_bot + 0.010, bw_i, bd_i, 0.020, "ceramic")
    for wtag, lx, ly, sx, sy in (("BasBack", bcx, cy0 - 0.011, bw_i, 0.018), ("BasFront", bcx, cy1 + 0.011, bw_i, 0.018), ("BasL", cx0 - 0.011, bcy, 0.018, bd_i), ("BasR", cx1 + 0.011, bcy, 0.018, bd_i)):
        part(f"{tag}{wtag}", lx, ly, bz_bot + sink_dep / 2.0 + 0.002, sx, sy, sink_dep, "ceramic")
    cyl(f"{tag}BasDrainGap", bcx, bcy - 0.02, bz_bot + 0.0205, 0.028, 0.005, "dark_metal")
    cyl(f"{tag}BasDrain", bcx, bcy - 0.02, bz_bot + 0.023, 0.024, 0.008, "brass")


def _bevel_door(part, tag: str, lx: float, ly: float, lz: float, dw: float, dh: float, idx_k: int, cnt: int, *, channel_pull: bool = False, shaker: bool = False) -> None:
    if channel_pull and dh >= 1.8:
        sgn_ch, ch_w = (1.0 if idx_k % 2 == 0 else -1.0), min(0.009, max(0.004, dw * 0.035))
        bevel_mesh_object(part(tag, lx - sgn_ch * (ch_w / 2.0), ly, lz, max(0.04, dw - ch_w), 0.018, dh, "door"), width_m=0.0022, segments=2)
        bevel_mesh_object(part(f"{tag}Ch", lx + sgn_ch * (dw / 2.0 - ch_w / 2.0), ly - 0.004, lz, ch_w, 0.010, dh, "walnut"), width_m=0.0015, segments=2)
        return
    bevel_mesh_object(part(tag, lx, ly, lz, dw, 0.018, dh, "door"), width_m=0.0022, segments=2)
    if shaker and dw >= 0.24 and dh >= 0.28:
        st = min(0.044, dw * 0.14)
        for s_tag, sx, sz, sw, sh in (("StL", lx - dw / 2 + st / 2, lz, st, dh - 0.004), ("StR", lx + dw / 2 - st / 2, lz, st, dh - 0.004), ("RlT", lx, lz + dh / 2 - st / 2, dw - st * 2, st), ("RlB", lx, lz - dh / 2 + st / 2, dw - st * 2, st)):
            bevel_mesh_object(part(f"{tag}{s_tag}", sx, ly + 0.005, sz, sw, 0.007, sh, "door"), width_m=0.0016, segments=2)
    hx = lx + (-1.0 if cnt == 1 else (1.0 if idx_k % 2 == 0 else -1.0)) * max(0.0, dw / 2.0 - 0.032)
    if dh >= 1.35:
        bevel_mesh_object(part(f"{tag}Pull", hx, ly + 0.014, min(lz, 1.05), 0.010, 0.018, min(0.56, dh * 0.34), "brass"), width_m=0.0015, segments=2)
    elif dh >= 0.24:
        bevel_mesh_object(part(f"{tag}Pull", hx, ly + 0.014, lz + (dh * 0.30 if lz < 0.85 else -dh * 0.32), 0.011, 0.018, min(0.12, dh * 0.28), "brass"), width_m=0.0015, segments=2)


def _slatted_door(part, cyl, tag: str, lx: float, ly: float, lz: float, dw: float, dh: float, mk: str = "door") -> None:
    bevel_mesh_object(part(tag, lx, ly - 0.003, lz, dw, 0.014, dh, mk), width_m=0.0018, segments=2)
    for r_tag, dz, rh in (("TopR", dh / 2 - 0.013, 0.024), ("BotR", -dh / 2 + 0.012, 0.022)):
        bevel_mesh_object(part(f"{tag}{r_tag}", lx, ly + 0.005, lz + dz, dw, 0.010, rh, mk), width_m=0.0016, segments=2)
    n_sl, step = max(4, int((dw - 0.016) / 0.022)), (dw - 0.016) / max(4, int((dw - 0.016) / 0.022))
    for ks in range(n_sl):
        cyl(f"{tag}Sl_{ks}", lx - dw / 2.0 + 0.008 + (ks + 0.5) * step, ly + 0.004, lz, step * 0.44, dh - 0.046, mk)


def _populate_shelf_vignettes(part, cyl, sub, tag: str, cx: float, y0: float, sz_top: float, span_w: float, clear_h: float, seed: int) -> None:
    if clear_h < 0.20 or span_w < 0.26: return
    bh = min(0.22, clear_h * 0.74)
    if seed % 3 == 0:
        placed_any = sub(f"{tag}BkA", "om_books_set_a", cx - span_w * 0.20, y0, sz_top, min(0.26, span_w * 0.44), 0.18, bh)
        sub(f"{tag}VsA", "om_vase_a", cx + span_w * 0.22, y0 + 0.01, sz_top, 0.13, 0.13, bh * 0.92)
    elif seed % 3 == 1:
        placed_any = sub(f"{tag}BkB", "om_books_set_b", cx - span_w * 0.20, y0 + 0.01, sz_top, min(0.23, span_w * 0.40), 0.18, min(0.085, bh * 0.42))
        sub(f"{tag}VsB", "om_vase_b", cx + span_w * 0.20, y0, sz_top, 0.14, 0.14, bh * 0.84)
    else:
        placed_any = sub(f"{tag}VsC", "om_vase_a", cx - span_w * 0.22, y0, sz_top, 0.12, 0.12, bh * 0.86)
        sub(f"{tag}BkC", "om_books_set_a", cx + span_w * 0.18, y0, sz_top, min(0.24, span_w * 0.42), 0.18, bh * 0.94, math.pi)
    if not placed_any:
        for b_i, bsc in enumerate((0.94, 1.0, 0.88, 0.92)): part(f"{tag}Bk_{b_i}", cx - span_w * 0.22 + b_i * 0.028, y0, sz_top + bh * bsc / 2.0, 0.026, 0.18, bh * bsc, "fabric_white" if b_i % 2 == 0 else "door")
        cyl(f"{tag}Vase", cx + span_w * 0.20, y0, sz_top + bh * 0.42, 0.050, bh * 0.84, "ceramic")


def build_shower_3d(part, cyl, sub, aid: str, sym: str, w: float, d: float, h: float) -> None:
    bevel_mesh_object(part("ShowerStone", 0.0, -0.02, 0.010, max(0.2, w - 0.14), max(0.2, d - 0.14), 0.018, "stone_sill"), width_m=0.0020)
    if sym == "shower_l" or "l_left" in aid:
        for c_t, r_t, lx, ly, sx, sy in (("CurbF", "RailF", 0.0, d / 2 - 0.03, w, 0.06), ("CurbL", "RailL", -w / 2 + 0.03, 0.0, 0.06, d)):
            bevel_mesh_object(part(c_t, lx, ly, 0.025, sx, sy, 0.05, "stone_sill"), width_m=0.0020)
            part(r_t, lx, ly, h - 0.015, w if c_t == "CurbF" else 0.026, 0.026 if c_t == "CurbF" else d, 0.026, "dark_metal")
        for tag, lx, ly in (("ChanL", -w / 2 + 0.03, -d / 2 + 0.015), ("PostC", -w / 2 + 0.03, d / 2 - 0.03), ("ChanR", w / 2 - 0.015, d / 2 - 0.03)): part(tag, lx, ly, h / 2, 0.026, 0.026, h, "dark_metal")
        set_no_shadow(part("GlassLeft", -w / 2 + 0.03, 0.0, h / 2, 0.010, d, h - 0.03, "glass"))
        dw, fw = min(0.52, w * 0.48), max(0.08, w - 0.10 - min(0.52, w * 0.48))
        set_no_shadow(part("ShowerDoor", -w / 2 + 0.08 + dw * 0.47, d / 2 - 0.03 - dw * 0.17, h / 2, dw, 0.010, h - 0.03, "glass", -0.35))
        part("DoorHandle", -w / 2 + 0.08 + dw * 0.85, d / 2 - 0.03 - dw * 0.30, 1.05, 0.018, 0.028, 0.44, "brass", -0.35)
        part("Mullion", -w / 2 + 0.08 + dw, d / 2 - 0.03, h / 2, 0.026, 0.026, h, "dark_metal")
        set_no_shadow(part("GlassFixed", w / 2 - 0.02 - fw / 2, d / 2 - 0.03, h / 2, fw, 0.010, h - 0.03, "glass"))
    elif sym == "shower_arc" or "arc_r" in aid or "arc" in aid:
        sgn, fl, sl = (1.0 if "arc_r" in aid else -1.0), max(0.2, w - 0.14), max(0.2, d - 0.14)
        for tag, lx, ly, sx, sy, da in (("CurbF", -sgn * 0.07, d / 2 - 0.03, fl, 0.06, 0.0), ("CurbS", sgn * (w / 2 - 0.03), -0.07, 0.06, sl, 0.0), ("CurbC", sgn * (w / 2 - 0.09), d / 2 - 0.09, 0.19, 0.06, sgn * -0.785)):
            bevel_mesh_object(part(tag, lx, ly, 0.025, sx, sy, 0.05, "stone_sill", da), width_m=0.0020)
        for tag, lx, ly, sx, sy in (("RailF", -sgn * 0.07, d / 2 - 0.03, fl, 0.026), ("RailS", sgn * (w / 2 - 0.03), -0.07, 0.026, sl)): part(tag, lx, ly, h - 0.015, sx, sy, 0.026, "dark_metal")
        for tag, lx, ly in (("ChanO", -sgn * (w / 2 - 0.015), d / 2 - 0.03), ("ChanB", sgn * (w / 2 - 0.03), -d / 2 + 0.015)): part(tag, lx, ly, h / 2, 0.026, 0.026, h, "dark_metal")
        for g_t, gx, gy, gs_x, gs_y in (("GlassFront", -sgn * 0.07, d / 2 - 0.03, fl, 0.010), ("GlassSide", sgn * (w / 2 - 0.03), -0.07, 0.010, sl)): set_no_shadow(part(g_t, gx, gy, h / 2, gs_x, gs_y, h - 0.03, "glass"))
        cx_a, cy_a = sgn * (w / 2 - 0.14), d / 2 - 0.14
        for idx_a, deg in enumerate((15.0, 45.0, 75.0)):
            rad = math.radians(deg)
            set_no_shadow(part(f"GlassArc_{idx_a}", cx_a + sgn * 0.11 * math.sin(rad), cy_a + 0.11 * math.cos(rad), h / 2, 0.075, 0.010, h - 0.03, "glass", -sgn * rad))
        part("DoorHandle", -sgn * 0.07, d / 2 - 0.03, 1.05, 0.018, 0.028, 0.44, "brass")
    else:
        bevel_mesh_object(part("CurbFront", 0.0, d / 2 - 0.03, 0.025, w, 0.06, 0.05, "stone_sill"), width_m=0.0020)
        part("RailTopF", 0.0, d / 2 - 0.03, h - 0.015, w, 0.026, 0.026, "dark_metal")
        for tag, lx in (("ChanL", -w / 2 + 0.015), ("ChanR", w / 2 - 0.015), *((("MulL", -0.28), ("MulR", 0.28)) if w >= 1.5 else ())): part(tag, lx, d / 2 - 0.03, h / 2, 0.026, 0.026, h, "dark_metal")
        if w >= 1.5:
            fw = max(0.08, w / 2 - 0.28)
            for tag, lx in (("GlassL", -w / 2 + fw / 2), ("GlassR", w / 2 - fw / 2)):
                set_no_shadow(part(tag, lx, d / 2 - 0.03, h / 2, fw, 0.010, h - 0.03, "glass"))
            set_no_shadow(part("ShowerDoor", -0.017, d / 2 - 0.126, h / 2, 0.56, 0.010, h - 0.03, "glass", -0.35))
            part("DoorHandle", 0.19, d / 2 - 0.20, 1.05, 0.018, 0.028, 0.44, "brass", -0.35)
        else:
            set_no_shadow(part("GlassMain", 0.0, d / 2 - 0.03, h / 2, w - 0.03, 0.010, h - 0.03, "glass"))
            part("DoorHandle", 0.0, d / 2 - 0.03, 1.05, 0.018, 0.028, 0.44, "brass")

    hx, hy, rot_s = ((-0.18 * w if "head_l" in aid else (0.18 * w if "head_r" in aid else 0.0)), -d / 2.0 + 0.204, 0.0) if w >= 1.5 else ((w / 2.0 - 0.204, 0.0, math.pi / 2.0) if "head_r" in aid else ((-w / 2.0 + 0.204, 0.0, -math.pi / 2.0) if "head_l" in aid else (0.0, -d / 2.0 + 0.204, 0.0)))
    if not sub("ShwSet", "om_shower_set", hx, hy, 0.95, 0.28, 0.40, 1.15, rot_s, None):
        part("Mixer", hx, hy, 1.05, 0.24, 0.06, 0.05, "brass")
        cyl("RainHead", hx, hy, 2.08, 0.14, 0.016, "brass")


def build_cabinet_3d(part, cyl, sub, item: dict[str, object], name_s: str, sym: str, w: float, d: float, h: float) -> None:
    """Build cylindrical-pilaster bookcases, fluted-base curio grids, middle-open cubbies, wall cabinets & wardrobes."""
    lod = item.get("lod200") or {}
    toe, fstyle = float(lod.get("toe_kick_mm", 85.0)) / 1000.0, str(lod.get("front_style", "solid_doors"))  # type: ignore[union-attr]
    cnt, is_curio = max(1, int(lod.get("door_count", max(2, round(w / 0.5))))), (fstyle == "curio_grid" or "多宝" in name_s)  # type: ignore[union-attr]
    dw, pz_mm = max(0.05, (w - DOOR_GAP_M * (cnt + 1)) / cnt), float((item.get("computed_transform") or {}).get("z_mm", 0.0))  # type: ignore[union-attr]

    if sym in {"wall_cabinet", "hood_wall_cab", "study_wall_cab"} or pz_mm >= 1150.0:
        return build_wall_cabinet_3d(part, cyl, sub, _bevel_door, _populate_shelf_vignettes, cnt, sym, w, d, h)
    if sym == "tatami_wardrobe":
        return build_tatami_suite_3d(part, cyl, sub, _bevel_door, _populate_shelf_vignettes, cnt, sym, w, d, h)
    if "西厨" in name_s and h >= 2.0 and w >= 2.0:
        return build_water_bar_tall(part, cyl, sub, _bevel_door, build_undermount_counter, _populate_shelf_vignettes, w, d, h, toe)

    carc_sy = max(0.05, d - 0.020)
    if fstyle == "middle_open" and h >= 1.8:
        ih = h - 0.024
        part("Toe", 0.0, -0.02, toe / 2.0, w, max(0.05, d - 0.04), toe, "dark_metal")
        bevel_mesh_object(part("TopCap", 0.0, 0.0, h - 0.012, w, d, 0.024, "walnut"), width_m=0.0020)
        part("Back", 0.0, -d / 2.0 + 0.01, toe + (ih - toe) / 2.0, w - 0.048, 0.02, ih - toe, "walnut")
        for sgn in (-1.0, 1.0):
            part(f"Side_{int(sgn)}", sgn * (w / 2.0 - 0.012), -0.010, toe + (ih - toe) / 2.0, 0.024, carc_sy, ih - toe, "walnut")
        tall_cols = 1 if (cnt >= 3 and w >= 1.15) else 0
        open_x0, open_w = -w / 2.0 + tall_cols * (dw + DOOR_GAP_M), w - tall_cols * (dw + DOOR_GAP_M)
        open_cx, z_low, z_high = open_x0 + open_w / 2.0, 0.85, min(h - 0.45, 1.58)
        if tall_cols:
            lx_t = -w / 2.0 + DOOR_GAP_M + dw / 2.0
            part("TallBox", lx_t, -0.010, toe + (ih - toe) / 2.0, dw + DOOR_GAP_M, carc_sy, ih - toe, "walnut")
            part("TallDiv", open_x0 + DOOR_GAP_M / 2.0, -0.010, toe + (ih - toe) / 2.0, 0.022, carc_sy, ih - toe, "walnut")
            _bevel_door(part, "TallDoor", lx_t, d / 2.0 - 0.010, toe + (ih - toe) / 2.0, dw, ih - toe - DOOR_GAP_M, 0, 1)
        low_h, up_h = max(0.06, z_low - 0.012 - toe), max(0.06, ih - z_high - 0.012)
        part("LowCarcass", open_cx, -0.010, toe + low_h / 2.0, max(0.05, open_w - 0.004), carc_sy, low_h, "walnut")
        part("UpCarcass", open_cx, -0.010, z_high + 0.012 + up_h / 2.0, max(0.05, open_w - 0.004), carc_sy, up_h, "walnut")
        for tag, sz_c in (("DeckLow", z_low), ("CubbyMid", (z_low + z_high) / 2.0), ("DeckHigh", z_high)):
            bevel_mesh_object(part(tag, open_cx, 0.0, sz_c, max(0.05, open_w - 0.024), d - 0.02, 0.024, "walnut"), width_m=0.0020)
            if tag in {"CubbyMid", "DeckHigh"}:
                part(f"{tag}LED", open_cx, d * 0.22, sz_c - 0.014, max(0.05, open_w - 0.08), 0.012, 0.006, "led_warm")
        n_cub = max(2, round(open_w / 0.42))
        for kc in range(n_cub):
            if kc > 0:
                part(f"CubDiv_{kc}", open_x0 + kc * (open_w / n_cub), 0.0, (z_low + z_high) / 2.0, 0.022, d - 0.03, z_high - z_low - 0.024, "walnut")
            cx_c = open_x0 + (kc + 0.5) * (open_w / n_cub)
            if not sub(f"CubVs_{kc}", "om_vase_b" if kc % 2 == 0 else "om_vase_a", cx_c, 0.0, z_low + 0.012, 0.13, 0.13, 0.18):
                cyl(f"CubJar_{kc}", cx_c, 0.0, z_low + 0.09, 0.048, 0.15, "ceramic")
        for k in range(tall_cols, cnt):
            lxd = -w / 2.0 + DOOR_GAP_M + dw / 2.0 + k * (dw + DOOR_GAP_M)
            _bevel_door(part, f"LowDoor_{k}", lxd, d / 2.0 - 0.010, toe + low_h / 2.0, dw, low_h - DOOR_GAP_M, k, cnt)
            _bevel_door(part, f"UpDoor_{k}", lxd, d / 2.0 - 0.010, z_high + 0.012 + up_h / 2.0, dw, up_h - DOOR_GAP_M, k, cnt)
        return

    if sym == "open_shelf" or fstyle == "open_shelf" or is_curio or "书柜" in name_s:
        is_hero = (not is_curio) and ("主书柜" in name_s or w >= 1.8)
        part("Toe", 0.0, -0.02, toe / 2.0, w, max(0.05, d - 0.04), toe, "brass")
        base_dh = (0.56 if is_curio else 0.66) if h >= 1.6 else 0.0
        sh_z0 = toe + base_dh
        if is_hero:
            part("BackBase", 0.0, -d / 2.0 + 0.012, toe + base_dh / 2.0, w - 0.05, 0.018, max(0.08, base_dh), "walnut")
            part("HeroMosaicPanel", 0.0, -d / 2.0 + 0.020, sh_z0 + (h - sh_z0) / 2.0, w - 0.08, 0.014, h - sh_z0 - 0.032, "pearl_mosaic")
        else:
            part("BackBase", 0.0, -d / 2.0 + 0.012, toe + (h - toe - 0.02) / 2.0, w - 0.04, 0.018, max(0.1, h - toe - 0.02), "walnut")
        pil_t, pil_off, pil_r = ("Pilaster", 0.024, 0.040) if is_hero else ("OuterPil", 0.020, 0.032)
        for sgn, tag in ((-1.0, "L"), (1.0, "R")):
            cyl(f"{pil_t}{tag}", sgn * (w / 2.0 - pil_off), d / 2.0 - 0.010, h / 2.0, pil_r, h, "door")
            part(f"Side_{int(sgn)}", sgn * (w / 2.0 - 0.014), 0.0, toe + (h - toe - 0.02) / 2.0, 0.028, d, max(0.1, h - toe - 0.02), "door" if is_hero else "walnut")

        n_sh = 4 if is_hero else max(2, int((h - sh_z0) / (0.35 if is_curio else 0.38)))
        step_h = (h - sh_z0) / n_sh
        for k in range(n_sh + 1):
            sz, is_glass_sh = min(h - 0.014, sh_z0 + k * step_h), (is_hero and 0 < k < n_sh)
            sh_obj = part(f"Shelf_{k}", 0.0, 0.0, sz, w if k == n_sh else max(0.05, w - 0.06), max(0.04, d - (0.0 if k == n_sh else 0.03)), 0.010 if is_glass_sh else 0.028, "glass" if is_glass_sh else "walnut")
            if k > 0:
                part(f"ShLED_{k}", 0.0, d * 0.22 if not is_glass_sh else -d * 0.34, sz - 0.015, max(0.05, w - 0.12), 0.010, 0.006, "led_warm")
            if is_glass_sh:
                set_no_shadow(sh_obj)
                for rz_off in (0.022, 0.042):
                    part(f"Rail_{k}_{int(rz_off*1000)}", 0.0, d / 2.0 - 0.038, sz + rz_off, max(0.05, w - 0.09), 0.006, 0.006, "brass")
                for px_f in (-0.38, -0.12, 0.12, 0.38):
                    cyl(f"RPost_{k}_{int(px_f*100)}", w * px_f, d / 2.0 - 0.038, sz + 0.024, 0.004, 0.044, "brass")
                _populate_shelf_vignettes(part, cyl, sub, f"HeroV_{k}", (0.24 if k % 2 == 0 else -0.24), -0.02, sz + 0.006, w * 0.56, step_h - 0.03, k)
            else:
                bevel_mesh_object(sh_obj, width_m=0.0020)
                if k < n_sh and is_curio and w >= 0.65:
                    for j, ox in enumerate((-w * 0.16, w * 0.20) if k % 2 == 0 else (-w * 0.22, w * 0.12)):
                        part(f"CurioV_{k}_{j}", ox, 0.0, sh_z0 + (k + 0.5) * step_h, 0.022, max(0.04, d - 0.03), max(0.05, step_h - 0.028), "walnut")
                if k < n_sh:
                    _populate_shelf_vignettes(part, cyl, sub, f"CurPrp_{k}", 0.0, -0.01, sz + 0.015, w * 0.72, step_h - 0.04, k + 1)

        if base_dh > 0.1:
            part("BaseCarcass", 0.0, -0.010, toe + (base_dh - 0.014) / 2.0, max(0.05, w - 0.04), carc_sy, max(0.05, base_dh - 0.014), "walnut")
            bevel_mesh_object(part("BaseLedge", 0.0, 0.008, sh_z0, w - 0.02, d + 0.014, 0.026, "walnut" if is_hero else "door"), width_m=0.0020)
            for k in range(cnt):
                lxd = -w / 2.0 + DOOR_GAP_M + dw / 2.0 + k * (dw + DOOR_GAP_M)
                _slatted_door(part, cyl, f"SlatDoor_{k}", lxd, d / 2.0 - 0.010, toe + (base_dh - 0.014) / 2.0, dw, base_dh - 0.014 - DOOR_GAP_M, "walnut" if (is_hero and cnt >= 4 and (k == 0 or k == cnt - 1)) else "door")
        return

    top_t, is_fused = (0.036 if h <= 1.15 else 0.0), (str(item.get("id", "")) in getattr(bpy_bevel, "FUSED_COUNTER_IDS", ()))
    bh, is_sink = max(0.08, h - top_t - toe), (sym == "sink_cabinet" or "水槽" in name_s or "洗护" in name_s)
    if is_fused and "bath" in str(item.get("room_id", "")) and h <= 1.0 and not is_sink:
        ch_v, ys_f, kf = max(0.22, h - 0.08), -d / 2.0 + 0.016, 0
        part("VanExtToe", 0.015, 0.002, 0.05, max(0.05, w - 0.03), d + 0.004, 0.10, "dark_metal")
        part("VanExtLow", 0.008, 0.002, 0.10 + (ch_v - 0.10) / 2.0, max(0.05, w - 0.016), d + 0.004, ch_v - 0.10, "walnut")
        while ys_f <= d / 2.0 - 0.012: cyl(f"VanExtFlute_{kf}", -w / 2.0 + 0.0165, ys_f, 0.10 + (ch_v - 0.10) / 2.0, 0.011, ch_v - 0.11, "walnut"); ys_f, kf = ys_f + 0.028, kf + 1
        return
    part("Toe", 0.0, -0.02, toe / 2.0, w, max(0.05, d - 0.04), toe, "dark_metal")
    part("CarcassLow" if is_sink else "Carcass", 0.0, -0.010, toe + ((bh - 0.22) if is_sink else bh) / 2.0, w, carc_sy, max(0.08, bh - 0.22) if is_sink else bh, "walnut")
    if is_sink and d >= 0.30: part("SinkSeamBack", 0.0, d / 2.0 - 0.026, toe + bh - min(0.11, bh / 2.0), w, 0.012, min(0.22, bh), "walnut")
    if "电器高柜" in name_s and h >= 2.0:
        _bevel_door(part, "DoorLow", 0.0, d / 2.0 - 0.010, toe + (0.56 - toe) / 2.0, w - DOOR_GAP_M * 2, 0.56 - toe - DOOR_GAP_M, 0, 1)
        z_top_ov = build_dual_oven_stack(part, cyl, sub, "KitApp", 0.0, d / 2.0 - 0.008, w - 0.004, d, z_bot=0.56)
        _bevel_door(part, "DoorUp", 0.0, d / 2.0 - 0.010, (z_top_ov + DOOR_GAP_M + h) / 2.0, w - DOOR_GAP_M * 2, h - z_top_ov - DOOR_GAP_M * 2, 0, 1)
    elif d >= 0.20:
        for k in range(cnt): _bevel_door(part, f"Door_{k}", -w / 2.0 + DOOR_GAP_M + dw / 2.0 + k * (dw + DOOR_GAP_M), d / 2.0 - 0.010, toe + bh / 2.0, dw, bh - DOOR_GAP_M, k, cnt, channel_pull=(str(item.get("category")) == "wardrobe"))

    is_wet_cab = is_sink or sym == "cooktop_cabinet" or any(k in str(item.get("room_id", "")) for k in ("kit", "laundry", "pet", "bath"))
    if is_sink and top_t > 0.0:
        sw_b, sd_b = min(0.60, w * 0.50), min(0.36, d * 0.58)
        build_undermount_counter(part, cyl, "Kit", w + 0.008, d + 0.012, h, top_t, 0.0, 0.035, sw_b, sd_b, "jade_marble", skip_slab=is_fused)
        if not sub("KitFaucet", "om_faucet_kitchen", 0.0, 0.053 - sd_b / 2.0, h - 0.002, 0.10, 0.23, 0.41, 0.0, None):
            cyl("FaucetStem", 0.0, -sd_b / 2.0 - 0.03, h + 0.13, 0.014, 0.26, "brass")
    elif top_t > 0.0:
        if not is_fused: bevel_mesh_object(part("CounterTop", 0.0, 0.006, h - top_t / 2.0, w + 0.008, d + 0.012, top_t, "jade_marble" if is_wet_cab else "walnut"), width_m=0.0022, segments=2)
        if sym == "cooktop_cabinet" or "灶" in name_s:
            hw, hd = min(0.72, w * 0.58), min(0.44, d * 0.70)
            if not sub("GasHob", "om_cooktop_gas", 0.0, 0.02, h - 0.002, hw, hd, 0.046, 0.0, None, keep_xy=False):
                part("Cooktop", 0.0, 0.0, h + 0.005, hw, hd, 0.016, "dark_metal")


def build_appliance_3d(part, name_s: str, w: float, d: float, h: float) -> None:
    """Build stacked washer-dryer towers and double-door refrigerators with 2mm flush upper doors."""
    if "洗" in name_s or "烘" in name_s:
        part("AppHousing", 0.0, -0.010, h / 2, w, max(0.05, d - 0.020), h, "walnut")
        for tag, zc in (("WasherFront", 0.44), ("DryerFront", 1.30)):
            bevel_mesh_object(part(tag, 0.0, d / 2 - 0.010, zc, w - DOOR_GAP_M * 2, 0.018, 0.858, "door"), width_m=0.0022, segments=2)
            part(f"{tag}Door", 0.0, d / 2 + 0.003, zc - 0.02, min(0.38, w * 0.62), 0.014, 0.38, "dark_metal")
        if h > 1.85:
            _bevel_door(part, "AppTopDoor", 0.0, d / 2 - 0.010, 1.73 + (h - 1.73) / 2, w - DOOR_GAP_M * 2, h - 1.73 - DOOR_GAP_M, 0, 1)
    elif "冰箱" in name_s:
        fh, dw_f = min(h, 1.90), max(0.05, (w - DOOR_GAP_M * 3) / 2.0)
        part("FridgeBody", 0.0, -0.010, fh / 2, w, max(0.05, d - 0.020), fh, "dark_metal")
        for idx_k, (sgn, tag) in enumerate(((-1.0, "L"), (1.0, "R"))):
            lx_f = sgn * (dw_f / 2.0 + DOOR_GAP_M / 2.0)
            bevel_mesh_object(part(f"FridgeDoor{tag}", lx_f, d / 2 - 0.010, (fh - 0.02) / 2 + 0.018, dw_f, 0.018, fh - 0.022, "dark_metal"), width_m=0.0022, segments=2)
            bevel_mesh_object(part(f"FridgePull{tag}", sgn * 0.022, d / 2 + 0.010, 1.08, 0.010, 0.018, 0.60, "brass"), width_m=0.0015, segments=2)
        if h > 1.98:
            part("FridgeCabBody", 0.0, -0.010, 1.90 + (h - 1.90) / 2, w, max(0.05, d - 0.020), h - 1.90, "walnut")
            for idx_k, (sgn, tag) in enumerate(((-1.0, "L"), (1.0, "R"))):
                _bevel_door(part, f"FridgeTop{tag}", sgn * (dw_f / 2.0 + DOOR_GAP_M / 2.0), d / 2 - 0.010, 1.90 + DOOR_GAP_M + (h - 1.90 - DOOR_GAP_M) / 2, dw_f, h - 1.90 - DOOR_GAP_M * 2, idx_k, 2)
    else:
        bevel_mesh_object(part("Appliance", 0.0, 0.0, h / 2, w, d, h, "dark_metal"), width_m=0.0022, segments=2)
