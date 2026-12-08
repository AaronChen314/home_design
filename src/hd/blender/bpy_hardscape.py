"""Pure Blender (`bpy`/`bmesh`) double-eyelid stepped cove ceilings, monolithic counters, curtains, floor grooves & rugs.

ONLY imports Python stdlib, `bpy_bevel`, `bmesh`, and `bpy`; NEVER imports `hd` or `.venv` packages.
"""

from __future__ import annotations

import math

import bmesh  # type: ignore[import-not-found]
import bpy  # type: ignore[import-not-found]
import bpy_bevel  # type: ignore[import-not-found]
from bpy_bevel import bevel_mesh_object  # type: ignore[import-not-found]


def _extrude_rings(name: str, rings: list[list[list[float]]], z0_m: float, h_m: float, mat, *, weld: bool = False):
    if not rings or h_m <= 1e-4:
        return None
    bm_all = bmesh.new()
    if weld:
        for pts in rings:
            if len(pts) < 3:
                continue
            bm_p = bmesh.new()
            verts = [bm_p.verts.new((p[0] / 1000.0, p[1] / 1000.0, z0_m)) for p in pts]
            bmesh.ops.triangle_fill(bm_p, use_beauty=True, use_dissolve=False, edges=[bm_p.edges.new((verts[i], verts[(i + 1) % len(verts)])) for i in range(len(verts))])
            for f in bm_p.faces:
                if f.normal.z < 0.0:
                    f.normal_flip()
            if bm_p.faces:
                tmp = bpy.data.meshes.new(f"_t2d_{name}")
                bm_p.to_mesh(tmp)
                bm_all.from_mesh(tmp)
                bpy.data.meshes.remove(tmp)
            bm_p.free()
        if bm_all.faces:
            bmesh.ops.remove_doubles(bm_all, verts=bm_all.verts[:], dist=0.0004)
            ext = bmesh.ops.extrude_face_region(bm_all, geom=bm_all.faces[:])
            bmesh.ops.translate(bm_all, verts=[g for g in ext["geom"] if isinstance(g, bmesh.types.BMVert)], vec=(0.0, 0.0, h_m))
            bmesh.ops.recalc_face_normals(bm_all, faces=bm_all.faces[:])
    else:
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


def _polyline_wave_curtain(name: str, pts_mm: list[list[float]], z0_m: float, z1_m: float, amp_m: float, freq_m: float, thick_m: float, mat, cast_shadow: bool = True) -> object | None:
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
        for k in range((0 if i == 0 else 1), n_sub + 1):
            t = k / n_sub
            sampled.append((x0 + (x1 - x0) * t, y0 + (y1 - y0) * t, nx, ny, cum_d + seg_l * t))
        cum_d += seg_l

    if len(sampled) < 3:
        return None
    bm = bmesh.new()
    rows: list[list] = []
    n_z = 12
    for kz in range(n_z + 1):
        fz = kz / n_z
        zc, flare = z0_m + (z1_m - z0_m) * fz, 1.12 - 0.26 * fz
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
    if mat is not None:
        obj.data.materials.append(mat)
    if hasattr(obj, "visible_shadow"):
        obj.visible_shadow = bool(cast_shadow)
    bpy.context.collection.objects.link(obj)
    return obj


def _build_deep_downlight(rid: str, idx_d: int, dx: float, dy: float, z_sof: float, mats: dict[str, object], add_prim) -> None:
    """Build 3mm beveled annular micro-trim + open hollow dark baffle cup + 16mm recessed warm COB lens."""
    n_s = 24
    bm_t = bmesh.new()
    vo = [bm_t.verts.new((0.041 * math.cos(2 * math.pi * i / n_s), 0.041 * math.sin(2 * math.pi * i / n_s), -0.0015)) for i in range(n_s)]
    vi = [bm_t.verts.new((0.031 * math.cos(2 * math.pi * i / n_s), 0.031 * math.sin(2 * math.pi * i / n_s), -0.0015)) for i in range(n_s)]
    t_faces = [bm_t.faces.new((vo[i], vo[(i + 1) % n_s], vi[(i + 1) % n_s], vi[i])) for i in range(n_s)]
    ext_t = bmesh.ops.extrude_face_region(bm_t, geom=t_faces)
    bmesh.ops.translate(bm_t, verts=[g for g in ext_t["geom"] if isinstance(g, bmesh.types.BMVert)], vec=(0.0, 0.0, 0.003))
    bmesh.ops.recalc_face_normals(bm_t, faces=bm_t.faces[:])
    mt = bpy.data.meshes.new(f"Ceiling_{rid}_DLTrim_{idx_d}")
    bm_t.to_mesh(mt)
    bm_t.free()
    ot = bpy.data.objects.new(mt.name, mt)
    ot.location = (dx, dy, z_sof - 0.001)
    ot.data.materials.append(mats["door"])
    bpy.context.collection.objects.link(ot)
    bevel_mesh_object(ot, width_m=0.0008, segments=2)

    bm_c = bmesh.new()
    vb = [bm_c.verts.new((0.0315 * math.cos(2 * math.pi * i / n_s), 0.0315 * math.sin(2 * math.pi * i / n_s), -0.012)) for i in range(n_s)]
    vt = [bm_c.verts.new((0.022 * math.cos(2 * math.pi * i / n_s), 0.022 * math.sin(2 * math.pi * i / n_s), 0.012)) for i in range(n_s)]
    for i in range(n_s):
        bm_c.faces.new((vb[i], vb[(i + 1) % n_s], vt[(i + 1) % n_s], vt[i]))
    bm_c.faces.new(vt)
    bmesh.ops.solidify(bm_c, geom=bm_c.faces[:], thickness=0.002)
    bmesh.ops.recalc_face_normals(bm_c, faces=bm_c.faces[:])
    mc = bpy.data.meshes.new(f"Ceiling_{rid}_DLCup_{idx_d}")
    bm_c.to_mesh(mc)
    bm_c.free()
    for poly in mc.polygons:
        poly.use_smooth = abs(poly.normal.z) < 0.85
    oc = bpy.data.objects.new(mc.name, mc)
    oc.location = (dx, dy, z_sof + 0.012)
    oc.data.materials.append(mats["dark_metal"])
    bpy.context.collection.objects.link(oc)
    add_prim(f"Ceiling_{rid}_DLLens_{idx_d}", (dx, dy, z_sof + 0.019), (0.021, 0.021, 0.006), 0.0, mats["led_warm"], cyl=True)


def build_hardscape_3d(data: dict[str, object], mats: dict[str, object], add_prim) -> None:
    """Build double-eyelid stepped ceilings, deep curtain pockets, monolithic counters, curtains, tiles & rugs."""
    hs = data.get("hardscape")
    bpy_bevel.FUSED_COUNTER_IDS = set(hs.get("fused_counter_item_ids", [])) if isinstance(hs, dict) else set()  # type: ignore[attr-defined]
    if not isinstance(hs, dict):
        return

    # 1. Double-Eyelid Stepped Coffer Ceilings + 2D-Punched Downlight Apertures + Deep Shadow Curtain Pockets
    for c in hs.get("ceilings", []):  # type: ignore[union-attr]
        rid = str(c["room_id"])
        z_sof = float(c["soffit_z_mm"]) / 1000.0
        z_top = float(c["ceil_top_mm"]) / 1000.0
        z_cof = float(c["coffer_z_mm"]) / 1000.0
        dls_mm = c.get("downlights_mm", [])
        sof_obj = _extrude_rings(f"Ceiling_{rid}_Soffit", c["soffit_rings"], z_sof, max(0.04, z_top - z_sof), mats["wall"], weld=True)
        bevel_mesh_object(sof_obj, width_m=0.0025)
        if c.get("eye1_rings"):
            bevel_mesh_object(_extrude_rings(f"Ceiling_{rid}_Eye1", c["eye1_rings"], z_sof - 0.014, 0.014, mats["wall"], weld=True), width_m=0.0020)
        if c.get("eye2_rings"):
            bevel_mesh_object(_extrude_rings(f"Ceiling_{rid}_Eye2", c["eye2_rings"], z_sof - 0.028, 0.014, mats["wall"], weld=True), width_m=0.0020)
        cof_rings = c.get("coffer_rings") if "coffer_rings" in c else c.get("recess_rings")
        if cof_rings:
            bevel_mesh_object(_extrude_rings(f"Ceiling_{rid}_Coffer", cof_rings, z_cof, max(0.04, z_top - z_cof), mats["wall"], weld=True), width_m=0.0025)
            if c.get("baffle_rings") and z_cof - z_sof > 0.05:
                bevel_mesh_object(_extrude_rings(f"Ceiling_{rid}_CoveBaffle", c["baffle_rings"], z_sof + 0.024, 0.044, mats["wall"], weld=True), width_m=0.0020)
        if c.get("cove_lip_rings"):
            bevel_mesh_object(_extrude_rings(f"Ceiling_{rid}_CoveLip", c["cove_lip_rings"], z_sof, 0.024, mats["wall"], weld=True), width_m=0.0022)
        led_r = c.get("led_rings") or c.get("cove_lip_rings")
        if led_r:
            _extrude_rings(f"Ceiling_{rid}_CoveLED", led_r, z_sof + 0.028, 0.012, mats["led_warm"], weld=True)
        if c.get("vault_mould_rings"):
            bevel_mesh_object(_extrude_rings(f"Ceiling_{rid}_VaultMould", c["vault_mould_rings"], z_cof - 0.010, 0.010, mats["wall"], weld=True), width_m=0.0018)
        if c.get("pocket_rings"):
            _extrude_rings(f"Ceiling_{rid}_PocketTop", c["pocket_rings"], z_top - 0.015, 0.015, mats.get("wall_cap", mats["dark_metal"]), weld=True)
        if c.get("pocket_lip_rings"):
            bevel_mesh_object(_extrude_rings(f"Ceiling_{rid}_PocketLip", c["pocket_lip_rings"], z_sof - 0.004, max(0.04, z_top - z_sof + 0.004), mats["wall"], weld=True), width_m=0.0022, segments=2)
        if c.get("pelmet_led_rings"):
            _extrude_rings(f"Ceiling_{rid}_PelmetLED", c["pelmet_led_rings"], min(z_top - 0.035, z_sof + 0.075), 0.008, mats.get("alabaster", mats["led_warm"]), weld=True)

        for idx_d, (dx_mm, dy_mm) in enumerate(dls_mm):
            _build_deep_downlight(rid, idx_d, float(dx_mm) / 1000.0, float(dy_mm) / 1000.0, z_sof, mats, add_prim)

        slot = c.get("linear_slot")
        if isinstance(slot, list) and len(slot) >= 3:
            sx, sy, sl = float(slot[0]) / 1000.0, float(slot[1]) / 1000.0, float(slot[2]) / 1000.0
            along_y = bool(slot[3]) if len(slot) >= 4 else True
            w_x, w_y = (0.054, sl) if along_y else (sl, 0.054)
            add_prim(f"Ceiling_{rid}_LinTrack", (sx, sy, z_cof - 0.001), (w_x, w_y, 0.004), 0.0, mats.get("wall_cap", mats["dark_metal"]))
            for kl, off_l in enumerate((-0.025, -0.015, -0.005, 0.005, 0.015, 0.025)):
                lx_b, ly_b = (sx + off_l, sy) if along_y else (sx, sy + off_l)
                bx_s, by_s = (0.0032, sl - (0.0 if kl in {0, 5} else 0.016)) if along_y else (sl - (0.0 if kl in {0, 5} else 0.016), 0.0032)
                add_prim(f"Ceiling_{rid}_LinBlade_{kl}", (lx_b, ly_b, z_cof - 0.0025), (bx_s, by_s, 0.005), 0.0, mats["dark_metal"])

    # 2. Recessed Dual Track Rails + Center-Parted Translucent Sheer Voiles + Gathered Side Drape Curtains
    for idx_s, sp in enumerate(hs.get("curtain_spans", [])):  # type: ignore[union-attr]
        rid = str(sp["room_id"])
        z0, z1 = float(sp["z_bot_mm"]) / 1000.0, float(sp["z_top_mm"]) / 1000.0
        if sp.get("track_rings"):
            _extrude_rings(f"Ceiling_{rid}_Track_{idx_s}", sp["track_rings"], z1 - 0.001, 0.007, mats["dark_metal"])
        s_list = sp.get("sheer_list") or ([sp["sheer_pts"]] if sp.get("sheer_pts") else [])
        for ks, s_pts in enumerate(s_list):
            _polyline_wave_curtain(f"Obs_FullSheer_{rid}_{idx_s}_{ks}", s_pts, z0, z1, 0.024, 0.120, 0.0025, mats["sheer"])
        _polyline_wave_curtain(f"Obs_SideDrapeA_{rid}_{idx_s}", sp["drape_a_pts"], z0, z1, 0.046, 0.112, 0.006, mats["curtain"])
        _polyline_wave_curtain(f"Obs_SideDrapeB_{rid}_{idx_s}", sp["drape_b_pts"], z0, z1, 0.046, 0.112, 0.006, mats["curtain"])

    # 3. Stepped Architectural Skirting Baseboards + Bathroom Travertine Cladding
    by_room_sk: dict[str, list[list[list[float]]]] = {}
    for sk in hs.get("skirtings", []):  # type: ignore[union-attr]
        by_room_sk.setdefault(str(sk["room_id"]), []).append(sk["ring"])
    for rid, rings in by_room_sk.items():
        bevel_mesh_object(_extrude_rings(f"Obs_Skirting_{rid}", rings, 0.0, 0.062, mats["door"]), width_m=0.0020)
        bevel_mesh_object(_extrude_rings(f"Obs_SkirtCap_{rid}", rings, 0.062, 0.010, mats["walnut"]), width_m=0.0025)
    for bw in hs.get("bath_walls", []):  # type: ignore[union-attr]
        bevel_mesh_object(_extrude_rings(f"Obs_BathTile_{bw['room_id']}", bw["rings"], 0.003, float(bw["h_mm"]) / 1000.0 - 0.004, mats["wet_floor"]), width_m=0.0018)

    # 4. Physical 3D Floor Paving Panels & Thresholds
    for fp in hs.get("floor_panels", []):  # type: ignore[union-attr]
        rid = str(fp["room_id"])
        mk = "wet_floor" if fp["is_wet"] else "oak_floor"
        bevel_mesh_object(_extrude_rings(f"Floor_{rid}_Tiles", fp["tiles"], 0.0005, 0.0025, mats[mk]), width_m=0.0015)
    if hs.get("thresholds"):
        bevel_mesh_object(_extrude_rings("Floor_Thresholds", hs["thresholds"], 0.0005, 0.0045, mats["jade_marble"]), width_m=0.0020)  # type: ignore[arg-type]

    # 5. Sculpted Distressed Taupe Wool Area Rugs
    rb_mat, rp_mat = mats.get("rug_border", mats["curtain"]), mats.get("rug_pile", mats["sofa"])
    for rg in hs.get("rugs", []):  # type: ignore[union-attr]
        rg_id = str(rg["id"])
        bevel_mesh_object(_extrude_rings(f"Obs_RugBorder_{rg_id}", rg["outer"], 0.003, 0.006, rb_mat, weld=True), width_m=0.0025)
        bevel_mesh_object(_extrude_rings(f"Obs_RugPile_{rg_id}", rg["inner"], 0.009, 0.006, rp_mat, weld=True), width_m=0.0025)

    # 6. Monolithic Seamless L/U-Shaped Fused Stone Countertops (Zero Raised Backsplash Upstands)
    for fc in hs.get("fused_counters", []):  # type: ignore[union-attr]
        fc_id = str(fc["id"])
        z_top_m, thk_m = float(fc["z_top_mm"]) / 1000.0, float(fc.get("thick_mm", 36.0)) / 1000.0
        mk_c = mats.get(str(fc.get("mat", "jade_marble")), mats["jade_marble"])
        bevel_mesh_object(_extrude_rings(f"CounterMono_{fc_id}", fc["rings"], z_top_m - thk_m, thk_m, mk_c, weld=True), width_m=0.0022, segments=2, angle_deg=32.0)
