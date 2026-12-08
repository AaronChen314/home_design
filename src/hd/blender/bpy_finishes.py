"""Pure Blender architectural finishes: molded door leaves, brass hardware, sconces, centerpieces & greenery.

ONLY imports Python stdlib; NEVER imports `hd` or third-party `.venv` packages.
"""

from __future__ import annotations

import math


def _build_door_leaves_and_switches(data: dict[str, object], mats: dict[str, object], add_prim) -> None:
    """Add 44mm molded interior door leaves, brass lever handles, window handles & 86 switch plates."""
    wmap = {w["id"]: w for w in data.get("active_walls", [])}  # type: ignore[attr-defined]
    for op in data.get("active_openings", []):  # type: ignore[attr-defined]
        w = wmap.get(op["wall_id"])
        if w is None:
            continue
        sx, sy, ex, ey = w["start"][0], w["start"][1], w["end"][0], w["end"][1]
        wlen = math.hypot(ex - sx, ey - sy)
        if wlen < 1.0:
            continue
        ux, uy = (ex - sx) / wlen, (ey - sy) / wlen
        nx, ny = -uy, ux
        rz = math.atan2(uy, ux)
        ow, oh, osill = op["width_mm"] / 1000.0, op["height_mm"] / 1000.0, op.get("sill_mm", 0.0) / 1000.0
        wt = max(0.08, w.get("thickness_mm", 200.0) / 1000.0)
        cx = (sx + ux * (op["offset_mm"] + op["width_mm"] / 2.0)) / 1000.0
        cy = (sy + uy * (op["offset_mm"] + op["width_mm"] / 2.0)) / 1000.0
        oid, kind = str(op["id"]), str(op["kind"])

        if kind == "window" and ow >= 0.65:
            n_panes = max(1, int(round(ow / 0.78)))
            hz = max(osill + 0.36, min(osill + oh - 0.35, 1.16))
            for kp in range(1, n_panes):
                off = -ow / 2.0 + kp * (ow / n_panes)
                hx, hy = cx + ux * off + nx * 0.028, cy + uy * off + ny * 0.028
                add_prim(f"Obs_WinRos_{kp}_{oid}", (hx, hy, hz), (0.018, 0.014, 0.056), rz, mats["brass"])
                add_prim(f"Obs_WinLev_{kp}_{oid}", (hx + nx * 0.012, hy + ny * 0.012, hz - 0.038), (0.012, 0.022, 0.095), rz, mats["brass"])
        elif kind == "door" and 0.60 <= ow <= 1.25:
            lw, lt, lh = ow - 0.024, 0.044, oh - 0.014
            swing_sgn = -1.0 if str(op.get("swing", "")).endswith("right") else 1.0
            open_rad = swing_sgn * math.radians(8.0)
            hinge_x, hinge_y = cx - ux * (ow / 2.0 - 0.016), cy - uy * (ow / 2.0 - 0.016)
            leaf_ang = rz + open_rad
            lu_x, lu_y = math.cos(leaf_ang), math.sin(leaf_ang)
            ln_x, ln_y = -lu_y, lu_x
            lcx, lcy, lcz = hinge_x + lu_x * (lw / 2.0), hinge_y + lu_y * (lw / 2.0), osill + lh / 2.0 + 0.004

            add_prim(f"Obs_DoorLeaf_{oid}", (lcx, lcy, lcz), (lw, lt, lh), leaf_ang, mats["door"])
            pw = max(0.22, lw - 0.22)
            for ptag, pz_f, ph_f in (("UpP", 0.22, 0.44), ("LoP", -0.28, 0.26)):
                add_prim(f"Obs_Door{ptag}_{oid}", (lcx, lcy, lcz + lh * pz_f), (pw, lt + 0.010, lh * ph_f), leaf_ang, mats["door"])

            h_dist = lw - 0.075
            hx_b, hy_b = hinge_x + lu_x * h_dist, hinge_y + lu_y * h_dist
            for sgn_f, ftag in ((-1.0, "A"), (1.0, "B")):
                rx_p, ry_p = hx_b + ln_x * sgn_f * (lt / 2.0 + 0.005), hy_b + ln_y * sgn_f * (lt / 2.0 + 0.005)
                add_prim(f"Obs_DrRos{ftag}_{oid}", (rx_p, ry_p, 1.02), (0.026, 0.008, 0.026), leaf_ang, mats["brass"], cyl=True)
                lx_p = hx_b - lu_x * 0.048 + ln_x * sgn_f * (lt / 2.0 + 0.032)
                ly_p = hy_b - lu_y * 0.048 + ln_y * sgn_f * (lt / 2.0 + 0.032)
                add_prim(f"Obs_DrLev{ftag}_{oid}", (lx_p, ly_p, 1.02), (0.115, 0.016, 0.016), leaf_ang, mats["brass"])

            sw_off = ow / 2.0 + 0.14
            for sgn_w, wtag in ((-1.0, "SA"), (1.0, "SB")):
                sx_p = cx + ux * sw_off + nx * sgn_w * (wt / 2.0 + 0.005)
                sy_p = cy + uy * sw_off + ny * sgn_w * (wt / 2.0 + 0.005)
                add_prim(f"Obs_Switch{wtag}_{oid}", (sx_p, sy_p, 1.30), (0.086, 0.010, 0.086), rz, mats["brass"])


def _add_framed_gallery_art(add_prim, mats: dict[str, object], tag: str, loc: tuple[float, float, float], rot_z: float, aw: float, ah: float, mk_art: str = "gallery_art") -> None:
    c, s = math.cos(rot_z), math.sin(rot_z)
    add_prim(f"Obs_GalFrame_{tag}", loc, (aw, 0.026, ah), rot_z, mats["brass"])
    add_prim(f"Obs_GalMat_{tag}", (loc[0] - 0.006 * s, loc[1] + 0.006 * c, loc[2]), (aw - 0.032, 0.018, ah - 0.032), rot_z, mats["fabric_white"])
    add_prim(f"GalleryCanvas_{tag}", (loc[0] - 0.011 * s, loc[1] + 0.011 * c, loc[2]), (aw - 0.080, 0.014, ah - 0.080), rot_z, mats[mk_art])


def _add_pleated_wall_sconce(add_prim, mats: dict[str, object], tag: str, loc: tuple[float, float, float], rot_z: float) -> None:
    """Primitive fallback wall sconce used ONLY when `om_wall_sconce_pleated` asset is absent."""
    c, s = math.cos(rot_z), math.sin(rot_z)
    x0, y0, z0 = loc
    add_prim(f"Obs_ScPlate_{tag}", (x0, y0, z0), (0.085, 0.016, 0.14), rot_z, mats["brass"])
    sx, sy = x0 - 0.095 * s, y0 + 0.095 * c
    add_prim(f"Obs_ScArm_{tag}", (x0 - 0.05 * s, y0 + 0.05 * c, z0 - 0.02), (0.016, 0.095, 0.016), rot_z, mats["brass"])
    add_prim(f"Obs_ScStem_{tag}", (sx, sy, z0 + 0.04), (0.010, 0.010, 0.12), rot_z, mats["brass"], cyl=True)
    add_prim(f"Obs_ScShade_{tag}", (sx, sy, z0 + 0.12), (0.095, 0.095, 0.15), rot_z, mats["alabaster"], cyl=True)


def _pt_in_poly_and_edge_clear(px: float, py: float, poly: list[list[float]], min_edge_mm: float) -> bool:
    pts = list(poly[:-1]) if len(poly) >= 2 and poly[0] == poly[-1] else list(poly)
    if len(pts) < 3:
        return False
    inside = False
    n = len(pts)
    for i in range(n):
        x1, y1 = float(pts[i][0]), float(pts[i][1])
        x2, y2 = float(pts[(i + 1) % n][0]), float(pts[(i + 1) % n][1])
        if ((y1 > py) != (y2 > py)) and (px < (x2 - x1) * (py - y1) / (y2 - y1 + 1e-9) + x1):
            inside = not inside
        dx, dy = x2 - x1, y2 - y1
        l2 = dx * dx + dy * dy
        t = max(0.0, min(1.0, ((px - x1) * dx + (py - y1) * dy) / l2)) if l2 > 1e-6 else 0.0
        if math.hypot(px - (x1 + t * dx), py - (y1 + t * dy)) < min_edge_mm:
            return False
    return inside


def _place_living_olive_tree(data: dict[str, object], place_sub_asset) -> None:
    """Place `om_plant_olive_pot` in a sunny living-room corner only when >= 430mm collision-free clearance exists."""
    floor_boxes: list[tuple[float, float, float, float, float]] = []
    for it in data.get("items", []):  # type: ignore[attr-defined]
        tf = it.get("computed_transform")
        if tf is None or float(tf.get("z_mm", 0.0)) > 1200.0:
            continue
        sym_s = str(it.get("symbol") or "")
        if sym_s in {"curtain", "sheer"}:
            continue
        iw, idp = float(it["size_mm"][0]) * 0.5, float(it["size_mm"][1]) * 0.5
        ang = math.radians(float(tf.get("rot_deg", 0.0)))
        floor_boxes.append((float(tf["x_mm"]), float(tf["y_mm"]), iw, idp, ang))

    wmap = {w["id"]: w for w in data.get("active_walls", [])}  # type: ignore[attr-defined]
    doors: list[tuple[float, float]] = []
    windows: list[tuple[float, float]] = []
    for op in data.get("active_openings", []):  # type: ignore[attr-defined]
        w = wmap.get(op["wall_id"])
        if w is None:
            continue
        sx, sy, ex, ey = w["start"][0], w["start"][1], w["end"][0], w["end"][1]
        wl = max(1.0, math.hypot(ex - sx, ey - sy))
        mid = float(op["offset_mm"]) + float(op["width_mm"]) * 0.5
        ox, oy = sx + (ex - sx) / wl * mid, sy + (ey - sy) / wl * mid
        (windows if op["kind"] in {"window", "sliding_door"} else doors).append((ox, oy))

    for room in data.get("rooms", []):  # type: ignore[attr-defined]
        rid, rname = str(room["id"]), str(room.get("name", ""))
        if "客" not in rname and "living" not in rid:
            continue
        poly = room["polygon"]
        xs = [float(p[0]) for p in poly]
        ys = [float(p[1]) for p in poly]
        best_pt: tuple[float, float] | None = None
        best_win_d = 1e12
        gx = min(xs) + 520.0
        while gx <= max(xs) - 520.0:
            gy = min(ys) + 520.0
            while gy <= max(ys) - 520.0:
                if _pt_in_poly_and_edge_clear(gx, gy, poly, 440.0) and all(math.hypot(gx - dx, gy - dy) >= 1050.0 for dx, dy in doors):
                    ok = True
                    for ix, iy, hw, hd, ang in floor_boxes:
                        ca, sa = math.cos(-ang), math.sin(-ang)
                        lx = abs((gx - ix) * ca - (gy - iy) * sa) - hw
                        ly = abs((gx - ix) * sa + (gy - iy) * ca) - hd
                        if math.hypot(max(0.0, lx), max(0.0, ly)) + min(0.0, max(lx, ly)) < 430.0:
                            ok = False
                            break
                    if ok:
                        wd = min((math.hypot(gx - wx, gy - wy) for wx, wy in windows), default=0.0)
                        if wd < best_win_d:
                            best_win_d, best_pt = wd, (gx, gy)
                gy += 320.0
            gx += 320.0
        if best_pt is not None:
            place_sub_asset(f"OliveTree_{rid}", "om_plant_olive_pot", (best_pt[0] / 1000.0, best_pt[1] / 1000.0, 0.0), 0.35, (0.76, 0.76, 1.68))


def build_architectural_finishes_3d(data: dict[str, object], mats: dict[str, object], add_prim, place_sub_asset) -> None:
    """Add door leaves, chandeliers, library sconces, sofa cushions, NW plush bedding, florals & olive tree."""
    _build_door_leaves_and_switches(data, mats, add_prim)
    _place_living_olive_tree(data, place_sub_asset)

    for it in data.get("items", []):  # type: ignore[attr-defined]
        tf = it.get("computed_transform")
        if tf is None:
            continue
        iid, cat, name_s = str(it["id"]), str(it["category"]), str(it.get("name", ""))
        aid, sym = str(it.get("asset_id") or ""), str(it.get("symbol") or "")
        w, d, h = (float(v) / 1000.0 for v in it["size_mm"])
        px, py, pz = float(tf["x_mm"]) / 1000.0, float(tf["y_mm"]) / 1000.0, float(tf.get("z_mm", 0.0)) / 1000.0
        rz = math.radians(float(tf.get("rot_deg", 0.0)))
        c, s = math.cos(rz), math.sin(rz)

        def wpos(lx: float, ly: float, lz: float) -> tuple[float, float, float]:
            return (px + lx * c - ly * s, py + lx * s + ly * c, pz + lz)

        # 1. Dining Table: Pleated Round Chandelier Overhead + Tray, Books & Hydrangea Bouquet Centerpiece
        if aid == "om_dining_table_marble" or (cat == "table" and "餐桌" in name_s):
            add_prim(f"Ceiling_ChCanopy_{iid}", (px, py, 2.712), (0.075, 0.075, 0.018), 0.0, mats["brass"], cyl=True)
            add_prim(f"Ceiling_ChRod_{iid}", (px, py, 2.52), (0.010, 0.010, 0.38), 0.0, mats["brass"], cyl=True)
            if not place_sub_asset(f"Chand_{iid}", "om_chandelier_dining", (px, py, 2.02), 0.0, (0.82, 0.82, 0.44)):
                add_prim(f"Ceiling_ChRing_{iid}", (px, py, 2.12), (0.38, 0.38, 0.14), 0.0, mats["alabaster"], cyl=True)
            add_prim(f"Ceiling_ChGlow_{iid}", (px, py, 2.26), (0.11, 0.11, 0.08), 0.0, mats["alabaster"], cyl=True)
            place_sub_asset(f"DinTray_{iid}", "om_tray_decor", wpos(-0.14, 0.0, h), rz + 0.22, (0.38, 0.26, 0.055), mat_override=mats["brass"])
            place_sub_asset(f"DinBooks_{iid}", "om_books_set_b", wpos(-0.15, 0.0, h + 0.012), rz + 0.22, (0.23, 0.18, 0.085))
            place_sub_asset(f"DinFloral_{iid}", "om_floral_vase_hydrangea", wpos(0.15, 0.02, h), rz + 0.15, (0.32, 0.32, 0.40))

        # 2. Dining Sideboard Wall: Framed Gallery Plaster Relief Artworks + Lamp, Books & Hydrangea Bouquet
        elif "餐边柜" in name_s and h <= 1.15 and w >= 1.5:
            for sgn_a, atag, mk_a in ((-1.0, "L", "gallery_art"), (1.0, "R", "art_canvas")):
                _add_framed_gallery_art(add_prim, mats, f"{iid}_{atag}", wpos(sgn_a * (w * 0.24), -d / 2.0 + 0.020, 1.62), rz, min(0.74, w * 0.38), 0.94, mk_a)
            place_sub_asset(f"SbLamp_{iid}", "om_lamp_desk", wpos(w * 0.36, 0.0, h), rz, (0.22, 0.22, 0.34), mat_override=mats["brass"])
            place_sub_asset(f"SbBooks_{iid}", "om_books_set_b", wpos(-w * 0.34, 0.02, h), rz + 0.12, (0.24, 0.19, 0.085))
            place_sub_asset(f"SbFloral_{iid}", "om_floral_vase_hydrangea", wpos(-w * 0.14, 0.0, h), rz, (0.28, 0.28, 0.35))

        # 3. Living Salon 3-Seat Sofas: Pair of Piped Creased Throw Cushions (NO primitive SofaPlinth cube!)
        elif cat == "sofa" and max(w, d) >= 1.85:
            for sgn_p, ptag in ((-1.0, "L"), (1.0, "R")):
                place_sub_asset(
                    f"SofaCogPil{ptag}_{iid}",
                    "om_pillow_creased",
                    wpos(sgn_p * (w * 0.31), -0.04, 0.41),
                    rz - sgn_p * 0.30,
                    (0.45, 0.31, 0.23),
                    mat_override=mats["cognac"],
                    keep_xy=False,
                )

        # 4. Living Coffee Table & Tea Table Centerpieces
        elif iid == "desk_living" or "茶几" in name_s:
            if aid == "om_coffee_nested":
                place_sub_asset(f"CofTray_{iid}", "om_tray_decor", wpos(-0.20, 0.05, h), rz + 0.35, (0.32, 0.22, 0.055), mat_override=mats["warm_marble"])
                place_sub_asset(f"CofFloral_{iid}", "om_floral_vase_hydrangea", wpos(-0.04, -0.06, h), rz + 0.12, (0.28, 0.28, 0.36))
                place_sub_asset(f"CofBooks_{iid}", "om_books_set_b", wpos(0.26, 0.0, h * 0.878), rz - 0.22, (0.23, 0.18, 0.085))
            else:
                place_sub_asset(f"CofTray_{iid}", "om_tray_decor", wpos(-0.15, 0.03, h), rz + 0.35, (0.34, 0.24, 0.055), mat_override=mats["warm_marble"])
                place_sub_asset(f"CofFloral_{iid}", "om_floral_vase_hydrangea", wpos(0.04, 0.01, h), rz + 0.12, (0.30, 0.30, 0.38))
                place_sub_asset(f"CofBooks_{iid}", "om_books_set_b", wpos(0.22, -0.04, h), rz - 0.22, (0.23, 0.18, 0.085))
        elif iid in {"tea_table", "table_tea"} or "茶桌" in name_s or aid == "om_tea_table_round":
            place_sub_asset(f"TeaFloral_{iid}", "om_floral_vase_hydrangea", wpos(0.0, 0.0, h), rz + 0.2, (0.27, 0.27, 0.34))

        # 5. Master & NW Bedrooms: High-Poly Pleated Wall Sconces, Headboard Gallery Art & Tailored NW Bedding Asset
        elif cat == "bed" and sym != "tatami":
            sc_z = 1.54 if "master" in iid else 1.48
            for sgn_s, stag in ((-1.0, "L"), (1.0, "R")):
                sc_loc = wpos(sgn_s * (w / 2.0 + 0.32), -d / 2.0 + 0.072, sc_z - 0.18)
                if not place_sub_asset(f"Sconce_{iid}_{stag}", "om_wall_sconce_pleated", sc_loc, rz, (0.20, 0.14, 0.38), keep_xy=False):
                    _add_pleated_wall_sconce(add_prim, mats, f"{iid}_{stag}", wpos(sgn_s * (w / 2.0 + 0.32), -d / 2.0 + 0.03, sc_z), rz)
            art_z = 1.82 if "master" in iid else 1.68
            _add_framed_gallery_art(add_prim, mats, f"Bed_{iid}", wpos(0.0, -d / 2.0 + 0.025, art_z), rz, min(1.18, w * 0.68), 0.72, "gallery_art")
            if aid == "om_bed_nw_walnut":
                place_sub_asset(f"NWBedding_{iid}", "om_bedding_set_plush", wpos(0.0, 0.03, 0.27), rz, (w * 0.94, d * 0.91, 0.41), keep_xy=False)

        # 6. Study, Vanity Desks & Bathroom Vanity Countertops: Reading Lamps & Amber Apothecary Bottles
        elif (cat == "desk" and iid != "desk_living") or sym == "integrated_study_desk":
            lx_lamp = (w * 0.30) if sym == "integrated_study_desk" else (-w * 0.34)
            place_sub_asset(f"DeskLamp_{iid}", "om_lamp_desk", wpos(lx_lamp, -d * 0.20, h), rz, (0.20, 0.20, 0.31), mat_override=mats["brass"])
            if "梳妆" in name_s:
                place_sub_asset(f"VanDeskBottles_{iid}", "om_decor_bottles", wpos(w * 0.30, -d * 0.18, h), rz - 0.18, (0.16, 0.095, 0.145))
        elif cat == "sanitary" and any(k in name_s for k in ("浴室柜", "台盆柜", "洗漱")) and w >= 0.85:
            place_sub_asset(f"VanBottles_{iid}", "om_decor_bottles", wpos(w * 0.35, -0.04, h), rz - 0.15, (0.16, 0.095, 0.145))
