"""Pure Blender architectural finishes: molded door leaves, brass hardware, chandeliers, sconces, lamps & wall art.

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
            # Casement window cremone lever handles at mullions
            n_panes = max(1, int(round(ow / 0.78)))
            hz = max(osill + 0.36, min(osill + oh - 0.35, 1.16))
            for kp in range(1, n_panes):
                off = -ow / 2.0 + kp * (ow / n_panes)
                hx, hy = cx + ux * off + nx * 0.028, cy + uy * off + ny * 0.028
                add_prim(f"Obs_WinRos_{kp}_{oid}", (hx, hy, hz), (0.018, 0.014, 0.056), rz, mats["brass"])
                add_prim(f"Obs_WinLev_{kp}_{oid}", (hx + nx * 0.012, hy + ny * 0.012, hz - 0.038), (0.012, 0.022, 0.095), rz, mats["brass"])
        elif kind == "door" and 0.60 <= ow <= 1.25:
            lw, lt, lh = ow - 0.024, 0.044, oh - 0.014
            # Pivot hinged at start jamb, slightly ajar (10 deg) for natural spatial depth
            swing_sgn = -1.0 if str(op.get("swing", "")).endswith("right") else 1.0
            open_rad = swing_sgn * math.radians(8.0)
            hinge_x = cx - ux * (ow / 2.0 - 0.016)
            hinge_y = cy - uy * (ow / 2.0 - 0.016)
            leaf_ang = rz + open_rad
            lu_x, lu_y = math.cos(leaf_ang), math.sin(leaf_ang)
            ln_x, ln_y = -lu_y, lu_x
            lcx, lcy = hinge_x + lu_x * (lw / 2.0), hinge_y + lu_y * (lw / 2.0)
            lcz = osill + lh / 2.0 + 0.004

            add_prim(f"Obs_DoorLeaf_{oid}", (lcx, lcy, lcz), (lw, lt, lh), leaf_ang, mats["door"])
            # Upper & lower classic raised shaker mouldings on both faces of door leaf
            pw = max(0.22, lw - 0.22)
            for ptag, pz_f, ph_f in (("UpP", 0.22, 0.44), ("LoP", -0.28, 0.26)):
                add_prim(f"Obs_Door{ptag}_{oid}", (lcx, lcy, lcz + lh * pz_f), (pw, lt + 0.010, lh * ph_f), leaf_ang, mats["door"])

            # Double-sided Brushed-Brass escutcheon & horizontal lever handles at z=1020mm
            h_dist = lw - 0.075
            hx_b, hy_b = hinge_x + lu_x * h_dist, hinge_y + lu_y * h_dist
            for sgn_f, ftag in ((-1.0, "A"), (1.0, "B")):
                rx_p = hx_b + ln_x * sgn_f * (lt / 2.0 + 0.005)
                ry_p = hy_b + ln_y * sgn_f * (lt / 2.0 + 0.005)
                add_prim(f"Obs_DrRos{ftag}_{oid}", (rx_p, ry_p, 1.02), (0.026, 0.008, 0.026), leaf_ang, mats["brass"], cyl=True)
                lx_p = hx_b - lu_x * 0.048 + ln_x * sgn_f * (lt / 2.0 + 0.032)
                ly_p = hy_b - lu_y * 0.048 + ln_y * sgn_f * (lt / 2.0 + 0.032)
                add_prim(f"Obs_DrLev{ftag}_{oid}", (lx_p, ly_p, 1.02), (0.115, 0.016, 0.016), leaf_ang, mats["brass"])

            # Brushed-brass 86x86mm wall switch plates on both sides of latch jamb at z=1300mm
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
    """Build classic Old-Money brushed-brass & warm alabaster pleated wall sconce."""
    c, s = math.cos(rot_z), math.sin(rot_z)
    x0, y0, z0 = loc
    add_prim(f"Obs_ScPlate_{tag}", (x0, y0, z0), (0.085, 0.016, 0.14), rot_z, mats["brass"])
    sx, sy = x0 - 0.095 * s, y0 + 0.095 * c
    add_prim(f"Obs_ScArm_{tag}", (x0 - 0.05 * s, y0 + 0.05 * c, z0 - 0.02), (0.016, 0.095, 0.016), rot_z, mats["brass"])
    add_prim(f"Obs_ScStem_{tag}", (sx, sy, z0 + 0.04), (0.010, 0.010, 0.12), rot_z, mats["brass"], cyl=True)
    add_prim(f"Obs_ScShade_{tag}", (sx, sy, z0 + 0.12), (0.095, 0.095, 0.15), rot_z, mats["alabaster"], cyl=True)


def build_architectural_finishes_3d(data: dict[str, object], mats: dict[str, object], add_prim, place_sub_asset) -> None:
    """Add door leaves, chandeliers, sconces, desk lamps, gallery wall art, sofa leather trim & NW bedding."""
    _build_door_leaves_and_switches(data, mats, add_prim)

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

        # 1. Dining Table: Pleated Round Chandelier Overhead + Sculpted Ceramic Tray & Vase Centerpiece
        if aid == "om_dining_table_marble" or (cat == "table" and "餐桌" in name_s):
            add_prim(f"Ceiling_ChCanopy_{iid}", (px, py, 2.712), (0.075, 0.075, 0.018), 0.0, mats["brass"], cyl=True)
            add_prim(f"Ceiling_ChRod_{iid}", (px, py, 2.52), (0.010, 0.010, 0.38), 0.0, mats["brass"], cyl=True)
            if not place_sub_asset(f"Chand_{iid}", "om_chandelier_dining", (px, py, 2.02), 0.0, (0.82, 0.82, 0.44)):
                add_prim(f"Ceiling_ChRing_{iid}", (px, py, 2.12), (0.38, 0.38, 0.14), 0.0, mats["alabaster"], cyl=True)
            add_prim(f"Ceiling_ChGlow_{iid}", (px, py, 2.16), (0.24, 0.24, 0.10), 0.0, mats["alabaster"], cyl=True)
            place_sub_asset(f"DinTray_{iid}", "om_tray_decor", wpos(-0.08, 0.0, h), rz + 0.25, (0.36, 0.24, 0.06), mat_override=mats["brass"])
            place_sub_asset(f"DinVase_{iid}", "om_vase_a", wpos(0.14, 0.02, h), rz, (0.14, 0.14, 0.25))

        # 2. Dining Sideboard Wall: Curated Pair of Framed Gallery Plaster Relief Artworks
        elif "餐边柜" in name_s and h <= 1.15 and w >= 1.5:
            for sgn_a, atag, mk_a in ((-1.0, "L", "gallery_art"), (1.0, "R", "art_canvas")):
                _add_framed_gallery_art(add_prim, mats, f"{iid}_{atag}", wpos(sgn_a * (w * 0.24), -d / 2.0 + 0.020, 1.62), rz, min(0.74, w * 0.38), 0.94, mk_a)
            place_sub_asset(f"SbLamp_{iid}", "om_lamp_desk", wpos(w * 0.36, 0.0, h), rz, (0.22, 0.22, 0.34), mat_override=mats["brass"])
            place_sub_asset(f"SbBooks_{iid}", "om_books_set_b", wpos(-w * 0.32, 0.02, h), rz + 0.12, (0.24, 0.19, 0.08))

        # 3. Living Salon 3-Seat Sofas: Cognac Saddle-Leather Base Trim + Cognac Throw Cushions
        elif cat == "sofa" and max(w, d) >= 1.85:
            add_prim(f"SofaPlinth_{iid}", wpos(0.0, -0.02, 0.095), (w * 0.96, d * 0.88, 0.055), rz, mats["cognac"])
            for sgn_p, ptag in ((-1.0, "L"), (1.0, "R")):
                place_sub_asset(f"SofaCogPil{ptag}_{iid}", "om_pillow_plush", wpos(sgn_p * (w * 0.35), -0.06, 0.42), rz - sgn_p * 0.35, (0.44, 0.32, 0.22), mat_override=mats["cognac"], keep_xy=False)

        # 4. Living Coffee Table & Tea Table Centerpieces
        elif iid == "desk_living" or "茶几" in name_s:
            place_sub_asset(f"CofTray_{iid}", "om_tray_decor", wpos(-0.14, 0.04, h - 0.01), rz + 0.4, (0.34, 0.24, 0.06), mat_override=mats["warm_marble"])
            place_sub_asset(f"CofBooks_{iid}", "om_books_set_b", wpos(0.18, -0.06, h - 0.01), rz - 0.2, (0.22, 0.18, 0.075))
        elif iid == "tea_table":
            place_sub_asset(f"TeaVase_{iid}", "om_vase_b", wpos(0.0, 0.0, h), rz, (0.14, 0.14, 0.20))

        # 5. Master & NW Bedrooms: Wall Sconces, Headboard Gallery Art & Tailored NW Duvet/Throw
        elif cat == "bed" and sym != "tatami":
            sc_z = 1.54 if "master" in iid else 1.48
            for sgn_s, stag in ((-1.0, "L"), (1.0, "R")):
                _add_pleated_wall_sconce(add_prim, mats, f"{iid}_{stag}", wpos(sgn_s * (w / 2.0 + 0.32), -d / 2.0 + 0.03, sc_z), rz)
            art_z = 1.82 if "master" in iid else 1.68
            _add_framed_gallery_art(add_prim, mats, f"Bed_{iid}", wpos(0.0, -d / 2.0 + 0.025, art_z), rz, min(1.18, w * 0.68), 0.72, "gallery_art")
            if aid == "om_bed_nw_walnut":
                duv = add_prim(f"NWDuvet_{iid}", wpos(0.0, 0.22, 0.575), (w * 0.96, d * 0.66, 0.076), rz, mats["sofa"])
                cuf = add_prim(f"NWCuff_{iid}", wpos(0.0, -0.30, 0.618), (w * 0.95, 0.24, 0.036), rz, mats["fabric_white"])
                thr = add_prim(f"NWThrow_{iid}", wpos(0.0, 0.58, 0.616), (w * 0.99, 0.42, 0.040), rz, mats["cognac"])
                for soft_o in (duv, cuf, thr):
                    bev = soft_o.modifiers.new("SoftB", "BEVEL")
                    bev.width, bev.segments = 0.026, 3

        # 6. Study & Vanity Desks: Brushed-Brass Reading Table Lamp
        elif (cat == "desk" and iid != "desk_living") or sym == "integrated_study_desk":
            lx_lamp = (w * 0.30) if sym == "integrated_study_desk" else (-w * 0.34)
            place_sub_asset(f"DeskLamp_{iid}", "om_lamp_desk", wpos(lx_lamp, -d * 0.20, h), rz, (0.20, 0.20, 0.31), mat_override=mats["brass"])
