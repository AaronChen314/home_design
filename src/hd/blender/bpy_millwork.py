"""Pure Blender (`bpy`) style-neutral parametric millwork & clean residential massing (stdlib only)."""

from __future__ import annotations

import math

import bpy_bevel  # type: ignore[import-not-found]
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


def _build_wall_cabinet_3d(part, cnt: int, sym: str, w: float, d: float, h: float) -> None:
    dw, carc_sy = max(0.08, (w - DOOR_GAP_M * (cnt + 1)) / cnt), max(0.05, d - 0.020)
    hood_lift = 0.08 if sym == "hood_wall_cab" else 0.0
    part("Carcass", 0.0, -0.010, (h + hood_lift) / 2.0, w, carc_sy, h - hood_lift, "walnut")
    part("UnderLED", 0.0, d * 0.18, hood_lift + 0.004, max(0.08, w - 0.08), 0.012, 0.006, "led_warm")
    if sym == "hood_wall_cab":
        bevel_mesh_object(part("HoodVisor", 0.0, 0.035, 0.04, min(0.86, w * 0.70), d + 0.07, 0.038, "dark_metal"), width_m=0.002)
    for k in range(cnt):
        lx = -w / 2.0 + DOOR_GAP_M + dw / 2.0 + k * (dw + DOOR_GAP_M)
        is_mid = sym == "hood_wall_cab" and (cnt <= 2 or 0 < k < cnt - 1)
        z0_d = hood_lift if is_mid else 0.0
        _bevel_door(part, f"WallDoor_{k}", lx, d / 2.0 - 0.010, z0_d + (h - z0_d) / 2.0, dw, h - z0_d - DOOR_GAP_M, k, cnt)

def build_loose_furniture_3d(part, cyl, sub, cat: str, name_s: str, shape: str, w: float, d: float, h: float) -> None:
    """Build clean proportional residential tables, desks, islands, TVs, mirrors & pianos."""
    if "岛" in name_s:
        part("IslToe", 0.0, 0.0, 0.042, w - 0.08, d - 0.08, 0.085, "dark_metal")
        part("IslBody", 0.0, 0.0, 0.085 + (h - 0.121) / 2.0, w - 0.03, d - 0.03, max(0.2, h - 0.121), "walnut")
        bevel_mesh_object(part("IslTop", 0.0, 0.0, h - 0.018, w + 0.02, d + 0.02, 0.036, "jade_marble"), width_m=0.0022, segments=2); return
    if cat == "desk":
        mk_d = "door" if "奶油" in name_s or "粉" in name_s else "walnut"
        bevel_mesh_object(part("DeskTop", 0.0, 0.0, h - 0.019, w, d, 0.038, mk_d), width_m=0.0022, segments=2)
        if "悬挑" not in name_s:
            for sgn, tag in ((-1.0, "L"), (1.0, "R")): part(f"DeskLeg_{tag}", sgn * (w / 2.0 - 0.022), 0.0, (h - 0.038) / 2.0, 0.036, d - 0.04, h - 0.038, mk_d)
            part("DeskModesty", 0.0, -d / 2.0 + 0.03, h - 0.22, max(0.1, w - 0.08), 0.020, 0.34, mk_d)
        else:
            part("DeskBox", 0.0, -0.012, h - 0.082, w - 0.008, max(0.08, d - 0.024), 0.126, mk_d)
            part("DeskUnderLED", 0.0, -d * 0.22, h - 0.148, max(0.1, w - 0.10), 0.012, 0.006, "led_warm")
        n_dw = max(2, int(round(w / 0.75)))
        dw_w = (w - (0.008 if "悬挑" in name_s else 0.08) - DOOR_GAP_M * (n_dw + 1)) / n_dw
        span_d = w - (0.008 if "悬挑" in name_s else 0.08)
        for kd in range(n_dw):
            dx = -span_d / 2.0 + DOOR_GAP_M + dw_w / 2.0 + kd * (dw_w + DOOR_GAP_M)
            bevel_mesh_object(part(f"DeskDrw_{kd}", dx, d / 2.0 - 0.012, h - 0.086, max(0.08, dw_w), 0.018, 0.096, "door"), width_m=0.0020, segments=2)
        return
    if "电视" in name_s:
        z_tv = 1.05 if h < 1.2 else 0.0
        part("TVMount", 0.0, -d / 2.0 + 0.012, z_tv + h / 2.0, w * 0.45, 0.020, h * 0.45, "dark_metal")
        bevel_mesh_object(part("TVScreen", 0.0, d / 2.0 - 0.014, z_tv + h / 2.0, w, 0.024, h, "dark_metal"), width_m=0.0020, segments=2); return
    if "镜" in name_s:
        bevel_mesh_object(part("MirFrame", 0.0, -0.004, h / 2.0, w, max(0.024, d * 0.6), h, "dark_metal"), width_m=0.0020)
        part("MirFace", 0.0, 0.010, h / 2.0, max(0.1, w - 0.036), 0.008, max(0.1, h - 0.036), "mirror")
        if "把杆" in name_s or "练舞" in name_s:
            part("DanceBarre", 0.0, d / 2.0 + 0.12, 0.96, w * 0.92, 0.042, 0.042, "walnut")
            for sgn, tag in ((-1.0, "L"), (1.0, "R")): part(f"BarreBrk_{tag}", sgn * (w * 0.36), d / 2.0 + 0.06, 0.96, 0.024, 0.12, 0.024, "dark_metal")
        return
    if "钢琴" in name_s:
        part("PianoLow", 0.0, -0.05, 0.36, w, d * 0.72, 0.72, "dark_metal")
        part("PianoUp", 0.0, -d / 2.0 + d * 0.32, 0.72 + (h - 0.72) / 2.0, w, d * 0.64, max(0.2, h - 0.72), "dark_metal")
        bevel_mesh_object(part("PianoKeybed", 0.0, d * 0.12, 0.73, w - 0.04, d * 0.44, 0.075, "dark_metal"), width_m=0.0020)
        part("PianoKeys", 0.0, d * 0.20, 0.772, w - 0.18, 0.15, 0.018, "fabric_white")
        for sgn, tag in ((-1.0, "L"), (1.0, "R")): part(f"PianoLeg_{tag}", sgn * (w / 2.0 - 0.045), d / 2.0 - 0.045, 0.35, 0.042, 0.042, 0.70, "dark_metal")
        return
    if h <= 0.045: bevel_mesh_object(part("ZoneMat", 0.0, 0.0, 0.004, w, d, 0.008, "oak_floor"), width_m=0.0015); return
    if shape == "circle":
        r = w / 2.0
        bevel_mesh_object(cyl("RoundTop", 0.0, 0.0, h - 0.019, r, 0.038, "jade_marble"), width_m=0.0020)
        if "转盘" in name_s or w >= 1.35: cyl("LazySusan", 0.0, 0.0, h + 0.008, r * 0.56, 0.016, "jade_marble")
        cyl("Pedestal", 0.0, 0.0, (h - 0.038) / 2.0, min(0.24, r * 0.34), max(0.1, h - 0.038), "walnut")
        cyl("PedBase", 0.0, 0.0, 0.016, min(0.42, r * 0.52), 0.032, "dark_metal"); return
    bevel_mesh_object(part("Top", 0.0, 0.0, h - 0.019, w, d, 0.038, "jade_marble" if h <= 0.48 else "walnut"), width_m=0.0022, segments=2)
    if h <= 0.48: part("CoffeePlinth", 0.0, 0.0, (h - 0.038) / 2.0, w * 0.78, d * 0.74, max(0.08, h - 0.038), "walnut")
    else:
        part("Apron", 0.0, 0.0, h - 0.058, max(0.1, w - 0.14), max(0.1, d - 0.14), 0.044, "walnut")
        for sx_s, sy_s in ((-1, -1), (-1, 1), (1, -1), (1, 1)): part(f"Leg_{sx_s}_{sy_s}", sx_s * (w / 2.0 - 0.055), sy_s * (d / 2.0 - 0.055), max(0.1, h - 0.038) / 2.0, 0.048, 0.048, max(0.1, h - 0.038), "walnut")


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
        return _build_wall_cabinet_3d(part, cnt, sym, w, d, h)

    carc_sy = max(0.05, d - 0.020)
    if fstyle == "middle_open" and h >= 1.8:
        ih = h - 0.024
        part("Toe", 0.0, -0.02, toe / 2.0, w, max(0.05, d - 0.04), toe, "dark_metal")
        bevel_mesh_object(part("TopCap", 0.0, 0.0, h - 0.012, w, d, 0.024, "walnut"), width_m=0.0020)
        part("Back", 0.0, -d / 2.0 + 0.01, toe + (ih - toe) / 2.0, w - 0.048, 0.02, ih - toe, "walnut")
        for sgn in (-1.0, 1.0): part(f"Side_{int(sgn)}", sgn * (w / 2.0 - 0.012), -0.010, toe + (ih - toe) / 2.0, 0.024, carc_sy, ih - toe, "walnut")
        tall_cols = 1 if (cnt >= 3 and w >= 1.15) else 0
        open_x0, open_w = -w / 2.0 + tall_cols * (dw + DOOR_GAP_M), w - tall_cols * (dw + DOOR_GAP_M)
        open_cx, z_low, z_high = open_x0 + open_w / 2.0, 0.85, min(h - 0.45, 1.58)
        if tall_cols:
            lx_t = -w / 2.0 + DOOR_GAP_M + dw / 2.0
            for t_n, tx, tw_b in (("TallBox", lx_t, dw + DOOR_GAP_M), ("TallDiv", open_x0 + DOOR_GAP_M / 2.0, 0.022)):
                part(t_n, tx, -0.010, toe + (ih - toe) / 2.0, tw_b, carc_sy, ih - toe, "walnut")
            _bevel_door(part, "TallDoor", lx_t, d / 2.0 - 0.010, toe + (ih - toe) / 2.0, dw, ih - toe - DOOR_GAP_M, 0, 1)
        low_h, up_h = max(0.06, z_low - 0.012 - toe), max(0.06, ih - z_high - 0.012)
        for c_n, cz, ch_b in (("LowCarcass", toe + low_h / 2.0, low_h), ("UpCarcass", z_high + 0.012 + up_h / 2.0, up_h)):
            part(c_n, open_cx, -0.010, cz, max(0.05, open_w - 0.004), carc_sy, ch_b, "walnut")
        for tag, sz_c in (("DeckLow", z_low), ("DeckHigh", z_high)):
            bevel_mesh_object(part(tag, open_cx, 0.0, sz_c, max(0.05, open_w - 0.024), d - 0.02, 0.024, "walnut"), width_m=0.0020)
        part("DeckHighLED", open_cx, d * 0.22, z_high - 0.014, max(0.05, open_w - 0.08), 0.012, 0.006, "led_warm")
        for k in range(tall_cols, cnt):
            lxd = -w / 2.0 + DOOR_GAP_M + dw / 2.0 + k * (dw + DOOR_GAP_M)
            _bevel_door(part, f"LowDoor_{k}", lxd, d / 2.0 - 0.010, toe + low_h / 2.0, dw, low_h - DOOR_GAP_M, k, cnt)
            _bevel_door(part, f"UpDoor_{k}", lxd, d / 2.0 - 0.010, z_high + 0.012 + up_h / 2.0, dw, up_h - DOOR_GAP_M, k, cnt)
        return

    if sym == "open_shelf" or fstyle == "open_shelf" or is_curio or "书柜" in name_s:
        part("Toe", 0.0, -0.02, toe / 2.0, w, max(0.05, d - 0.04), toe, "dark_metal")
        base_dh = (0.58 if is_curio else 0.68) if h >= 1.6 else 0.0
        sh_z0 = toe + base_dh
        part("BackBase", 0.0, -d / 2.0 + 0.010, toe + (h - toe - 0.02) / 2.0, w - 0.04, 0.018, max(0.1, h - toe - 0.02), "walnut")
        for sgn in (-1.0, 1.0): part(f"Side_{int(sgn)}", sgn * (w / 2.0 - 0.012), 0.0, toe + (h - toe - 0.02) / 2.0, 0.024, d, max(0.1, h - toe - 0.02), "walnut")
        n_sh, n_cols = max(2, int(round((h - sh_z0) / 0.36))), max(1, int(round(w / 0.78)))
        step_h = (h - sh_z0) / n_sh
        for kc in range(1, n_cols):
            part(f"VertDiv_{kc}", -w / 2.0 + kc * (w / n_cols), -0.008, sh_z0 + (h - sh_z0) / 2.0, 0.020, max(0.04, d - 0.024), max(0.1, h - sh_z0 - 0.024), "walnut")
        for k in range(n_sh + 1):
            sz = min(h - 0.012, sh_z0 + k * step_h)
            bevel_mesh_object(part(f"Shelf_{k}", 0.0, 0.0, sz, w if k == n_sh else max(0.05, w - 0.048), max(0.04, d - (0.0 if k == n_sh else 0.02)), 0.024, "walnut"), width_m=0.0020)
            if k > 0: part(f"ShLED_{k}", 0.0, d * 0.22, sz - 0.014, max(0.05, w - 0.09), 0.010, 0.006, "led_warm")

        if base_dh > 0.1:
            part("BaseCarcass", 0.0, -0.010, toe + (base_dh - 0.012) / 2.0, max(0.05, w - 0.04), carc_sy, max(0.05, base_dh - 0.012), "walnut")
            for k in range(cnt):
                lxd = -w / 2.0 + DOOR_GAP_M + dw / 2.0 + k * (dw + DOOR_GAP_M)
                _bevel_door(part, f"BaseDoor_{k}", lxd, d / 2.0 - 0.010, toe + (base_dh - 0.012) / 2.0, dw, base_dh - 0.012 - DOOR_GAP_M, k, cnt)
        return

    top_t, is_fused = (0.036 if h <= 1.15 else 0.0), (str(item.get("id", "")) in getattr(bpy_bevel, "FUSED_COUNTER_IDS", ()))
    bh, is_sink = max(0.08, h - top_t - toe), (sym == "sink_cabinet" or "水槽" in name_s or "洗护" in name_s)
    if is_fused and "bath" in str(item.get("room_id", "")) and h <= 1.0 and not is_sink:
        ch_v = max(0.22, h - 0.08)
        part("VanExtToe", 0.0, -0.02, 0.05, max(0.05, w - 0.02), max(0.05, d - 0.04), 0.10, "dark_metal")
        part("VanExtLow", 0.0, -0.010, 0.10 + (ch_v - 0.10) / 2.0, w, carc_sy, ch_v - 0.10, "walnut")
        for k in range(cnt):
            _bevel_door(part, f"VanExtDoor_{k}", -w / 2.0 + DOOR_GAP_M + dw / 2.0 + k * (dw + DOOR_GAP_M), d / 2.0 - 0.010, 0.10 + (ch_v - 0.10) / 2.0, dw, ch_v - 0.10 - DOOR_GAP_M, k, cnt)
        return
    part("Toe", 0.0, -0.02, toe / 2.0, w, max(0.05, d - 0.04), toe, "dark_metal")
    part("CarcassLow" if is_sink else "Carcass", 0.0, -0.010, toe + ((bh - 0.22) if is_sink else bh) / 2.0, w, carc_sy, max(0.08, bh - 0.22) if is_sink else bh, "walnut")
    if is_sink and d >= 0.30: part("SinkSeamBack", 0.0, d / 2.0 - 0.026, toe + bh - min(0.11, bh / 2.0), w, 0.012, min(0.22, bh), "walnut")
    if d >= 0.20:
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
