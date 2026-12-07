"""Pure Blender (`bpy`) bespoke joinery: bas-relief art fireplace, 3D dual-oven water bars, tatami & mirror cabinets.

ONLY imports Python stdlib; NEVER imports `hd` or third-party `.venv` packages.
"""

from __future__ import annotations


def build_fireplace_3d(part, w: float, d: float, h: float) -> None:
    """Build beveled Cold-Emerald stone fireplace mantel + ceiling-flush overmantel with bas-relief artwork."""
    mh = min(h, 1.08) if h >= 2.0 else h
    part("Plinth", 0.0, 0.02, 0.036, w + 0.06, d + 0.06, 0.072, "jade_marble")
    part("MantelBody", 0.0, -0.02, mh / 2.0, w, d - 0.04, mh - 0.07, "jade_marble")
    for sgn, tag in ((-1.0, "L"), (1.0, "R")):
        part(f"Pilaster{tag}", sgn * (w / 2.0 - 0.11), d / 2.0 - 0.02, mh / 2.0, 0.22, 0.064, mh - 0.09, "jade_marble")
        part(f"InnerPil{tag}", sgn * (w / 2.0 - 0.24), d / 2.0 - 0.028, (mh - 0.12) / 2.0 + 0.04, 0.048, 0.036, mh - 0.14, "jade_marble")
    part("MantelFrieze", 0.0, 0.014, mh - 0.072, w + 0.04, d + 0.04, 0.036, "jade_marble")
    part("MantelShelf", 0.0, 0.028, mh - 0.026, w + 0.09, d + 0.08, 0.052, "jade_marble")
    part("Firebox", 0.0, d / 2.0 - 0.055, 0.44, w * 0.54, 0.045, 0.66, "dark_metal")
    part("FireGlow", 0.0, d / 2.0 - 0.022, 0.17, w * 0.38, 0.028, 0.065, "led_warm")
    for lx_l, ang in ((-0.11, 0.16), (0.09, -0.20)):
        part(f"Log_{int(lx_l*100)}", lx_l, d / 2.0 - 0.012, 0.22, 0.28, 0.052, 0.052, "walnut", ang)

    if h >= 2.0:
        oh = h - mh
        zc = mh + oh / 2.0
        bd = d * 0.72
        by = -d / 2.0 + bd / 2.0
        part("OverBreast", 0.0, by, zc, w, bd, oh - 0.04, "door")
        for sgn, tag in ((-1.0, "L"), (1.0, "R")):
            part(f"OverStile{tag}", sgn * (w / 2.0 - 0.075), by + bd / 2.0 + 0.008, zc, 0.15, 0.022, oh - 0.06, "door")
            for kf in range(3):
                fx = sgn * (w / 2.0 - 0.18 - kf * 0.032)
                part(f"OverFlute{tag}_{kf}", fx, by + bd / 2.0 + 0.007, zc, 0.016, 0.016, oh - 0.09, "walnut")
        part("OverCrown", 0.0, by + 0.014, h - 0.020, w + 0.04, bd + 0.036, 0.040, "door")
        aw, ah = w * 0.62, min(1.06, oh - 0.22)
        part("ArtFrame", 0.0, by + bd / 2.0 + 0.014, zc, aw, 0.030, ah, "brass")
        part("ArtMat", 0.0, by + bd / 2.0 + 0.022, zc, aw - 0.028, 0.018, ah - 0.028, "fabric_white")
        part("ArtCanvas", 0.0, by + bd / 2.0 + 0.028, zc, aw - 0.064, 0.014, ah - 0.064, "art_canvas")
    else:
        part("ArtFrame", 0.0, -d / 2.0 + 0.03, mh + 0.68, w * 0.74, 0.032, 1.06, "brass")
        part("ArtCanvas", 0.0, -d / 2.0 + 0.042, mh + 0.68, w * 0.68, 0.020, 1.00, "art_canvas")


def build_dual_oven_stack(part, cyl, sub, tag: str, rx: float, front_y: float, col_w: float, cab_d: float, z_bot: float = 0.56) -> float:
    """Place 3D built-in Bake Oven (590mm) + Combi-Steam Oven (455mm) with brass trim; returns top z."""
    oz0, oh = z_bot, 0.59
    sz0, sh = oz0 + oh + 0.018, 0.455
    ov_d = min(0.54, cab_d - 0.03)
    ov_y = front_y - ov_d / 2.0 + 0.014

    if not sub(f"{tag}Bake3D", "om_oven_bake", rx, ov_y, oz0, col_w - 0.010, ov_d, oh, 0.0, None, keep_xy=False):
        part(f"{tag}OvBody", rx, front_y - 0.010, oz0 + oh / 2.0, col_w - 0.012, 0.024, oh - 0.008, "dark_metal")
        part(f"{tag}OvPull", rx, front_y + 0.020, oz0 + oh - 0.112, col_w * 0.80, 0.018, 0.014, "brass")
    part(f"{tag}AppDiv", rx, front_y - 0.004, oz0 + oh + 0.009, col_w - 0.008, 0.024, 0.016, "brass")

    if not sub(f"{tag}Steam3D", "om_oven_steam", rx, ov_y, sz0, col_w - 0.010, ov_d, sh, 0.0, None, keep_xy=False):
        part(f"{tag}StBody", rx, front_y - 0.010, sz0 + sh / 2.0, col_w - 0.012, 0.024, sh - 0.008, "dark_metal")
        part(f"{tag}StPull", rx, front_y + 0.020, sz0 + sh - 0.102, col_w * 0.80, 0.018, 0.014, "brass")
    return sz0 + sh


def build_water_bar_tall(part, cyl, sub, bevel_door, build_undermount_counter, populate_vignettes, w: float, d: float, h: float, toe: float) -> None:
    """Build dining west-kitchen tall cabinet: 350mm recessed upper cabinets + 3D ovens + recessed bar sink & coffee maker."""
    ih = h - 0.022
    part("Toe", 0.0, -0.02, toe / 2.0, w, max(0.05, d - 0.04), toe, "brass")
    part("TopCap", 0.0, 0.0, h - 0.011, w, d, 0.022, "walnut")
    part("BackWall", 0.0, -d / 2.0 + 0.01, toe + (ih - toe) / 2.0, w - 0.04, 0.02, ih - toe, "walnut")
    col_l, col_r = min(0.56, w * 0.21), min(0.60, w * 0.225)
    nw = max(0.6, w - col_l - col_r)
    lx_c, nx, rx = -w / 2.0 + col_l / 2.0, -w / 2.0 + col_l + nw / 2.0, w / 2.0 - col_r / 2.0

    part("ColLBox", lx_c, -0.01, toe + (ih - toe) / 2.0, col_l, d - 0.02, ih - toe, "walnut")
    part("ColRBox", rx, -0.03, toe + (ih - toe) / 2.0, col_r, d - 0.06, ih - toe, "walnut")
    bevel_door(part, "TallColL", lx_c, d / 2.0 - 0.012, toe + (ih - toe) / 2.0, col_l - 0.01, ih - toe - 0.008, 0, 1)

    z_ov0 = 0.56
    bevel_door(part, "OvenLow", rx, d / 2.0 - 0.012, toe + (z_ov0 - toe) / 2.0, col_r - 0.01, z_ov0 - toe - 0.012, 1, 2)
    z_ov_top = build_dual_oven_stack(part, cyl, sub, "WBar", rx, d / 2.0 - 0.006, col_r, d, z_bot=z_ov0)
    bevel_door(part, "OvenUp", rx, d / 2.0 - 0.012, (z_ov_top + 0.012 + ih) / 2.0, col_r - 0.01, ih - z_ov_top - 0.018, 1, 2)

    # Center Open Water-Bar Niche + True Recessed Undermount Sink + 3D Faucet & Espresso Machine
    z0, z1 = 0.86, max(1.64, z_ov_top + 0.012)
    part("BarBackJade", nx, -d / 2.0 + 0.024, (z0 + z1) / 2.0, nw - 0.02, 0.016, z1 - z0, "jade_lit")
    for sgn, tag in ((-1.0, "L"), (1.0, "R")):
        part(f"BarCheekJade{tag}", nx + sgn * (nw / 2.0 - 0.008), 0.0, (z0 + z1) / 2.0, 0.016, d - 0.02, z1 - z0, "jade_marble")

    sink_cx = nx - nw * 0.24
    def _bar_part(t, lx, ly, lz, sx, sy, sz, mk, da=0.0):
        return part(t, nx + lx, ly, lz, sx, sy, sz, mk, da)
    def _bar_cyl(t, lx, ly, lz, r, dep, mk):
        return cyl(t, nx + lx, ly, lz, r, dep, mk)
    build_undermount_counter(_bar_part, _bar_cyl, "Bar", nw, d, z0, 0.036, -nw * 0.24, 0.03, 0.34, min(0.28, d * 0.48), "jade_marble")
    part("BarLowBox", nx, -0.01, toe + (z0 - 0.24 - toe) / 2.0, nw, d - 0.024, max(0.1, z0 - 0.24 - toe), "walnut")
    part("BarShelf", nx, -d / 2.0 + 0.14, z0 + 0.42, nw - 0.04, 0.24, 0.022, "jade_marble")
    populate_vignettes(part, cyl, sub, "BarPrp", nx + 0.18, -d / 2.0 + 0.14, z0 + 0.432, nw * 0.52, 0.28, 1)
    if not sub("BarTap", "om_faucet_basin", sink_cx, -0.14, z0, 0.13, 0.16, 0.21, 0.0, "brass"):
        cyl("BarFaucet", sink_cx, -0.13, z0 + 0.11, 0.010, 0.22, "brass")
    sub("BarCoffee", "om_coffee_maker", nx + nw * 0.24, -0.02, z0, 0.22, 0.30, 0.32)

    ud = min(0.35, d)
    uy_c, uy_f = -d / 2.0 + ud / 2.0, -d / 2.0 + ud - 0.010
    part("BarUpBox", nx, uy_c - 0.008, z1 + (ih - z1) / 2.0, nw, ud - 0.016, ih - z1, "walnut")
    part("BarUpSoffit", nx, uy_c, z1 + 0.012, nw, ud, 0.024, "walnut")
    part("BarUpLED", nx, uy_c + ud * 0.22, z1 - 0.002, nw - 0.08, 0.012, 0.006, "led_warm")

    nc = max(2, round(nw / 0.48))
    cdw = (nw - 0.008 * (nc + 1)) / nc
    for k in range(nc):
        lx = nx - nw / 2.0 + 0.008 + cdw / 2.0 + k * (cdw + 0.008)
        bevel_door(part, f"BarLow_{k}", lx, d / 2.0 - 0.012, toe + (z0 - 0.036 - toe) / 2.0, cdw, z0 - 0.036 - toe - 0.01, k, nc)
        bevel_door(part, f"BarUp_{k}", lx, uy_f, z1 + 0.024 + (ih - z1 - 0.024) / 2.0, cdw, ih - z1 - 0.030, k, nc)


def build_wall_cabinet_3d(part, cyl, sub, bevel_door, populate_vignettes, cnt: int, sym: str, w: float, d: float, h: float) -> None:
    """Build 350mm ceiling-flush kitchen wall cabinets (incl. range hood) & study overhead bookshelves."""
    dw = max(0.08, (w - 0.008 * (cnt + 1)) / cnt)
    if sym == "study_wall_cab":
        cub_h, ih = min(0.36, h * 0.35), h - 0.022
        up_h = ih - cub_h
        part("TopCap", 0.0, 0.0, h - 0.011, w, d, 0.022, "walnut")
        part("Back", 0.0, -d / 2.0 + 0.01, ih / 2.0, w - 0.04, 0.018, ih, "walnut")
        for sgn in (-1.0, 1.0):
            part(f"Side_{int(sgn)}", sgn * (w / 2.0 - 0.012), 0.0, ih / 2.0, 0.024, d, ih, "walnut")
        part("BotDeck", 0.0, 0.0, 0.012, w - 0.02, d, 0.024, "walnut")
        part("MidDeck", 0.0, 0.0, cub_h, w - 0.02, d, 0.024, "walnut")
        part("StudyLED", 0.0, d * 0.18, -0.003, w - 0.08, 0.012, 0.006, "led_warm")
        for k in range(cnt):
            lx = -w / 2.0 + 0.008 + dw / 2.0 + k * (dw + 0.008)
            if k > 0:
                part(f"CubDiv_{k}", -w / 2.0 + k * (w / cnt), 0.0, cub_h / 2.0, 0.022, d - 0.02, cub_h - 0.024, "walnut")
            populate_vignettes(part, cyl, sub, f"StBk_{k}", lx, -0.01, 0.024, dw * 0.85, cub_h - 0.04, k)
            bevel_door(part, f"StUp_{k}", lx, d / 2.0 - 0.010, cub_h + up_h / 2.0, dw, up_h - 0.012, k, cnt)
        return

    hood_lift = 0.08 if sym == "hood_wall_cab" else 0.0
    part("Carcass", 0.0, -0.008, (h + hood_lift) / 2.0, w, d - 0.018, h - hood_lift, "walnut")
    part("UnderLED", 0.0, d * 0.18, hood_lift + 0.004, w - 0.08, 0.012, 0.006, "led_warm")
    if sym == "hood_wall_cab":
        hw = min(0.86, w * 0.68)
        part("HoodVisor", 0.0, 0.045, 0.045, hw, d + 0.09, 0.042, "dark_metal")
        part("HoodBaffle", 0.0, 0.02, 0.022, hw - 0.08, d * 0.72, 0.012, "brass")
        part("HoodCtrl", 0.0, (d + 0.09) / 2.0 + 0.042, 0.045, hw * 0.42, 0.008, 0.024, "door")
    for k in range(cnt):
        lx = -w / 2.0 + 0.008 + dw / 2.0 + k * (dw + 0.008)
        is_mid = sym == "hood_wall_cab" and (cnt == 1 or (cnt >= 3 and 0 < k < cnt - 1) or cnt == 2)
        z0_d = hood_lift if is_mid else 0.0
        if not is_mid and hood_lift > 0.0:
            part(f"SideDrop_{k}", lx, -0.008, hood_lift / 2.0, dw, d - 0.018, hood_lift, "walnut")
        bevel_door(part, f"WallDoor_{k}", lx, d / 2.0 - 0.010, z0_d + (h - z0_d) / 2.0, dw, h - z0_d - 0.008, k, cnt)


def build_tatami_suite_3d(part, cyl, sub, bevel_door, populate_vignettes, cnt: int, sym: str, w: float, d: float, h: float) -> None:
    """Build custom integrated SE tatami bed with real 3D plush pillows, tatami wardrobe & seamless study desk."""
    if sym == "tatami_wardrobe":
        t_h, niche_z1, top_t = 0.45, 0.88, 0.024
        ih = h - top_t
        part("BaseJoin", 0.0, 0.0, t_h / 2.0, w, d, t_h, "walnut")
        part("Col0Box", -w / 2.0 + (w / cnt) / 2.0, -0.012, t_h + (ih - t_h) / 2.0, w / cnt - 0.028, d - 0.026, ih - t_h, "walnut")
        part("TopCap", 0.0, 0.0, h - top_t / 2.0, w, d, top_t, "walnut")
        part("UpperBack", 0.0, -d / 2.0 + 0.012, t_h + (ih - t_h) / 2.0, w - 0.048, 0.024, ih - t_h, "walnut")
        for sgn in (-1.0, 1.0):
            part(f"Cheek_{int(sgn)}", sgn * (w / 2.0 - 0.012), 0.0, t_h + (ih - t_h) / 2.0, 0.024, d, ih - t_h, "walnut")
        dw = (w - 0.008 * (cnt + 1)) / cnt
        lx0 = -w / 2.0 + 0.008 + dw / 2.0
        part("ColDiv", -w / 2.0 + dw + 0.012, 0.0, t_h + (ih - t_h) / 2.0, 0.022, d - 0.028, ih - t_h, "walnut")
        bevel_door(part, "TallW_0", lx0, d / 2.0 - 0.012, t_h + (ih - t_h) / 2.0, dw, ih - t_h - 0.008, 0, cnt)
        nw = w - dw - 0.016
        nx = -w / 2.0 + dw + 0.016 + nw / 2.0
        part("NicheDeck", nx, 0.0, t_h + 0.012, nw - 0.028, d - 0.028, 0.024, "walnut")
        part("NicheTop", nx, 0.0, niche_z1, nw - 0.028, d - 0.028, 0.024, "walnut")
        part("NicheLED", nx, d * 0.16, niche_z1 - 0.014, nw - 0.08, 0.012, 0.006, "led_warm")
        populate_vignettes(part, cyl, sub, "TatNiche", nx, 0.02, t_h + 0.024, nw * 0.78, niche_z1 - t_h - 0.04, 0)
        part("UpCarcass", nx, -0.012, niche_z1 + 0.012 + (ih - niche_z1 - 0.012) / 2.0, nw - 0.028, d - 0.028, ih - niche_z1 - 0.012, "walnut")
        for k in range(1, cnt):
            lx = -w / 2.0 + 0.008 + dw / 2.0 + k * (dw + 0.008)
            bevel_door(part, f"UpW_{k}", lx, d / 2.0 - 0.012, niche_z1 + 0.012 + (ih - niche_z1 - 0.012) / 2.0, dw, ih - niche_z1 - 0.020, k, cnt)
        return

    if sym == "integrated_study_desk":
        part("LegL", -w / 2.0 + 0.018, 0.0, (h - 0.046) / 2.0, 0.036, d - 0.02, h - 0.046, "walnut")
        part("LegR", w / 2.0 - 0.018, 0.0, (h - 0.046) / 2.0, 0.036, d - 0.02, h - 0.046, "walnut")
        part("Modesty", 0.0, -d / 2.0 + 0.018, h * 0.56, w - 0.04, 0.024, h * 0.68, "walnut")
        part("DeskWainscot", 0.0, -d / 2.0 + 0.016, h + 0.18, w, 0.028, 0.36, "walnut")
        part("DeskTop", 0.0, 0.0, h - 0.023, w + 0.008, d, 0.046, "walnut")
        dw_d = (w - 0.084) / 2.0
        for idx_d, sgn in enumerate((-1.0, 1.0)):
            dx = sgn * (dw_d / 2.0 + 0.004)
            part(f"DrwFace_{idx_d}", dx, d / 2.0 - 0.014, h - 0.095, dw_d - 0.006, 0.022, 0.092, "door")
            part(f"DrwPull_{idx_d}", dx, d / 2.0 + 0.004, h - 0.095, 0.12, 0.014, 0.012, "brass")
        sub("DeskBk", "om_books_set_b", w * 0.28, -d * 0.18, h, 0.22, 0.17, 0.075, -0.18)
        return

    toe_h = 0.055
    body_h = h - toe_h - 0.032
    part("TatToe", 0.03, 0.0, toe_h / 2.0, w - 0.06, d - 0.02, toe_h, "dark_metal")
    part("TatToeLED", -w / 2.0 + 0.045, 0.0, toe_h + 0.004, 0.012, d - 0.08, 0.006, "led_warm")
    part("TatBody", 0.0, 0.0, toe_h + body_h / 2.0, w, d, body_h, "walnut")
    part("TatDeck", 0.0, 0.0, h - 0.016, w + 0.012, d, 0.032, "walnut")
    for kd in range(3):
        dy_c = -d / 2.0 + (kd + 0.5) * (d / 3.0)
        part(f"TatDrw_{kd}", -w / 2.0 - 0.006, dy_c, toe_h + body_h * 0.48, 0.020, d / 3.0 - 0.024, body_h * 0.84, "door")
        part(f"TatJGroove_{kd}", -w / 2.0 - 0.008, dy_c, toe_h + body_h * 0.92, 0.016, d / 3.0 - 0.024, 0.018, "dark_metal")

    hb_h = 0.67
    part("HeadBack", 0.0, -d / 2.0 + 0.016, h + hb_h / 2.0, w, 0.028, hb_h, "walnut")
    n_ch = max(5, int(round((w - 0.06) / 0.21)))
    cw = (w - 0.06) / n_ch
    for kc in range(n_ch):
        cx = -(w - 0.06) / 2.0 + (kc + 0.5) * cw
        part(f"HeadPad_{kc}", cx, -d / 2.0 + 0.044, h + (hb_h - 0.036) / 2.0, cw - 0.008, 0.038, hb_h - 0.036, "headboard")
    part("HeadCap", 0.0, -d / 2.0 + 0.034, h + hb_h - 0.018, w, 0.068, 0.036, "walnut")
    part("EastRail", w / 2.0 - 0.028, 0.04, h + 0.14, 0.048, d - 0.12, 0.28, "headboard")

    mw, md = w * 0.88, d * 0.90
    my = 0.02
    part("MattressBase", -0.02, my, h + 0.072, mw, md, 0.144, "fabric_white")
    part("DuvetMain", -0.02, my + md * 0.13, h + 0.168, mw + 0.024, md * 0.70, 0.058, "sofa")
    part("SheetCuff", -0.02, my - md * 0.21, h + 0.186, mw + 0.016, 0.24, 0.034, "fabric_white")
    part("FootThrow", -0.02, my + md * 0.35, h + 0.194, mw + 0.032, 0.44, 0.032, "rug_pile")
    for sgn, tag in ((-1.0, "L"), (1.0, "R")):
        px_p = -0.02 + sgn * (mw * 0.24)
        py_p = -d / 2.0 + 0.24
        if not sub(f"PilBack{tag}", "om_pillow_plush", px_p, py_p, h + 0.142, mw * 0.42, 0.34, 0.17, -0.05 * sgn, "fabric_white", keep_xy=False):
            part(f"Pillow{tag}_0", px_p, py_p, h + 0.18, mw * 0.38, 0.28, 0.07, "fabric_white")
        sub(f"PilFront{tag}", "om_pillow_plush", px_p, py_p + 0.19, h + 0.158, mw * 0.32, 0.26, 0.14, 0.06 * sgn, "rug_pile" if sgn > 0 else "sofa", keep_xy=False)


def build_vanity_mirror_cab_3d(part, cyl, sub, build_undermount_counter, w: float, d: float, h: float) -> None:
    """Build half-round fluted walnut vanity + recessed undermount basin + 3D brass faucet + backlit mirror cabinet."""
    ch = max(0.22, h - 0.08)
    part("VanToe", 0.0, -0.03, 0.05, w * 0.94, d * 0.88, 0.10, "dark_metal")
    part("VanityLow", 0.0, -0.01, 0.10 + (ch - 0.28) / 2.0, w * 0.98, d * 0.94, max(0.12, ch - 0.28), "walnut")
    part("VanApron", 0.0, d * 0.44, ch - 0.09, w * 0.98, 0.036, 0.18, "walnut")
    xs, idx_v = -w * 0.47, 0
    while xs <= w * 0.47:
        cyl(f"VanFlute_{idx_v}", xs, d * 0.47, 0.10 + (ch - 0.10) / 2.0, 0.011, ch - 0.11, "walnut")
        xs, idx_v = xs + 0.028, idx_v + 1

    sw_b, sd_b = min(0.50, w * 0.50), min(0.32, d * 0.52)
    build_undermount_counter(part, cyl, "Van", w, d, h, 0.08, 0.0, 0.03, sw_b, sd_b, "jade_marble")
    part("BasinSplash", 0.0, -d / 2.0 + 0.012, h + 0.06, w, 0.018, 0.12, "jade_marble")
    if not sub("VanFaucet", "om_faucet_basin", 0.0, -sd_b / 2.0 - 0.03, h, 0.15, 0.17, 0.21, 0.0, "brass"):
        cyl("VFaucetStem", 0.0, -d * 0.28, h + 0.09, 0.012, 0.18, "brass")

    mw, md, mh = w * 0.96, 0.155, 1.10
    mz0 = h + 0.24
    my_c, cub_h = -d / 2.0 + md / 2.0, 0.17
    part("MirCabBack", 0.0, -d / 2.0 + 0.010, mz0 + (mh - 0.022) / 2.0, mw - 0.04, 0.018, mh - 0.022, "walnut")
    for sgn in (-1.0, 1.0):
        part(f"MirCheek_{int(sgn)}", sgn * (mw / 2.0 - 0.011), my_c, mz0 + (mh - 0.022) / 2.0, 0.022, md, mh - 0.022, "walnut")
    part("MirBot", 0.0, my_c, mz0 + 0.011, mw - 0.02, md, 0.022, "walnut")
    part("MirMid", 0.0, my_c, mz0 + cub_h, mw - 0.02, md, 0.022, "walnut")
    part("MirTop", 0.0, my_c, mz0 + mh - 0.011, mw, md, 0.022, "walnut")
    part("MirTaskLED", 0.0, my_c + 0.02, mz0 - 0.003, mw - 0.08, 0.012, 0.006, "led_warm")
    part("MirCubDiv", 0.0, my_c, mz0 + cub_h / 2.0, 0.020, md - 0.02, cub_h - 0.02, "walnut")
    sub("MirVase", "om_vase_b", -mw * 0.24, my_c + 0.01, mz0 + 0.022, 0.08, 0.08, 0.12)
    for kb, (bx_f, br, bh_b, mk_b) in enumerate(((0.16, 0.022, 0.11, "brass"), (0.27, 0.016, 0.08, "ceramic"))):
        cyl(f"Bottle_{kb}", mw * bx_f, my_c + 0.01, mz0 + 0.022 + bh_b / 2.0, br, bh_b, mk_b)

    n_md = 3 if mw >= 1.22 else 2
    mdw = (mw - 0.006 * (n_md + 1)) / n_md
    dh_m = mh - cub_h - 0.032
    zc_m = mz0 + cub_h + 0.011 + dh_m / 2.0
    part("MirUpBox", 0.0, my_c - 0.012, zc_m, mw - 0.044, md - 0.028, dh_m, "walnut")
    for km in range(n_md):
        lx_m = -mw / 2.0 + 0.006 + mdw / 2.0 + km * (mdw + 0.006)
        part(f"MirDoorBack_{km}", lx_m, -d / 2.0 + md - 0.008, zc_m, mdw, 0.016, dh_m, "door")
        part(f"MirGlass_{km}", lx_m, -d / 2.0 + md + 0.003, zc_m, mdw - 0.006, 0.006, dh_m - 0.006, "mirror")
    for sgn, tag in ((-1.0, "L"), (1.0, "R")):
        part(f"MirLED_{tag}", sgn * (mw / 2.0 - 0.024), -d / 2.0 + md + 0.007, zc_m, 0.010, 0.005, dh_m - 0.03, "led_warm")
    for sgn, tag in ((-1.0, "Bot"), (1.0, "Top")):
        part(f"MirLED_{tag}", 0.0, -d / 2.0 + md + 0.007, zc_m + sgn * (dh_m / 2.0 - 0.020), mw - 0.04, 0.005, 0.010, "led_warm")
