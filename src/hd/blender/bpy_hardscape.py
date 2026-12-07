"""Pure Blender (`bpy`/`bmesh`) double-eyelid stepped cove ceilings, pinch-pleat curtains, floor grooves & rugs.

ONLY imports Python stdlib, `bmesh`, and `bpy`; NEVER imports `hd` or `.venv` packages.
"""

from __future__ import annotations

import math

import bmesh  # type: ignore[import-not-found]
import bpy  # type: ignore[import-not-found]


def _extrude_rings(name: str, rings: list[list[list[float]]], z0_m: float, h_m: float, mat):
    if not rings or h_m <= 1e-4:
        return None
    bm_all = bmesh.new()
    for pts in rings:
        if len(pts) < 3:
            continue
        bm_p = bmesh.new()
        verts = [bm_p.verts.new((p[0] / 1000.0, p[1] / 1000.0, z0_m)) for p in pts]
        res = bmesh.ops.triangle_fill(bm_p, use_beauty=True, use_dissolve=False, edges=[bm_p.edges.new((verts[i], verts[(i + 1) % len(verts)])) for i in range(len(verts))])
        faces = [g for g in res.get("geom", []) if isinstance(g, bmesh.types.BMFace)]
        if faces:
            ext = bmesh.ops.extrude_face_region(bm_p, geom=faces)
            bmesh.ops.translate(bm_p, verts=[g for g in ext["geom"] if isinstance(g, bmesh.types.BMVert)], vec=(0.0, 0.0, h_m))
            bmesh.ops.recalc_face_normals(bm_p, faces=bm_p.faces[:])
            tmp = bpy.data.meshes.new(f"_t_{name}")
            bm_p.to_mesh(tmp)
            bm_all.from_mesh(tmp)
            bpy.data.meshes.remove(tmp)
        bm_p.free()
    mesh = bpy.data.meshes.new(name)
    bm_all.to_mesh(mesh)
    bm_all.free()
    obj = bpy.data.objects.new(name, mesh)
    if mat is not None:
        obj.data.materials.append(mat)
    bpy.context.collection.objects.link(obj)
    return obj


def _polyline_wave_curtain(name: str, pts_mm: list[list[float]], z0_m: float, z1_m: float, amp_m: float, freq_m: float, thick_m: float, mat) -> object | None:
    """Extrude a tailored dual-harmonic pinch-pleat curtain/sheer along straight or curved windows."""
    if len(pts_mm) < 2 or z1_m - z0_m <= 0.05:
        return None
    pts_m = [(p[0] / 1000.0, p[1] / 1000.0) for p in pts_mm]
    sampled: list[tuple[float, float, float, float, float]] = []
    cum_d = 0.0
    for i in range(len(pts_m) - 1):
        x0, y0 = pts_m[i]
        x1, y1 = pts_m[i + 1]
        seg_l = math.hypot(x1 - x0, y1 - y0)
        if seg_l < 1e-4:
            continue
        nx, ny = -(y1 - y0) / seg_l, (x1 - x0) / seg_l
        n_sub = max(3, int(math.ceil(seg_l / 0.016)))
        start_k = 0 if i == 0 else 1
        for k in range(start_k, n_sub + 1):
            t = k / n_sub
            sampled.append((x0 + (x1 - x0) * t, y0 + (y1 - y0) * t, nx, ny, cum_d + seg_l * t))
        cum_d += seg_l

    if len(sampled) < 3:
        return None
    bm = bmesh.new()
    rows: list[list] = []
    n_z = 5
    for kz in range(n_z + 1):
        fz = kz / n_z
        zc = z0_m + (z1_m - z0_m) * fz
        # Subtle natural flare toward bottom weighted hem (`1.12x` at floor vs `0.86x` at header)
        flare = 1.12 - 0.26 * fz
        r_verts = []
        for x, y, nx, ny, s_d in sampled:
            th = (s_d / freq_m) * 2.0 * math.pi
            w_off = amp_m * flare * (0.76 * math.sin(th) + 0.24 * math.sin(3.0 * th))
            r_verts.append(bm.verts.new((x + nx * w_off, y + ny * w_off, zc)))
        rows.append(r_verts)
    for kz in range(n_z):
        for i in range(len(sampled) - 1):
            bm.faces.new((rows[kz][i], rows[kz][i + 1], rows[kz + 1][i + 1], rows[kz + 1][i]))
    bmesh.ops.solidify(bm, geom=bm.faces[:], thickness=thick_m)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
    mesh = bpy.data.meshes.new(name)
    bm.to_mesh(mesh)
    bm.free()
    for poly in mesh.polygons:
        poly.use_smooth = True
    obj = bpy.data.objects.new(name, mesh)
    obj.data.materials.append(mat)
    if hasattr(obj, "visible_shadow"):
        obj.visible_shadow = False
    bpy.context.collection.objects.link(obj)
    return obj


def build_hardscape_3d(data: dict[str, object], mats: dict[str, object], add_prim) -> None:
    """Build double-eyelid stepped ceilings, baffled coves, louvered AC slots, curtains, tiles, rugs & skirting."""
    hs = data.get("hardscape")
    if not isinstance(hs, dict):
        return

    # 1. Double-Eyelid Stepped Coffer Ceilings + Concealed Baffle Cove + Louvered AC Diffuser
    for c in hs.get("ceilings", []):  # type: ignore[union-attr]
        rid = str(c["room_id"])
        z_sof = float(c["soffit_z_mm"]) / 1000.0
        z_top = float(c["ceil_top_mm"]) / 1000.0
        z_cof = float(c["coffer_z_mm"]) / 1000.0
        _extrude_rings(f"Ceiling_{rid}_Soffit", c["soffit_rings"], z_sof, max(0.04, z_top - z_sof), mats["wall"])
        if c.get("eye1_rings"):
            _extrude_rings(f"Ceiling_{rid}_Eye1", c["eye1_rings"], z_sof - 0.014, 0.014, mats["wall"])
        if c.get("eye2_rings"):
            _extrude_rings(f"Ceiling_{rid}_Eye2", c["eye2_rings"], z_sof - 0.028, 0.014, mats["wall"])
        if c.get("recess_rings"):
            _extrude_rings(f"Ceiling_{rid}_Coffer", c["recess_rings"], z_cof, max(0.04, z_top - z_cof), mats["wall"])
            # Vertical coffer drum liner closing z_sof -> z_cof cleanly
            if c.get("baffle_rings") and z_cof - z_sof > 0.05:
                _extrude_rings(f"Ceiling_{rid}_CoveBaffle", c["baffle_rings"], z_sof + 0.024, 0.044, mats["wall"])
        if c.get("cove_lip_rings"):
            _extrude_rings(f"Ceiling_{rid}_CoveLip", c["cove_lip_rings"], z_sof, 0.024, mats["wall"])
        led_r = c.get("led_rings") or c.get("cove_lip_rings")
        if led_r:
            _extrude_rings(f"Ceiling_{rid}_CoveLED", led_r, z_sof + 0.028, 0.012, mats["led_warm"])
        if c.get("vault_mould_rings"):
            _extrude_rings(f"Ceiling_{rid}_VaultMould", c["vault_mould_rings"], z_cof - 0.010, 0.010, mats["wall"])

        for idx_d, (dx_mm, dy_mm) in enumerate(c.get("downlights_mm", [])):
            dx, dy = float(dx_mm) / 1000.0, float(dy_mm) / 1000.0
            add_prim(f"Ceiling_{rid}_DLTrim_{idx_d}", (dx, dy, z_sof - 0.002), (0.046, 0.046, 0.006), 0.0, mats["door"], cyl=True)
            add_prim(f"Ceiling_{rid}_DLCup_{idx_d}", (dx, dy, z_sof - 0.005), (0.028, 0.028, 0.008), 0.0, mats["dark_metal"], cyl=True)
            add_prim(f"Ceiling_{rid}_DLLens_{idx_d}", (dx, dy, z_sof - 0.007), (0.015, 0.015, 0.006), 0.0, mats["led_warm"], cyl=True)

        slot = c.get("linear_slot")
        if isinstance(slot, list) and len(slot) >= 3:
            sx, sy, sl = float(slot[0]) / 1000.0, float(slot[1]) / 1000.0, float(slot[2]) / 1000.0
            along_y = bool(slot[3]) if len(slot) >= 4 else True
            w_x, w_y = (0.068, sl) if along_y else (sl, 0.068)
            add_prim(f"Ceiling_{rid}_LinTrack", (sx, sy, z_cof - 0.003), (w_x, w_y, 0.012), 0.0, mats["dark_metal"])
            for kl, off_l in enumerate((-0.018, 0.0, 0.018)):
                lx_b, ly_b = (sx + off_l, sy) if along_y else (sx, sy + off_l)
                bx_s, by_s = (0.005, sl - 0.024) if along_y else (sl - 0.024, 0.005)
                add_prim(f"Ceiling_{rid}_LinBlade_{kl}", (lx_b, ly_b, z_cof - 0.008), (bx_s, by_s, 0.008), 0.0, mats["brass"] if kl == 1 else mats["dark_metal"])

    # 2. Center-Parted Translucent Sheer Voiles + Gathered Side Drape Curtains
    for idx_s, sp in enumerate(hs.get("curtain_spans", [])):  # type: ignore[union-attr]
        rid = str(sp["room_id"])
        z0, z1 = float(sp["z_bot_mm"]) / 1000.0, float(sp["z_top_mm"]) / 1000.0
        s_list = sp.get("sheer_list") or ([sp["sheer_pts"]] if sp.get("sheer_pts") else [])
        for ks, s_pts in enumerate(s_list):
            _polyline_wave_curtain(f"Obs_FullSheer_{rid}_{idx_s}_{ks}", s_pts, z0, z1, 0.024, 0.120, 0.0025, mats["sheer"])
        _polyline_wave_curtain(f"Obs_SideDrapeA_{rid}_{idx_s}", sp["drape_a_pts"], z0, z1, 0.046, 0.112, 0.006, mats["curtain"])
        _polyline_wave_curtain(f"Obs_SideDrapeB_{rid}_{idx_s}", sp["drape_b_pts"], z0, z1, 0.046, 0.112, 0.006, mats["curtain"])

    # 3. Stepped Architectural Skirting Baseboards (60mm body + 12mm top ogee cap!)
    by_room_sk: dict[str, list[list[list[float]]]] = {}
    for sk in hs.get("skirtings", []):  # type: ignore[union-attr]
        by_room_sk.setdefault(str(sk["room_id"]), []).append(sk["ring"])
    for rid, rings in by_room_sk.items():
        _extrude_rings(f"Obs_Skirting_{rid}", rings, 0.0, 0.062, mats["door"])
        _extrude_rings(f"Obs_SkirtCap_{rid}", rings, 0.062, 0.010, mats["walnut"])

    # 3b. Roman Travertine Wall Cladding inside Bathrooms
    for bw in hs.get("bath_walls", []):  # type: ignore[union-attr]
        _extrude_rings(f"Obs_BathTile_{bw['room_id']}", bw["rings"], 0.003, float(bw["h_mm"]) / 1000.0 - 0.004, mats["wet_floor"])

    # 4. Physical 3D Floor Paving Panels
    for fp in hs.get("floor_panels", []):  # type: ignore[union-attr]
        rid = str(fp["room_id"])
        mk = "wet_floor" if fp["is_wet"] else "oak_floor"
        _extrude_rings(f"Floor_{rid}_Tiles", fp["tiles"], 0.0005, 0.0025, mats[mk])

    if hs.get("thresholds"):
        _extrude_rings("Floor_Thresholds", hs["thresholds"], 0.0005, 0.0045, mats["jade_marble"])  # type: ignore[arg-type]

    # 5. Sculpted Distressed Taupe Wool Area Rugs (border + plush inner pile)
    rb_mat = mats.get("rug_border", mats["curtain"])
    rp_mat = mats.get("rug_pile", mats["sofa"])
    for rg in hs.get("rugs", []):  # type: ignore[union-attr]
        rg_id = str(rg["id"])
        _extrude_rings(f"Obs_RugBorder_{rg_id}", rg["outer"], 0.003, 0.006, rb_mat)
        _extrude_rings(f"Obs_RugPile_{rg_id}", rg["inner"], 0.009, 0.006, rp_mat)
