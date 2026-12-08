"""Deterministic headless Blender high-poly soft-furnishing, art-book, greenery, luminaire & fixture builder.

Generates and registers 11 sculpted / cloth-simulated Old-Money soft, decor & sanitary assets into `assets_library/`
with both `<id>_norm.blend` (Zstd compressed) and `<id>_norm.glb`, plus 512px & 2x2 quad previews:
  1. om_bedding_set_plush      (bed,      1550x1950x320mm) — True 32+36-frame Cloth physics duvet & cognac throw
  2. om_pillow_creased         (decor,    460x320x240mm)   — True 34-frame Cloth pressure + gravity floor settling
  3. om_bay_cushion_piped      (decor,    1800x650x75mm)
  4. om_plant_olive_pot        (decor,    780x780x1680mm)  — Aged-taupe travertine/bronze urn + 640+ leaf canopy
  5. om_floral_vase_hydrangea  (decor,    340x340x420mm)
  6. om_wall_sconce_pleated    (lighting, 220x150x420mm)
  7. om_decor_bottles          (decor,    160x95x145mm)
  8. om_books_set_a            (decor,    280x190x225mm)   — Multi-material upright/leaning monographs + travertine/brass bookend
  9. om_books_set_b            (decor,    235x190x85mm)    — Multi-material coffee-table monograph stack + brass/travertine objet
 10. om_faucet_kitchen         (sanitary, 100x230x410mm)   — Brushed-brass pull-down spring gooseneck kitchen faucet (+Y forward)
 11. om_shower_set             (sanitary, 280x400x1150mm)  — Brushed-brass thermostatic rain-shower set (-Y wall, +Y horizontal Ø250 disc)

Usage:
  .venv/bin/python scripts/build_soft_assets.py
  .venv/bin/python scripts/build_soft_assets.py --only om_faucet_kitchen,om_shower_set
"""

from __future__ import annotations

import argparse
import json
import math
import random
import subprocess
import sys
import tempfile
from pathlib import Path


ASSET_SPECS: list[dict[str, object]] = [
    {
        "asset_id": "om_bedding_set_plush",
        "category": "bed",
        "size_mm": (1550.0, 1950.0, 320.0),
        "preserve_xy_aspect": False,
        "max_faces": 65000,
        "tags": ["verified", "old_money", "bed", "bedding", "duvet", "linen", "cashmere", "pillows"],
        "notes": "Cloth-simulated Old-Money bedding ensemble: collision mattress, 32-frame draped duvet, ivory cuff, 36-frame cascading cognac cashmere throw & 4 gravity-settled piped pillows",
    },
    {
        "asset_id": "om_pillow_creased",
        "category": "decor",
        "size_mm": (460.0, 320.0, 240.0),
        "preserve_xy_aspect": False,
        "max_faces": 32000,
        "tags": ["verified", "old_money", "decor", "pillow", "cushion", "piped", "boucle"],
        "notes": "34-frame Cloth pressure-inflated & gravity-settled throw cushion with flattened resting base, pinched corners, 5mm welt piping & natural creases",
    },
    {
        "asset_id": "om_bay_cushion_piped",
        "category": "decor",
        "size_mm": (1800.0, 650.0, 75.0),
        "preserve_xy_aspect": False,
        "max_faces": 36000,
        "tags": ["verified", "old_money", "decor", "cushion", "bay_window", "piped", "tufted"],
        "notes": "Tailored bay-window upholstered seat pad with double welt perimeter piping, French tufted dimples & soft corner creases",
    },
    {
        "asset_id": "om_plant_olive_pot",
        "category": "decor",
        "size_mm": (780.0, 780.0, 1680.0),
        "preserve_xy_aspect": True,
        "max_faces": 60000,
        "tags": ["verified", "old_money", "decor", "plant", "olive_tree", "travertine", "greenery"],
        "notes": "Architectural Mediterranean olive tree in fluted aged-taupe Roman travertine & antique-bronze artisan urn with moss/pebble soil & 640+ two-tone leaves",
    },
    {
        "asset_id": "om_floral_vase_hydrangea",
        "category": "decor",
        "size_mm": (340.0, 340.0, 420.0),
        "preserve_xy_aspect": True,
        "max_faces": 58000,
        "tags": ["verified", "old_money", "decor", "floral", "vase", "hydrangea", "rose", "bouquet"],
        "notes": "Sculpted 28-flute ceramic vessel holding lush Old-Money ivory hydrangea, English garden rose & olive foliage bouquet",
    },
    {
        "asset_id": "om_wall_sconce_pleated",
        "category": "lighting",
        "size_mm": (220.0, 150.0, 420.0),
        "preserve_xy_aspect": False,
        "max_faces": 30000,
        "tags": ["verified", "old_money", "lighting", "sconce", "brass", "alabaster", "pleated"],
        "notes": "Tiered Old-Money brushed-brass & warm translucent alabaster pleated architectural wall sconce",
    },
    {
        "asset_id": "om_decor_bottles",
        "category": "decor",
        "size_mm": (160.0, 95.0, 145.0),
        "preserve_xy_aspect": True,
        "max_faces": 28000,
        "tags": ["verified", "old_money", "decor", "bathroom", "vanity", "amber_glass", "apothecary", "brass"],
        "notes": "Curated trio of chamfered amber-glass apothecary pump/dropper bottles with brushed-brass caps on honed Calacatta stone tray",
    },
    {
        "asset_id": "om_books_set_a",
        "category": "decor",
        "size_mm": (280.0, 190.0, 225.0),
        "preserve_xy_aspect": True,
        "max_faces": 36000,
        "tags": ["verified", "old_money", "decor", "books", "art_books", "travertine", "brass", "bookend"],
        "notes": "Curated upright & leaning multi-material hardcover art monographs (olive linen, oatmeal cloth, espresso & cognac leather, brass foil spine bands) with honed travertine sphere & brass L-arch bookend",
    },
    {
        "asset_id": "om_books_set_b",
        "category": "decor",
        "size_mm": (235.0, 190.0, 85.0),
        "preserve_xy_aspect": True,
        "max_faces": 30000,
        "tags": ["verified", "old_money", "decor", "books", "coffee_table_books", "travertine", "brass"],
        "notes": "Stacked trio of large-format multi-material coffee-table art monographs (olive cloth, cognac leather, champagne linen with gilded brass foil inlays) crowned by brass sculptural ring & travertine weight",
    },
    {
        "asset_id": "om_faucet_kitchen",
        "category": "sanitary",
        "size_mm": (100.0, 230.0, 410.0),
        "preserve_xy_aspect": True,
        "max_faces": 34000,
        "tags": ["verified", "old_money", "sanitary", "faucet", "kitchen", "brass", "gooseneck"],
        "notes": "Brushed-brass architectural pull-down spring gooseneck kitchen mixer faucet (+Y forward spout reach, stepped Ø54mm deck escutcheon, +X single-lever mixer handle & magnetic docking arm)",
    },
    {
        "asset_id": "om_shower_set",
        "category": "sanitary",
        "size_mm": (280.0, 400.0, 1150.0),
        "preserve_xy_aspect": True,
        "max_faces": 42000,
        "tags": ["verified", "old_money", "sanitary", "shower", "rain_shower", "thermostatic", "brass"],
        "notes": "Unified brushed-brass architectural thermostatic rain-shower column: flush -Y wall rosettes, knurled horizontal mixer bar, Ø20mm riser, horizontal Ø250mm 72-nozzle rain disc (+Y) & hand-shower wand with catenary hose",
    },
]


# ============================================================================
# Headless Blender Worker Mode (`blender -b --factory-startup -P ... -- --generate-raw <dir> [only_csv]`)
# ============================================================================


def _run_blender_worker(raw_out_dir: Path, only_ids: set[str] | None = None) -> None:
    import bmesh  # type: ignore[import-not-found]
    import bpy  # type: ignore[import-not-found]
    from mathutils import Euler, Matrix, Vector  # type: ignore[import-not-found]

    raw_out_dir.mkdir(parents=True, exist_ok=True)

    def _want(aid: str) -> bool:
        return only_ids is None or aid in only_ids

    def _srgb_to_lin(c: float) -> float:
        return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4

    def _hex_rgba(hx: str, alpha: float = 1.0) -> tuple[float, float, float, float]:
        h = hx.lstrip("#")
        return (
            _srgb_to_lin(int(h[0:2], 16) / 255.0),
            _srgb_to_lin(int(h[2:4], 16) / 255.0),
            _srgb_to_lin(int(h[4:6], 16) / 255.0),
            alpha,
        )

    def _make_mat(
        name: str,
        hx: str,
        *,
        rough: float = 0.7,
        metallic: float = 0.0,
        sheen: float = 0.0,
        coat: float = 0.0,
        alpha: float = 1.0,
        transmission: float = 0.0,
        emit_hx: str = "",
        emit_strength: float = 0.0,
    ):
        mat = bpy.data.materials.get(name) or bpy.data.materials.new(name)
        mat.use_nodes = True
        rgba = _hex_rgba(hx, alpha)
        mat.diffuse_color = rgba
        mat.roughness = rough
        mat.metallic = metallic
        nt = mat.node_tree
        bsdf = next((n for n in nt.nodes if n.type == "BSDF_PRINCIPLED"), None)
        if bsdf is not None:
            bsdf.inputs["Base Color"].default_value = rgba
            bsdf.inputs["Roughness"].default_value = rough
            bsdf.inputs["Metallic"].default_value = metallic
            if "Alpha" in bsdf.inputs:
                bsdf.inputs["Alpha"].default_value = alpha
            if sheen > 0.0 and "Sheen Weight" in bsdf.inputs:
                bsdf.inputs["Sheen Weight"].default_value = sheen
                if "Sheen Roughness" in bsdf.inputs:
                    bsdf.inputs["Sheen Roughness"].default_value = 0.44
            if coat > 0.0 and "Coat Weight" in bsdf.inputs:
                bsdf.inputs["Coat Weight"].default_value = coat
                if "Coat Roughness" in bsdf.inputs:
                    bsdf.inputs["Coat Roughness"].default_value = 0.08
            if transmission > 0.0 and "Transmission Weight" in bsdf.inputs:
                bsdf.inputs["Transmission Weight"].default_value = transmission
                if "IOR" in bsdf.inputs:
                    bsdf.inputs["IOR"].default_value = 1.51
            if emit_strength > 0.0 and "Emission Strength" in bsdf.inputs:
                e_rgba = _hex_rgba(emit_hx or hx, 1.0)
                if "Emission Color" in bsdf.inputs:
                    bsdf.inputs["Emission Color"].default_value = e_rgba
                bsdf.inputs["Emission Strength"].default_value = emit_strength
        if alpha < 0.999 and hasattr(mat, "blend_method"):
            mat.blend_method = "BLEND"
        return mat

    def _new_obj(name: str, bm, mat) -> object:
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
        mesh = bpy.data.meshes.new(name)
        bm.to_mesh(mesh)
        bm.free()
        obj = bpy.data.objects.new(name, mesh)
        if mat is not None:
            obj.data.materials.append(mat)
        bpy.context.collection.objects.link(obj)
        return obj

    def _apply_subsurf(obj, levels: int = 1) -> None:
        bpy.ops.object.select_all(action="DESELECT")
        obj.select_set(True)
        bpy.context.view_layer.objects.active = obj
        sub = obj.modifiers.new("Sub", "SUBSURF")
        sub.levels = levels
        sub.render_levels = levels
        bpy.ops.object.modifier_apply(modifier=sub.name)

    def _apply_solidify(obj, thickness: float, offset: float = 1.0) -> None:
        bpy.ops.object.select_all(action="DESELECT")
        obj.select_set(True)
        bpy.context.view_layer.objects.active = obj
        sol = obj.modifiers.new("Sol", "SOLIDIFY")
        sol.thickness = thickness
        sol.offset = offset
        sol.use_even_offset = True
        sol.use_rim = True
        bpy.ops.object.modifier_apply(modifier=sol.name)

    def _add_collision_plane(name: str, loc: tuple[float, float, float], rot_x_deg: float = 0.0, size: float = 3.0) -> object:
        bm_c = bmesh.new()
        bmesh.ops.create_grid(bm_c, x_segments=8, y_segments=8, size=size)
        col_obj = _new_obj(name, bm_c, None)
        col_obj.location = loc
        col_obj.rotation_euler = (math.radians(rot_x_deg), 0.0, 0.0)
        col_obj.modifiers.new("Col", "COLLISION")
        col_obj.collision.thickness_outer = 0.0035
        col_obj.collision.thickness_inner = 0.010
        col_obj.collision.damping = 0.76
        col_obj.collision.cloth_friction = 18.0
        return col_obj

    def _bake_cloth_frames(obj, cm, frames: int) -> None:
        scn = bpy.context.scene
        scn.gravity = (0.0, 0.0, -9.81)
        scn.frame_start = 1
        scn.frame_end = frames
        if hasattr(cm, "point_cache") and cm.point_cache is not None:
            cm.point_cache.frame_start = 1
            cm.point_cache.frame_end = frames
        for f in range(1, frames + 1):
            scn.frame_set(f)
        dg = bpy.context.evaluated_depsgraph_get()
        ev = obj.evaluated_get(dg)
        baked_mesh = bpy.data.meshes.new_from_object(ev)
        obj.modifiers.remove(cm)
        old_mesh = obj.data
        obj.data = baked_mesh
        bpy.data.meshes.remove(old_mesh)
        scn.frame_set(1)

    def _apply_box_uvs_and_smooth(obj, rep_m: float = 0.45, angle_deg: float = 48.0) -> None:
        bpy.ops.object.select_all(action="DESELECT")
        obj.select_set(True)
        bpy.context.view_layer.objects.active = obj
        bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
        mesh = obj.data
        uv_layer = mesh.uv_layers.active or mesh.uv_layers.new(name="UVMap")
        verts = mesh.vertices
        for poly in mesh.polygons:
            n = poly.normal
            ax, ay, az = abs(n.x), abs(n.y), abs(n.z)
            mode = 2 if (az >= ax and az >= ay) else (1 if ay >= ax else 0)
            for l_idx in poly.loop_indices:
                co = verts[mesh.loops[l_idx].vertex_index].co
                if mode == 2:
                    uv_layer.data[l_idx].uv = (co.x / rep_m, co.y / rep_m)
                elif mode == 1:
                    uv_layer.data[l_idx].uv = (co.x / rep_m, co.z / rep_m)
                else:
                    uv_layer.data[l_idx].uv = (co.y / rep_m, co.z / rep_m)
        if hasattr(bpy.ops.object, "shade_smooth_by_angle"):
            bpy.ops.object.shade_smooth_by_angle(angle=math.radians(angle_deg), keep_sharp_edges=True)
        else:
            for p in mesh.polygons:
                p.use_smooth = True

    def _finalize_and_save(raw_path: Path, rep_m: float = 0.45, angle_deg: float = 48.0) -> None:
        meshes = [
            o for o in list(bpy.context.scene.objects)
            if o.type == "MESH" and not o.name.startswith("_Col_") and len(o.data.vertices) >= 3
        ]
        for extra in [o for o in list(bpy.data.objects) if o not in meshes]:
            bpy.data.objects.remove(extra, do_unlink=True)
        bpy.ops.object.select_all(action="DESELECT")
        for m in meshes:
            m.select_set(True)
        bpy.context.view_layer.objects.active = meshes[0]
        if len(meshes) > 1:
            bpy.ops.object.join()
        root = bpy.context.view_layer.objects.active
        root.name = raw_path.stem
        _apply_box_uvs_and_smooth(root, rep_m=rep_m, angle_deg=angle_deg)
        bpy.ops.wm.save_as_mainfile(filepath=str(raw_path.resolve()), compress=True)

    def _sweep_tube_bm(
        bm,
        pts: list[Vector],
        radii: list[float] | float,
        *,
        sides: int = 8,
        closed: bool = False,
        cap_ends: bool = False,
        mat_idx: int = 0,
    ) -> None:
        n = len(pts)
        if n < 2:
            return
        r_list = [float(radii)] * n if isinstance(radii, (int, float)) else list(radii)
        rings: list[list[object]] = []
        prev_nrm = Vector((0.0, 0.0, 1.0))
        for i, p in enumerate(pts):
            if closed:
                tan = (pts[(i + 1) % n] - pts[(i - 1) % n]).normalized()
            elif i == 0:
                tan = (pts[1] - pts[0]).normalized()
            elif i == n - 1:
                tan = (pts[-1] - pts[-2]).normalized()
            else:
                tan = (pts[i + 1] - pts[i - 1]).normalized()
            if tan.length < 1e-6:
                tan = Vector((0.0, 0.0, 1.0))
            nrm = prev_nrm - tan * prev_nrm.dot(tan)
            if nrm.length < 1e-4:
                ref = Vector((1.0, 0.0, 0.0)) if abs(tan.x) < 0.8 else Vector((0.0, 1.0, 0.0))
                nrm = tan.cross(ref)
            nrm.normalize()
            prev_nrm = nrm
            bino = tan.cross(nrm).normalized()
            rad = max(0.0004, r_list[i])
            ring = []
            for k in range(sides):
                ang = 2.0 * math.pi * k / sides
                off = (nrm * math.cos(ang) + bino * math.sin(ang)) * rad
                ring.append(bm.verts.new(p + off))
            rings.append(ring)

        seg_cnt = n if closed else (n - 1)
        for i in range(seg_cnt):
            r0, r1 = rings[i], rings[(i + 1) % n]
            for k in range(sides):
                k1 = (k + 1) % sides
                f = bm.faces.new((r0[k], r0[k1], r1[k1], r1[k]))
                f.material_index = mat_idx
        if cap_ends and not closed:
            f0 = bm.faces.new(list(reversed(rings[0])))
            f1 = bm.faces.new(rings[-1])
            f0.material_index = mat_idx
            f1.material_index = mat_idx

    def _lathe_profile_bm(
        bm,
        profile_rz: list[tuple[float, float]],
        *,
        segs: int = 48,
        flute_cnt: int = 0,
        flute_amp: float = 0.0,
        flute_z_range: tuple[float, float] = (0.0, 10.0),
        arc_rad: float = 2.0 * math.pi,
        start_ang: float = 0.0,
        mat_idx: int = 0,
    ) -> None:
        closed = abs(arc_rad - 2.0 * math.pi) < 1e-4
        cols = segs if closed else (segs + 1)
        rings: list[list[object]] = []
        for r, z in profile_rz:
            ring = []
            in_flute = flute_cnt > 0 and flute_z_range[0] <= z <= flute_z_range[1]
            zf = 1.0
            if in_flute:
                span = max(1e-4, flute_z_range[1] - flute_z_range[0])
                t = (z - flute_z_range[0]) / span
                zf = math.sin(math.pi * min(1.0, max(0.0, t))) ** 0.45
            for k in range(cols):
                u = k / float(segs)
                ang = start_ang + u * arc_rad
                dr = (flute_amp * zf * math.cos(flute_cnt * ang)) if in_flute else 0.0
                rr = max(0.0005, r + dr)
                ring.append(bm.verts.new((rr * math.cos(ang), rr * math.sin(ang), z)))
            rings.append(ring)

        for j in range(len(rings) - 1):
            r0, r1 = rings[j], rings[j + 1]
            for k in range(segs):
                k1 = (k + 1) % cols
                f = bm.faces.new((r0[k], r1[k], r1[k1], r0[k1]))
                f.material_index = mat_idx

    def _build_cloth_piped_pillow(
        name: str,
        width_m: float,
        height_m: float,
        pressure: float,
        tilt_back_deg: float,
        mat_body,
        mat_pipe,
        *,
        nx: int = 38,
        nz: int = 28,
        frames: int = 34,
        subsurf_levels: int = 1,
        chop_depth: float = 0.020,
        pipe_r: float = 0.0032,
        seed_phase: float = 0.0,
    ) -> object:
        """Inflate & gravity-settle a sewn 2-panel cushion onto a real COLLISION floor + backrest (34 frames)."""
        bm = bmesh.new()
        half_w, half_h, seam_t = width_m * 0.5, height_m * 0.5, 0.011
        top_grid: list[list[object]] = []
        bot_grid: list[list[object]] = []

        for j in range(nz + 1):
            vz = -half_h + height_m * (j / nz)
            t_row, b_row = [], []
            for i in range(nx + 1):
                vx = -half_w + width_m * (i / nx)
                on_border = i in (0, nx) or j in (0, nz)
                # Subtle initial cloth wrinkle perturbation so buckling creases nucleate naturally
                wr = 0.0022 * math.sin(vx * 28.0 + seed_phase) * math.cos(vz * 24.0 - seed_phase)
                if on_border:
                    v = bm.verts.new((vx, 0.0, vz))
                    t_row.append(v)
                    b_row.append(v)
                else:
                    t_row.append(bm.verts.new((vx, seam_t + wr, vz)))
                    b_row.append(bm.verts.new((vx, -seam_t + wr, vz)))
            top_grid.append(t_row)
            bot_grid.append(b_row)

        for j in range(nz):
            for i in range(nx):
                # Outward normals: top_grid (+Y) uses (+Z x +X = +Y); bot_grid (-Y) uses (+X x +Z = -Y)!
                bm.faces.new((top_grid[j][i], top_grid[j + 1][i], top_grid[j + 1][i + 1], top_grid[j][i + 1]))
                bm.faces.new((bot_grid[j][i], bot_grid[j][i + 1], bot_grid[j + 1][i + 1], bot_grid[j + 1][i]))

        bm.verts.ensure_lookup_table()
        seam_ring_verts = (
            [top_grid[0][i] for i in range(nx)]
            + [top_grid[j][nx] for j in range(nz)]
            + [top_grid[nz][i] for i in range(nx, 0, -1)]
            + [top_grid[j][0] for j in range(nz, 0, -1)]
        )
        seam_indices = [v.index for v in seam_ring_verts]
        hold_indices = [bot_grid[nz - 2][i].index for i in range(max(2, nx // 6), max(3, nx - nx // 6), 3)]

        # Pre-tilt envelope backward before physics so gravity settles bottom & lower back into V-pocket colliders!
        # Offset +2.0m above Z during isolated bake so pre-existing bed meshes at z~0.15m never interfere
        z_iso = 2.0
        tilt_rad = math.radians(tilt_back_deg)
        rot_pre = Euler((-tilt_rad, 0.0, 0.0), "XYZ").to_matrix().to_4x4()
        bmesh.ops.transform(bm, matrix=rot_pre, verts=bm.verts[:])
        min_z0 = min(v.co.z for v in bm.verts)
        bot_y0 = min(v.co.y for v in bm.verts if v.co.z - min_z0 < 0.012)
        for v in bm.verts:
            v.co.z += -min_z0 + 0.018 + z_iso
            v.co.y += -bot_y0 + 0.024

        obj = _new_obj(name, bm, mat_body)
        obj.data.materials.append(mat_pipe)
        vg_hold = obj.vertex_groups.new(name="UpperBackLean")
        vg_hold.add(hold_indices, 0.24, "REPLACE")

        # V-pocket colliders: horizontal floor (z=z_iso) + backrest tilted by -(90 - tilt_back_deg) (slopes up toward -Y!)
        col_floor = _add_collision_plane(f"_Col_PilFloor_{name}", (0.0, 0.0, z_iso), rot_x_deg=0.0, size=1.8)
        col_floor.collision.cloth_friction = 42.0
        col_back = _add_collision_plane(
            f"_Col_PilBack_{name}",
            (0.0, 0.0, z_iso),
            rot_x_deg=-(90.0 - tilt_back_deg),
            size=1.8,
        )
        col_back.collision.cloth_friction = 42.0

        cm = obj.modifiers.new("PillowCloth", "CLOTH")
        cs = cm.settings
        cs.quality = 8
        cs.mass = 0.018
        cs.vertex_group_mass = vg_hold.name
        cs.pin_stiffness = 0.16
        cs.use_pressure = True
        cs.uniform_pressure_force = pressure
        cs.effector_weights.gravity = 1.0
        cs.tension_stiffness = 12.0
        cs.compression_stiffness = 7.5
        cs.shear_stiffness = 6.0
        cs.bending_stiffness = 0.08
        cs.shrink_min = -0.028
        cs.air_damping = 1.8
        cm.collision_settings.use_collision = True
        cm.collision_settings.distance_min = 0.0035
        cm.collision_settings.use_self_collision = False

        _bake_cloth_frames(obj, cm, frames=frames)
        bpy.data.objects.remove(col_floor, do_unlink=True)
        bpy.data.objects.remove(col_back, do_unlink=True)

        # Refine Marvelous-Designer pinched upholstery ears & subtle designer karate-chop crown saddle
        verts = obj.data.vertices
        xs = [v.co.x for v in verts]
        ys = [v.co.y for v in verts]
        zs = [v.co.z for v in verts]
        cx_m = 0.5 * (min(xs) + max(xs))
        cy_m = 0.5 * (min(ys) + max(ys))
        min_z_b, max_z_b = min(zs), max(zs)
        hw = max(1e-4, (max(xs) - min(xs)) * 0.5)
        span_z = max(1e-4, max_z_b - min_z_b)
        seam_set = set(seam_indices)

        for v in verts:
            v.co.x -= cx_m
            v.co.y -= cy_m
            v.co.z -= min_z_b
            ux = max(-1.0, min(1.0, v.co.x / hw))
            fz = min(1.0, max(0.0, v.co.z / span_z))
            if fz > 0.66 and chop_depth > 0.0:
                chop = math.exp(-((ux / 0.44) ** 2)) * ((fz - 0.66) / 0.34) ** 1.7
                v.co.z -= chop_depth * chop
                v.co.y -= 0.008 * chop
            # Pinch 4 corner ears inward & crease radially along sewn seam
            for cx_s in (-1.0, 1.0):
                for cz_t in (0.04, 0.96):
                    cr_d = math.hypot(ux - cx_s, fz - cz_t)
                    if cr_d < 0.24:
                        p_f = (1.0 - cr_d / 0.24) ** 2.0
                        v.co.x -= cx_s * 0.0065 * p_f
                        if v.index not in seam_set:
                            ang_c = math.atan2(fz - cz_t, ux - cx_s)
                            v.co.y += 0.0024 * p_f * math.sin(7.0 * ang_c + seed_phase)

        mz_final = min(v.co.z for v in verts)
        for v in verts:
            v.co.z -= mz_final

        seam_pts = [verts[idx].co.copy() for idx in seam_indices]
        bm_all = bmesh.new()
        bm_all.from_mesh(obj.data)
        _sweep_tube_bm(bm_all, seam_pts, pipe_r, sides=8, closed=True, mat_idx=1)
        bmesh.ops.recalc_face_normals(bm_all, faces=bm_all.faces[:])
        bm_all.to_mesh(obj.data)
        bm_all.free()
        if subsurf_levels > 0:
            _apply_subsurf(obj, levels=subsurf_levels)
        return obj

    # ------------------------------------------------------------------------
    # 1. om_pillow_creased (460x320x240mm)
    # ------------------------------------------------------------------------
    def build_om_pillow_creased() -> None:
        bpy.ops.wm.read_factory_settings(use_empty=True)
        random.seed(101)
        m_body = _make_mat("Boucle_Linen_Cushion", "#EAE2D5", rough=0.86, sheen=0.76)
        m_pipe = _make_mat("Cushion_Welt_Piping", "#C4B39C", rough=0.80, sheen=0.68)
        _build_cloth_piped_pillow(
            "PillowCreased",
            width_m=0.46,
            height_m=0.33,
            pressure=3.8,
            tilt_back_deg=35.0,
            mat_body=m_body,
            mat_pipe=m_pipe,
            nx=40,
            nz=30,
            frames=34,
            subsurf_levels=1,
            chop_depth=0.018,
            pipe_r=0.0034,
            seed_phase=0.4,
        )
        _finalize_and_save(raw_out_dir / "om_pillow_creased.blend", rep_m=0.38, angle_deg=52.0)

    # ------------------------------------------------------------------------
    # 2. om_bay_cushion_piped (1800x650x75mm)
    # ------------------------------------------------------------------------
    def build_om_bay_cushion_piped() -> None:
        bpy.ops.wm.read_factory_settings(use_empty=True)
        random.seed(202)
        m_pad = _make_mat("Boucle_Bay_Upholstery", "#EAE2D5", rough=0.86, sheen=0.70)
        m_pipe = _make_mat("Bay_Welt_Piping", "#D8CCB9", rough=0.82, sheen=0.64)

        w, d, h = 1.80, 0.65, 0.075
        hw, hd = w * 0.5, d * 0.5
        cr = 0.026
        nx, ny, nz = 84, 34, 6
        bm = bmesh.new()

        tufts = [
            (-hw + w * (i + 0.5) / 6.0, -hd + d * (0.31 if r == 0 else 0.69))
            for r in range(2)
            for i in range(6)
        ]

        def _round_rect_clamp(px: float, py: float) -> tuple[float, float]:
            ix = max(-hw + cr, min(hw - cr, px))
            iy = max(-hd + cr, min(hd - cr, py))
            dx, dy = px - ix, py - iy
            dist = math.hypot(dx, dy)
            if dist > cr and dist > 1e-6:
                return (ix + dx * (cr / dist), iy + dy * (cr / dist))
            return (px, py)

        top_v, bot_v = [], []
        for j in range(ny + 1):
            vy0 = -hd + d * (j / ny)
            tr, br = [], []
            for i in range(nx + 1):
                vx0 = -hw + w * (i / nx)
                vx, vy = _round_rect_clamp(vx0, vy0)
                ex = min(1.0, max(0.0, (hw - abs(vx)) / 0.09))
                ey = min(1.0, max(0.0, (hd - abs(vy)) / 0.09))
                crown = 0.011 * (ex * ey) ** 0.55
                dimple, pleat = 0.0, 0.0
                for tx, ty in tufts:
                    dd = math.hypot(vx - tx, vy - ty)
                    if dd < 0.13:
                        ang = math.atan2(vy - ty, vx - tx)
                        t_u = 1.0 - dd / 0.13
                        dimple += 0.011 * (t_u ** 2.1)
                        pleat += 0.0018 * (t_u ** 1.4) * (1.0 - t_u * 0.5) * math.sin(6.0 * ang)
                edge_wave = 0.0014 * math.sin(vx * 17.0 + vy * 9.0) * (1.0 - ex * ey * 0.7)
                zt = (h - 0.011) + crown - dimple + pleat + edge_wave
                zb = 0.005 * (1.0 - (ex * ey) ** 0.4)
                tr.append(bm.verts.new((vx, vy, zt)))
                br.append(bm.verts.new((vx, vy, zb)))
            top_v.append(tr)
            bot_v.append(br)

        for j in range(ny):
            for i in range(nx):
                bm.faces.new((top_v[j][i], top_v[j][i + 1], top_v[j + 1][i + 1], top_v[j + 1][i]))
                bm.faces.new((bot_v[j][i], bot_v[j + 1][i], bot_v[j + 1][i + 1], bot_v[j][i + 1]))

        perim_top = (
            [top_v[0][i] for i in range(nx)]
            + [top_v[j][nx] for j in range(ny)]
            + [top_v[ny][i] for i in range(nx, 0, -1)]
            + [top_v[j][0] for j in range(ny, 0, -1)]
        )
        perim_bot = (
            [bot_v[0][i] for i in range(nx)]
            + [bot_v[j][nx] for j in range(ny)]
            + [bot_v[ny][i] for i in range(nx, 0, -1)]
            + [bot_v[j][0] for j in range(ny, 0, -1)]
        )
        n_p = len(perim_top)
        side_rings = [perim_bot]
        for kz in range(1, nz):
            fz = kz / float(nz)
            bulge = 0.0045 * math.sin(math.pi * fz)
            s_ring = []
            for kp in range(n_p):
                p0, p1 = perim_bot[kp].co, perim_top[kp].co
                mid = p0.lerp(p1, fz)
                out_dir = Vector((mid.x / max(1e-3, hw), mid.y / max(1e-3, hd), 0.0))
                if out_dir.length > 1e-5:
                    out_dir.normalize()
                creases = 0.0012 * math.sin(kp * 0.55) * math.sin(math.pi * fz)
                s_ring.append(bm.verts.new(mid + out_dir * (bulge + creases)))
            side_rings.append(s_ring)
        side_rings.append(perim_top)

        for kz in range(nz):
            r0, r1 = side_rings[kz], side_rings[kz + 1]
            for kp in range(n_p):
                kp1 = (kp + 1) % n_p
                bm.faces.new((r0[kp], r0[kp1], r1[kp1], r1[kp]))

        top_pipe_pts = [v.co.copy() + Vector((0.0, 0.0, 0.001)) for v in perim_top]
        bot_pipe_pts = [v.co.copy() + Vector((0.0, 0.0, 0.001)) for v in perim_bot]
        _sweep_tube_bm(bm, top_pipe_pts, 0.0028, sides=8, closed=True, mat_idx=1)
        _sweep_tube_bm(bm, bot_pipe_pts, 0.0028, sides=8, closed=True, mat_idx=1)

        for tx, ty in tufts:
            bm_btn = bmesh.new()
            bmesh.ops.create_uvsphere(bm_btn, u_segments=12, v_segments=8, radius=0.0085)
            for v in bm_btn.verts:
                v.co.z = v.co.z * 0.38 + (h - 0.011)
                v.co.x += tx
                v.co.y += ty
            for f in bm_btn.faces:
                f.material_index = 1
            tmp_m = bpy.data.meshes.new("_btn")
            bm_btn.to_mesh(tmp_m)
            bm_btn.free()
            bm.from_mesh(tmp_m)
            bpy.data.meshes.remove(tmp_m)

        obj = _new_obj("BayCushionPiped", bm, m_pad)
        obj.data.materials.append(m_pipe)
        _finalize_and_save(raw_out_dir / "om_bay_cushion_piped.blend", rep_m=0.44, angle_deg=50.0)

    # ------------------------------------------------------------------------
    # 3. om_bedding_set_plush (1550x1950x320mm) — True 32+36-frame CLOTH simulation!
    #    -Y = Headboard side (4 gravity-settled pillows + folded ivory sheet cuff)
    #    +Y = Foot of bed (cloth-simulated duvet overhang + 36-frame cascading cognac cashmere throw)
    # ------------------------------------------------------------------------
    def build_om_bedding_set_plush() -> None:
        bpy.ops.wm.read_factory_settings(use_empty=True)
        random.seed(303)

        m_matt = _make_mat("Warm_Linen_Mattress", "#E8E0D2", rough=0.84, sheen=0.65)
        m_duvet = _make_mat("Boucle_Cream_Duvet", "#EFE8DC", rough=0.86, sheen=0.76)
        m_sheet = _make_mat("Ivory_Cotton_Sheet", "#F8F5EE", rough=0.76, sheen=0.58)
        m_throw = _make_mat("Cognac_Cashmere_Throw", "#7D4525", rough=0.82, sheen=0.82)
        m_taupe = _make_mat("Warm_Taupe_Boucle", "#CFC1AE", rough=0.86, sheen=0.74)

        col_floor = _add_collision_plane("_Col_BedFloor", (0.0, 0.0, 0.002), rot_x_deg=0.0, size=3.4)

        # (A) Fitted Linen Collision Mattress Base (-0.72..+0.72 x -0.94..+0.90 x 0.004..0.142m)
        mw, md, mh = 1.44, 1.84, 0.138
        m_y0 = -0.02
        bm_m = bmesh.new()
        nx_m, ny_m, nz_m = 36, 44, 4
        cr_m = 0.052
        m_top, m_bot = [], []
        for j in range(ny_m + 1):
            vy0 = -md * 0.5 + md * (j / ny_m)
            tr, br = [], []
            for i in range(nx_m + 1):
                vx0 = -mw * 0.5 + mw * (i / nx_m)
                ix = max(-mw * 0.5 + cr_m, min(mw * 0.5 - cr_m, vx0))
                iy = max(-md * 0.5 + cr_m, min(md * 0.5 - cr_m, vy0))
                dx, dy = vx0 - ix, vy0 - iy
                dd = math.hypot(dx, dy)
                vx, vy = (ix + dx * cr_m / dd, iy + dy * cr_m / dd) if dd > cr_m else (vx0, vy0)
                ex = min(1.0, max(0.0, (mw * 0.5 - abs(vx)) / 0.11))
                ey = min(1.0, max(0.0, (md * 0.5 - abs(vy)) / 0.11))
                zt = mh + 0.009 * (ex * ey) ** 0.5
                tr.append(bm_m.verts.new((vx, vy + m_y0, zt)))
                br.append(bm_m.verts.new((vx, vy + m_y0, 0.004)))
            m_top.append(tr)
            m_bot.append(br)
        for j in range(ny_m):
            for i in range(nx_m):
                bm_m.faces.new((m_top[j][i], m_top[j][i + 1], m_top[j + 1][i + 1], m_top[j + 1][i]))
                bm_m.faces.new((m_bot[j][i], m_bot[j + 1][i], m_bot[j + 1][i + 1], m_bot[j][i + 1]))
        p_top = (
            [m_top[0][i] for i in range(nx_m)]
            + [m_top[j][nx_m] for j in range(ny_m)]
            + [m_top[ny_m][i] for i in range(nx_m, 0, -1)]
            + [m_top[j][0] for j in range(ny_m, 0, -1)]
        )
        p_bot = (
            [m_bot[0][i] for i in range(nx_m)]
            + [m_bot[j][nx_m] for j in range(ny_m)]
            + [m_bot[ny_m][i] for i in range(nx_m, 0, -1)]
            + [m_bot[j][0] for j in range(ny_m, 0, -1)]
        )
        n_pm = len(p_top)
        m_rings = [p_bot]
        for kz in range(1, nz_m):
            fz = kz / float(nz_m)
            ring_m = []
            for kp in range(n_pm):
                pt_m = p_bot[kp].co.lerp(p_top[kp].co, fz)
                ring_m.append(bm_m.verts.new(pt_m))
            m_rings.append(ring_m)
        m_rings.append(p_top)
        for kz in range(nz_m):
            r0, r1 = m_rings[kz], m_rings[kz + 1]
            for kp in range(n_pm):
                kp1 = (kp + 1) % n_pm
                bm_m.faces.new((r0[kp], r0[kp1], r1[kp1], r1[kp]))
        matt_obj = _new_obj("MattressBase", bm_m, m_matt)
        matt_obj.modifiers.new("MattCol", "COLLISION")
        matt_obj.collision.thickness_outer = 0.0045
        matt_obj.collision.thickness_inner = 0.012
        matt_obj.collision.damping = 0.78
        matt_obj.collision.cloth_friction = 22.0

        # (B) Stage 1 Physics: True 32-Frame Cloth-Simulated Draped Duvet Comforter
        nu_d, nv_d = 52, 48
        bm_d = bmesh.new()
        d_rows = []
        pin_duv_indices: list[int] = []
        y_d0, y_d1 = -0.34, 1.04
        x_dhw = 0.85
        for j in range(nv_d + 1):
            tv = j / float(nv_d)
            py = y_d0 + (y_d1 - y_d0) * tv
            row = []
            for i in range(nu_d + 1):
                uu = -1.0 + 2.0 * (i / float(nu_d))
                px = uu * x_dhw
                # Gentle pre-curve over mattress edges so cloth wraps smoothly without sharp crease bounce
                over_x = max(0.0, abs(px) - 0.70)
                over_y = max(0.0, py - 0.86)
                pre_drop = 0.24 * (over_x ** 1.4 + over_y ** 1.4)
                ripple0 = 0.004 * math.sin(px * 9.0 + py * 6.5) * math.cos(px * 5.0 - py * 8.0)
                pz = 0.156 + ripple0 - pre_drop
                v = bm_d.verts.new((px, py, pz))
                row.append(v)
            d_rows.append(row)
        for j in range(nv_d):
            for i in range(nu_d):
                bm_d.faces.new((d_rows[j][i], d_rows[j][i + 1], d_rows[j + 1][i + 1], d_rows[j + 1][i]))
        bm_d.verts.ensure_lookup_table()
        for i in range(nu_d + 1):
            if abs(-1.0 + 2.0 * (i / float(nu_d))) <= 0.74:
                pin_duv_indices.append(d_rows[0][i].index)

        duv_obj = _new_obj("PlushDuvet", bm_d, m_duvet)
        vg_duv = duv_obj.vertex_groups.new(name="DuvetHeadPin")
        vg_duv.add(pin_duv_indices, 0.75, "REPLACE")
        cm_d = duv_obj.modifiers.new("DuvetCloth", "CLOTH")
        cs_d = cm_d.settings
        cs_d.quality = 7
        cs_d.vertex_group_mass = vg_duv.name
        cs_d.pin_stiffness = 0.65
        cs_d.tension_stiffness = 13.0
        cs_d.compression_stiffness = 6.5
        cs_d.shear_stiffness = 5.5
        cs_d.bending_stiffness = 0.14
        cs_d.air_damping = 1.6
        cm_d.collision_settings.use_collision = True
        cm_d.collision_settings.distance_min = 0.0045
        cm_d.collision_settings.use_self_collision = True
        cm_d.collision_settings.self_distance_min = 0.003

        _bake_cloth_frames(duv_obj, cm_d, frames=32)

        # Add subtle down-baffle plush crown along baked normals, then outward Solidify + Subsurf
        duv_obj.data.update()
        for v in duv_obj.data.vertices:
            on_top = min(1.0, max(0.0, (0.72 - abs(v.co.x)) / 0.14)) * min(1.0, max(0.0, (0.86 - v.co.y) / 0.14))
            head_t = min(1.0, max(0.0, (v.co.y - (-0.34)) / 0.12))
            baffle = 0.0045 * abs(math.cos(v.co.x * 6.8)) ** 0.65 * abs(math.cos(v.co.y * 6.2)) ** 0.65
            v.co += v.normal * ((0.012 + baffle) * on_top * head_t)
            if v.co.z < 0.006:
                v.co.z = 0.006
        _apply_solidify(duv_obj, thickness=0.026, offset=1.0)
        _apply_subsurf(duv_obj, levels=1)

        # Turn baked PlushDuvet into a real COLLISION surface for the sheet cuff & cognac cashmere throw!
        duv_obj.modifiers.new("DuvetCol", "COLLISION")
        duv_obj.collision.thickness_outer = 0.0045
        duv_obj.collision.thickness_inner = 0.012
        duv_obj.collision.damping = 0.80
        duv_obj.collision.cloth_friction = 24.0

        # (C) Stage 2 Physics: 24-Frame Folded-Back Crisp Ivory Cotton Sheet Cuff over Duvet Head
        nu_c, nv_c = 46, 14
        bm_c = bmesh.new()
        c_rows = []
        c_pins: list[int] = []
        for j in range(nv_c + 1):
            tv = j / float(nv_c)
            py = -0.45 + 0.29 * tv
            row_c = []
            for i in range(nu_c + 1):
                uu = -1.0 + 2.0 * (i / float(nu_c))
                px = uu * 0.80
                over_x = max(0.0, abs(px) - 0.72)
                pz = 0.194 + 0.008 * math.sin(math.pi * tv) - 0.20 * (over_x ** 1.3)
                row_c.append(bm_c.verts.new((px, py, pz)))
            c_rows.append(row_c)
        for j in range(nv_c):
            for i in range(nu_c):
                bm_c.faces.new((c_rows[j][i], c_rows[j][i + 1], c_rows[j + 1][i + 1], c_rows[j + 1][i]))
        bm_c.verts.ensure_lookup_table()
        for i in range(nu_c + 1):
            if abs(-1.0 + 2.0 * (i / float(nu_c))) <= 0.72:
                c_pins.append(c_rows[0][i].index)
        cuff_obj = _new_obj("IvorySheetCuff", bm_c, m_sheet)
        vg_c = cuff_obj.vertex_groups.new(name="CuffPin")
        vg_c.add(c_pins, 0.55, "REPLACE")
        cm_c = cuff_obj.modifiers.new("CuffCloth", "CLOTH")
        cm_c.settings.quality = 6
        cm_c.settings.vertex_group_mass = vg_c.name
        cm_c.settings.pin_stiffness = 0.45
        cm_c.settings.tension_stiffness = 12.0
        cm_c.settings.compression_stiffness = 8.0
        cm_c.settings.shear_stiffness = 6.0
        cm_c.settings.bending_stiffness = 0.08
        cm_c.settings.air_damping = 1.6
        cm_c.collision_settings.use_collision = True
        cm_c.collision_settings.distance_min = 0.004
        _bake_cloth_frames(cuff_obj, cm_c, frames=24)
        _apply_solidify(cuff_obj, thickness=0.009, offset=1.0)
        _apply_subsurf(cuff_obj, levels=1)

        # (D) Stage 3 Physics: True 36-Frame Cascading Cognac Cashmere Throw Blanket (Silk/Cotton drape!)
        nu_t, nv_t = 66, 28
        bm_t = bmesh.new()
        t_rows = []
        t_pins: list[int] = []
        for j in range(nv_t + 1):
            tv = j / float(nv_t)
            row_t = []
            for i in range(nu_t + 1):
                uu = -1.0 + 2.0 * (i / float(nu_t))
                # Wide 1.84m cashmere throw angled diagonally across foot & cascading down BOTH sides + foot corner
                px = uu * 0.92
                diag_y = 0.34 + 0.56 * tv + 0.11 * uu + 0.025 * math.sin(uu * 3.8)
                # Pre-gathered accordion cashmere folds so cloth physics cascades into deep organic editorial pleats
                gather_z = 0.015 * math.sin(tv * 3.6 * math.pi + uu * 1.8) + 0.006 * math.cos(tv * 7.2 * math.pi - uu * 2.5)
                gather_y = -0.018 * tv * (1.0 - tv) * math.sin(uu * 3.0)
                over_side = max(0.0, abs(px) - 0.74)
                over_foot = max(0.0, diag_y - 0.88)
                pz = 0.214 + gather_z - 0.16 * (over_side ** 1.25 + over_foot ** 1.25)
                row_t.append(bm_t.verts.new((px, diag_y + gather_y, pz)))
            t_rows.append(row_t)
        for j in range(nv_t):
            for i in range(nu_t):
                bm_t.faces.new((t_rows[j][i], t_rows[j][i + 1], t_rows[j + 1][i + 1], t_rows[j + 1][i]))
        bm_t.verts.ensure_lookup_table()

        # Soft-pin 5 gentle gather anchor ridges on top of the bed so throw stays casually gathered while wings cascade freely
        for j_p in (6, 13, 20):
            for i_p in (16, 28, 40, 50):
                t_pins.append(t_rows[j_p][i_p].index)

        throw_obj = _new_obj("CognacCashmereThrow", bm_t, m_throw)
        vg_t = throw_obj.vertex_groups.new(name="ThrowGatherPin")
        vg_t.add(t_pins, 0.38, "REPLACE")
        cm_t = throw_obj.modifiers.new("ThrowCloth", "CLOTH")
        cs_t = cm_t.settings
        cs_t.quality = 8
        cs_t.vertex_group_mass = vg_t.name
        cs_t.pin_stiffness = 0.32
        cs_t.effector_weights.gravity = 1.0
        # Silk / soft Cashmere low bending stiffness for lush cascading self-folds
        cs_t.tension_stiffness = 7.5
        cs_t.compression_stiffness = 3.2
        cs_t.shear_stiffness = 2.8
        cs_t.bending_stiffness = 0.024
        cs_t.air_damping = 1.35
        cm_t.collision_settings.use_collision = True
        cm_t.collision_settings.distance_min = 0.0045
        cm_t.collision_settings.use_self_collision = True
        cm_t.collision_settings.self_distance_min = 0.0025

        _bake_cloth_frames(throw_obj, cm_t, frames=36)
        for v in throw_obj.data.vertices:
            if v.co.z < 0.008:
                v.co.z = 0.008
        _apply_solidify(throw_obj, thickness=0.0085, offset=1.0)
        _apply_subsurf(throw_obj, levels=1)

        # Clean up collision modifiers before building the 4 pillows so pillow physics only collides with its own rig
        matt_obj.modifiers.clear()
        duv_obj.modifiers.clear()
        bpy.data.objects.remove(col_floor, do_unlink=True)

        # (E) 4 Plump Gravity-Settled Cloth-Inflated Sleeping & Accent Pillows at Head (-Y)
        for sgn, ptag in ((-1.0, "L"), (1.0, "R")):
            p_back = _build_cloth_piped_pillow(
                f"SleepPillow_{ptag}",
                width_m=0.62,
                height_m=0.35,
                pressure=3.7,
                tilt_back_deg=44.0,
                mat_body=m_sheet,
                mat_pipe=m_matt,
                nx=30,
                nz=22,
                frames=30,
                subsurf_levels=0,
                chop_depth=0.012,
                pipe_r=0.0030,
                seed_phase=sgn * 0.7,
            )
            p_back.location = (sgn * 0.345, -0.73, 0.140)
            p_back.rotation_euler = (0.0, 0.0, -sgn * 0.045)

            p_front = _build_cloth_piped_pillow(
                f"AccentPillow_{ptag}",
                width_m=0.49,
                height_m=0.29,
                pressure=3.8,
                tilt_back_deg=34.0,
                mat_body=m_taupe if sgn < 0 else m_throw,
                mat_pipe=m_throw if sgn < 0 else m_taupe,
                nx=28,
                nz=20,
                frames=30,
                subsurf_levels=0,
                chop_depth=0.014,
                pipe_r=0.0030,
                seed_phase=sgn * 1.3,
            )
            p_front.location = (sgn * 0.325, -0.51, 0.152)
            p_front.rotation_euler = (0.0, 0.0, sgn * 0.065)

        _finalize_and_save(raw_out_dir / "om_bedding_set_plush.blend", rep_m=0.45, angle_deg=52.0)

    # ------------------------------------------------------------------------
    # 4. om_plant_olive_pot (780x780x1680mm)
    #    Fluted Aged-Taupe Roman Travertine & Antique-Bronze Artisan Urn + 640+ Leaf Asymmetric Canopy
    # ------------------------------------------------------------------------
    def build_om_plant_olive_pot() -> None:
        bpy.ops.wm.read_factory_settings(use_empty=True)
        random.seed(404)

        m_pot = _make_mat("Aged_Travertine_Planter", "#A69884", rough=0.78, coat=0.0)
        m_pot_dark = _make_mat("Aged_Travertine_Plinth_Planter", "#847765", rough=0.84, coat=0.0)
        m_bronze = _make_mat("Antique_Bronze_Planter_Rim", "#2B221C", rough=0.28, metallic=0.88)
        m_soil = _make_mat("Dark_Pebble_Soil", "#221C17", rough=0.66)
        m_moss = _make_mat("Forest_Moss_Soil", "#3A472A", rough=0.88, sheen=0.35)
        m_bark = _make_mat("Olive_Wood_Bark", "#554536", rough=0.86)
        m_leaf_top = _make_mat("Olive_Leaf_Sage", "#4C603E", rough=0.46, sheen=0.26)
        m_leaf_bot = _make_mat("Olive_Leaf_Silvery", "#88947B", rough=0.62, sheen=0.36)
        m_olive = _make_mat("Mediterranean_Olive_Fruit", "#3F4E31", rough=0.34, coat=0.35)

        bm = bmesh.new()

        # (A) Stepped Aged-Travertine Plinth Foot (mat_idx=1, darker mineral stone shadow base)
        plinth_prof = [
            (0.001, 0.000), (0.154, 0.000), (0.158, 0.016), (0.148, 0.024),
            (0.140, 0.040), (0.148, 0.052), (0.001, 0.052),
        ]
        _lathe_profile_bm(bm, plinth_prof, segs=64, mat_idx=1)

        # (B) Ribbed Aged-Taupe Roman Travertine Classical Belly Urn (32 deep carved vertical flutes, z=0.048..0.438m)
        urn_prof = [
            (0.142, 0.048), (0.178, 0.110), (0.214, 0.205), (0.226, 0.285),
            (0.212, 0.352), (0.194, 0.378), (0.194, 0.398), (0.218, 0.414),
            (0.222, 0.434), (0.208, 0.440), (0.188, 0.432), (0.182, 0.396), (0.001, 0.392),
        ]
        _lathe_profile_bm(
            bm, urn_prof, segs=96, flute_cnt=32, flute_amp=0.0068, flute_z_range=(0.068, 0.366), mat_idx=0
        )

        # (C) Forged Dark Antique-Bronze Neck Collar Band & Twin Classical Ring Handles (mat_idx=2)
        collar_prof = [
            (0.193, 0.374), (0.201, 0.378), (0.201, 0.398), (0.193, 0.402),
        ]
        _lathe_profile_bm(bm, collar_prof, segs=64, mat_idx=2)
        for sgn_h in (-1.0, 1.0):
            # Boss mount + hanging forged bronze ring on -X / +X flanks
            _sweep_tube_bm(
                bm,
                [Vector((sgn_h * 0.196, 0.0, 0.388)), Vector((sgn_h * 0.214, 0.0, 0.388))],
                [0.014, 0.011],
                sides=14,
                cap_ends=True,
                mat_idx=2,
            )
            ring_pts = [
                Vector((
                    sgn_h * (0.213 + 0.005 * math.sin(2.0 * math.pi * k / 24)),
                    0.028 * math.cos(2.0 * math.pi * k / 24),
                    0.362 + 0.028 * math.sin(2.0 * math.pi * k / 24),
                ))
                for k in range(24)
            ]
            _sweep_tube_bm(bm, ring_pts, 0.0046, sides=10, closed=True, mat_idx=2)

        # (D) Dark Espresso Pebble Soil & Organic Forest Moss Cushions (mat_idx=3 & mat_idx=4)
        for idx_p in range(56):
            rr = 0.174 * math.sqrt(random.random())
            ang = random.uniform(0.0, 2.0 * math.pi)
            px, py = rr * math.cos(ang), rr * math.sin(ang)
            is_moss = idx_p < 18
            pr = random.uniform(0.026, 0.044) if is_moss else random.uniform(0.012, 0.022)
            bm_p = bmesh.new()
            bmesh.ops.create_icosphere(bm_p, subdivisions=2 if is_moss else 1, radius=pr)
            rot_p = Euler((random.uniform(0, 3), random.uniform(0, 3), random.uniform(0, 3))).to_matrix()
            for v in bm_p.verts:
                v.co = rot_p @ Vector((v.co.x * 1.28, v.co.y * 1.05, v.co.z * (0.42 if is_moss else 0.52)))
                v.co += Vector((px, py, 0.398 + (0.016 * (1.0 - rr / 0.18))))
            for f in bm_p.faces:
                f.material_index = 4 if is_moss else 3
            tm = bpy.data.meshes.new("_peb")
            bm_p.to_mesh(tm)
            bm_p.free()
            bm.from_mesh(tm)
            bpy.data.meshes.remove(tm)

        # (E) Gnarled Bifurcating Multi-Stem Olive Trunk & Fuller Asymmetric Canopy (mat_idx=5)
        def _interp_curve(ctrl: list[Vector], steps: int) -> list[Vector]:
            out = []
            for s in range(steps + 1):
                t = s / float(steps)
                if len(ctrl) == 3:
                    p = ((1 - t) ** 2) * ctrl[0] + 2 * (1 - t) * t * ctrl[1] + (t ** 2) * ctrl[2]
                else:
                    p = (
                        ((1 - t) ** 3) * ctrl[0]
                        + 3 * ((1 - t) ** 2) * t * ctrl[1]
                        + 3 * (1 - t) * (t ** 2) * ctrl[2]
                        + (t ** 3) * ctrl[3]
                    )
                out.append(p)
            return out

        trunk_ctrl = [
            Vector((0.0, 0.0, 0.38)),
            Vector((0.036, -0.026, 0.54)),
            Vector((-0.030, 0.032, 0.70)),
            Vector((-0.008, 0.012, 0.84)),
        ]
        trunk_pts = _interp_curve(trunk_ctrl, 18)
        trunk_r = [0.044 * (1.0 - 0.42 * (i / 18.0)) + (0.010 if i < 3 else 0.0) for i in range(19)]
        _sweep_tube_bm(bm, trunk_pts, trunk_r, sides=10, cap_ends=True, mat_idx=5)

        # Secondary lower fork stem for fuller organic multi-trunk Mediterranean silhouette
        fork_ctrl = [
            trunk_pts[7],
            trunk_pts[7] + Vector((0.055, -0.035, 0.11)),
            trunk_pts[7] + Vector((0.095, -0.055, 0.24)),
        ]
        fork_pts = _interp_curve(fork_ctrl, 10)
        _sweep_tube_bm(bm, fork_pts, [0.024 * (1.0 - 0.45 * i / 10.0) for i in range(11)], sides=8, cap_ends=True, mat_idx=5)

        strand_pts = [
            trunk_pts[i] + Vector((0.013 * math.cos(i * 0.48), 0.013 * math.sin(i * 0.48), 0.0))
            for i in range(16)
        ]
        _sweep_tube_bm(bm, strand_pts, [0.017 * (1.0 - 0.5 * i / 15.0) for i in range(16)], sides=7, cap_ends=True, mat_idx=5)

        twig_segments: list[tuple[list[Vector], Vector]] = []
        # 11 asymmetric multi-tier primary boughs (lower wide skirt, mid fullness, off-center organic crown)
        primary_specs = [
            (fork_pts[-1], 0.18, 0.25, 1.06),
            (fork_pts[-1], 5.55, 0.24, 1.12),
            (trunk_pts[12], 2.05, 0.32, 1.14),
            (trunk_pts[13], 3.35, 0.33, 1.18),
            (trunk_pts[14], 4.55, 0.30, 1.24),
            (trunk_pts[15], 0.85, 0.31, 1.30),
            (trunk_pts[16], 1.68, 0.29, 1.40),
            (trunk_pts[16], 2.85, 0.28, 1.44),
            (trunk_pts[17], 4.05, 0.26, 1.48),
            (trunk_pts[18], 5.15, 0.24, 1.54),
            (trunk_pts[18], 0.45, 0.14, 1.63),
        ]
        for p0, az, spread, z_top in primary_specs:
            z0 = p0.z
            dir_xy = Vector((math.cos(az), math.sin(az), 0.0))
            p1 = p0 + dir_xy * (spread * 0.48) + Vector((0.0, 0.0, (z_top - z0) * 0.56))
            p2 = p0 + dir_xy * spread + Vector((0.0, 0.0, z_top - z0))
            b_pts = _interp_curve([p0, p1, p2], 12)
            _sweep_tube_bm(bm, b_pts, [0.019 * (1.0 - 0.58 * i / 12.0) for i in range(13)], sides=8, cap_ends=True, mat_idx=5)

            for k_sec in range(3):
                t_attach = 0.36 + 0.28 * k_sec
                s0 = b_pts[int(t_attach * 12)]
                s_az = az + (k_sec - 1) * 0.78 + random.uniform(-0.20, 0.20)
                s_len = random.uniform(0.14, 0.21)
                s_up = random.uniform(0.10, 0.22)
                s_dir = Vector((math.cos(s_az), math.sin(s_az), 0.0))
                s1 = s0 + s_dir * (s_len * 0.55) + Vector((0.0, 0.0, s_up * 0.65))
                s2 = s0 + s_dir * s_len + Vector((0.0, 0.0, s_up))
                s_pts = _interp_curve([s0, s1, s2], 8)
                _sweep_tube_bm(bm, s_pts, [0.0075 * (1.0 - 0.62 * i / 8.0) for i in range(9)], sides=6, cap_ends=True, mat_idx=5)
                twig_segments.append((s_pts, s_dir))

                for sgn_t in (-1.0, 1.0):
                    t0 = s_pts[random.randint(3, 6)]
                    t_az = s_az + sgn_t * random.uniform(0.48, 0.88)
                    t_len = random.uniform(0.09, 0.15)
                    t_up = random.uniform(0.03, 0.14)
                    t_dir = Vector((math.cos(t_az), math.sin(t_az), 0.0))
                    t1 = t0 + t_dir * (t_len * 0.5) + Vector((0.0, 0.0, t_up * 0.65))
                    t2 = t0 + t_dir * t_len + Vector((0.0, 0.0, t_up - 0.018))
                    t_pts = _interp_curve([t0, t1, t2], 6)
                    _sweep_tube_bm(bm, t_pts, [0.0038 * (1.0 - 0.55 * i / 6.0) for i in range(7)], sides=5, cap_ends=True, mat_idx=5)
                    twig_segments.append((t_pts, t_dir))

        # (F) 640+ Curved Two-Tone 3D Lanceolate Olive Leaves (mat_idx=6 & 7) + Olive Fruits (mat_idx=8)
        def _add_olive_leaf(origin: Vector, dir_vec: Vector, roll_ang: float, length_m: float) -> None:
            fwd = dir_vec.normalized()
            up_ref = Vector((0.0, 0.0, 1.0)) if abs(fwd.z) < 0.92 else Vector((1.0, 0.0, 0.0))
            side = fwd.cross(up_ref).normalized()
            up = side.cross(fwd).normalized()
            cs_r, sn_r = math.cos(roll_ang), math.sin(roll_ang)
            side_r = (side * cs_r + up * sn_r).normalized()
            up_r = (-side * sn_r + up * cs_r).normalized()

            w_max = length_m * 0.22
            thk = 0.0009
            stations = [(0.0, 0.0010, 0.0), (0.28, w_max * 0.84, 0.0048), (0.64, w_max, 0.0058), (1.0, 0.0005, -0.0032)]
            top_ring, bot_ring = [], []
            for st_u, hw_s, arch_z in stations:
                c_pt = origin + fwd * (length_m * st_u) + up_r * arch_z
                if hw_s < 0.0015:
                    vt = bm.verts.new(c_pt + up_r * (thk * 0.5))
                    vb = bm.verts.new(c_pt - up_r * (thk * 0.5))
                    top_ring.append((vt, vt, vt))
                    bot_ring.append((vb, vb, vb))
                else:
                    vl_t = bm.verts.new(c_pt - side_r * hw_s + up_r * (thk * 0.5 + 0.0014))
                    vm_t = bm.verts.new(c_pt + up_r * (thk * 0.6))
                    vr_t = bm.verts.new(c_pt + side_r * hw_s + up_r * (thk * 0.5 + 0.0014))
                    vl_b = bm.verts.new(c_pt - side_r * hw_s - up_r * (thk * 0.5 - 0.0014))
                    vm_b = bm.verts.new(c_pt - up_r * (thk * 0.7))
                    vr_b = bm.verts.new(c_pt + side_r * hw_s - up_r * (thk * 0.5 - 0.0014))
                    top_ring.append((vl_t, vm_t, vr_t))
                    bot_ring.append((vl_b, vm_b, vr_b))

            for s_i in range(len(stations) - 1):
                t0, t1 = top_ring[s_i], top_ring[s_i + 1]
                b0, b1 = bot_ring[s_i], bot_ring[s_i + 1]
                if s_i == 0:
                    for tri, mi in (
                        ((t0[1], t1[2], t1[1]), 6),
                        ((t0[1], t1[1], t1[0]), 6),
                        ((b0[1], b1[1], b1[2]), 7),
                        ((b0[1], b1[0], b1[1]), 7),
                    ):
                        f = bm.faces.new(tri)
                        f.material_index = mi
                elif s_i == len(stations) - 2:
                    for tri, mi in (
                        ((t0[0], t0[1], t1[1]), 6),
                        ((t0[1], t0[2], t1[1]), 6),
                        ((b0[1], b0[0], b1[1]), 7),
                        ((b0[2], b0[1], b1[1]), 7),
                    ):
                        f = bm.faces.new(tri)
                        f.material_index = mi
                else:
                    for quad, mi in (
                        ((t0[0], t0[1], t1[1], t1[0]), 6),
                        ((t0[1], t0[2], t1[2], t1[1]), 6),
                        ((b0[1], b0[0], b1[0], b1[1]), 7),
                        ((b0[2], b0[1], b1[1], b1[2]), 7),
                    ):
                        f = bm.faces.new(quad)
                        f.material_index = mi

        leaf_count = 0
        for idx_tw, (pts, _) in enumerate(twig_segments):
            n_nodes = 5 if len(pts) >= 8 else 4
            for kn in range(1, n_nodes + 1):
                frac = kn / float(n_nodes + 0.3)
                p_idx = min(len(pts) - 2, max(0, int(frac * (len(pts) - 1))))
                node_p = pts[p_idx].lerp(pts[p_idx + 1], 0.5)
                tan = (pts[p_idx + 1] - pts[p_idx]).normalized()
                perp = tan.cross(Vector((0.0, 0.0, 1.0)))
                if perp.length < 1e-4:
                    perp = Vector((1.0, 0.0, 0.0))
                perp.normalize()
                if kn % 2 == 1:
                    perp = tan.cross(perp).normalized()
                for sgn_l in (-1.0, 1.0):
                    ldir = (tan * 0.60 + perp * (sgn_l * 0.80) + Vector((0.0, 0.0, random.uniform(-0.20, 0.32)))).normalized()
                    _add_olive_leaf(
                        node_p + perp * (sgn_l * 0.003),
                        ldir,
                        roll_ang=random.uniform(-0.48, 0.48),
                        length_m=random.uniform(0.060, 0.082),
                    )
                    leaf_count += 1
            tip = pts[-1]
            tip_tan = (pts[-1] - pts[-2]).normalized()
            for sgn_tip in (-0.35, 0.35):
                t_dir = (tip_tan + Vector((sgn_tip, -sgn_tip * 0.6, 0.14))).normalized()
                _add_olive_leaf(tip, t_dir, random.uniform(-0.3, 0.3), random.uniform(0.052, 0.068))
                leaf_count += 1

            if idx_tw % 4 == 0:
                bm_o = bmesh.new()
                bmesh.ops.create_uvsphere(bm_o, u_segments=10, v_segments=7, radius=0.008)
                op = pts[len(pts) // 2] - Vector((0.0, 0.0, 0.010))
                for v in bm_o.verts:
                    v.co.z *= 1.34
                    v.co += op
                for f in bm_o.faces:
                    f.material_index = 8
                tm = bpy.data.meshes.new("_olv")
                bm_o.to_mesh(tm)
                bm_o.free()
                bm.from_mesh(tm)
                bpy.data.meshes.remove(tm)

        assert leaf_count >= 550, f"Expected >= 550 olive leaves, built {leaf_count}"
        obj = _new_obj("OliveTreePlanter", bm, m_pot)
        for extra_m in (m_pot_dark, m_bronze, m_soil, m_moss, m_bark, m_leaf_top, m_leaf_bot, m_olive):
            obj.data.materials.append(extra_m)
        _finalize_and_save(raw_out_dir / "om_plant_olive_pot.blend", rep_m=0.35, angle_deg=48.0)

    # ------------------------------------------------------------------------
    # 5. om_floral_vase_hydrangea (340x340x420mm)
    # ------------------------------------------------------------------------
    def build_om_floral_vase_hydrangea() -> None:
        bpy.ops.wm.read_factory_settings(use_empty=True)
        random.seed(505)

        m_vase = _make_mat("Fluted_Ceramic_Vase", "#E7DFD2", rough=0.30, coat=0.52)
        m_hyd_ivory = _make_mat("Ivory_Hydrangea_Petal", "#F6F2E9", rough=0.58, sheen=0.45)
        m_hyd_champ = _make_mat("Champagne_Blush_Petal", "#EAE0D0", rough=0.58, sheen=0.45)
        m_rose = _make_mat("Cream_Rose_Petal", "#EFE4D3", rough=0.52, sheen=0.42)
        m_foliage = _make_mat("Bouquet_Olive_Foliage", "#4C5E41", rough=0.46, sheen=0.22)

        bm = bmesh.new()

        vase_prof = [
            (0.001, 0.000), (0.056, 0.000), (0.060, 0.012), (0.054, 0.022),
            (0.084, 0.072), (0.094, 0.118), (0.074, 0.162), (0.052, 0.184),
            (0.060, 0.202), (0.055, 0.206), (0.046, 0.194), (0.044, 0.155), (0.001, 0.145),
        ]
        _lathe_profile_bm(
            bm, vase_prof, segs=84, flute_cnt=28, flute_amp=0.0036, flute_z_range=(0.026, 0.176), mat_idx=0
        )

        def _add_hydrangea_floret(center: Vector, normal: Vector, spin: float, radius: float, mat_idx: int) -> None:
            nrm = normal.normalized()
            ref = Vector((1.0, 0.0, 0.0)) if abs(nrm.x) < 0.8 else Vector((0.0, 1.0, 0.0))
            u_ax = nrm.cross(ref).normalized()
            v_ax = nrm.cross(u_ax).normalized()
            for kp in range(4):
                ang = spin + kp * (math.pi * 0.5) + random.uniform(-0.10, 0.10)
                p_dir = (u_ax * math.cos(ang) + v_ax * math.sin(ang)).normalized()
                p_side = nrm.cross(p_dir).normalized()
                L = radius * random.uniform(0.90, 1.08)
                W = L * 0.52
                v0 = bm.verts.new(center + nrm * 0.0008)
                v1 = bm.verts.new(center + p_dir * (L * 0.48) - p_side * W + nrm * (L * 0.22))
                v2 = bm.verts.new(center + p_dir * (L * 0.88) - p_side * (W * 0.55) + nrm * (L * 0.12))
                v3 = bm.verts.new(center + p_dir * L + nrm * (L * 0.04))
                v4 = bm.verts.new(center + p_dir * (L * 0.88) + p_side * (W * 0.55) + nrm * (L * 0.12))
                v5 = bm.verts.new(center + p_dir * (L * 0.48) + p_side * W + nrm * (L * 0.22))
                for quad in ((v0, v1, v2, v3), (v0, v3, v4, v5)):
                    f = bm.faces.new(quad)
                    f.material_index = mat_idx

        hyd_heads = [
            (Vector((0.00, 0.02, 0.305)), 0.082, 44, 1),
            (Vector((-0.072, 0.045, 0.258)), 0.072, 36, 2),
            (Vector((0.074, 0.038, 0.262)), 0.074, 36, 1),
            (Vector((-0.045, -0.066, 0.270)), 0.070, 34, 1),
            (Vector((0.052, -0.058, 0.254)), 0.068, 34, 2),
        ]
        golden_ang = math.pi * (3.0 - math.sqrt(5.0))
        for h_ctr, h_rad, n_fl, m_i in hyd_heads:
            _sweep_tube_bm(bm, [Vector((0.0, 0.0, 0.16)), h_ctr * 0.6 + Vector((0.0, 0.0, 0.07)), h_ctr], 0.0035, sides=5, mat_idx=4)
            aim = (h_ctr - Vector((0.0, 0.0, 0.21))).normalized()
            ref = Vector((1.0, 0.0, 0.0)) if abs(aim.x) < 0.8 else Vector((0.0, 1.0, 0.0))
            hx = aim.cross(ref).normalized()
            hy = aim.cross(hx).normalized()
            for kf in range(n_fl):
                t_f = kf / float(max(1, n_fl - 1))
                phi = math.acos(1.0 - 0.82 * t_f)
                theta = kf * golden_ang
                local_n = (
                    hx * (math.sin(phi) * math.cos(theta))
                    + hy * (math.sin(phi) * math.sin(theta))
                    + aim * math.cos(phi)
                ).normalized()
                f_pos = h_ctr + local_n * (h_rad * random.uniform(0.92, 1.04))
                _add_hydrangea_floret(f_pos, local_n, spin=theta, radius=0.019, mat_idx=m_i)

        rose_poses = [
            (Vector((0.015, 0.095, 0.246)), Vector((0.12, 0.88, 0.45))),
            (Vector((-0.088, -0.012, 0.244)), Vector((-0.85, -0.15, 0.50))),
            (Vector((0.086, -0.010, 0.248)), Vector((0.85, -0.10, 0.52))),
            (Vector((0.004, -0.088, 0.242)), Vector((0.05, -0.86, 0.50))),
        ]
        for r_ctr, r_aim in rose_poses:
            nrm = r_aim.normalized()
            _sweep_tube_bm(bm, [Vector((0.0, 0.0, 0.16)), r_ctr], 0.003, sides=5, mat_idx=4)
            ref = Vector((1.0, 0.0, 0.0)) if abs(nrm.x) < 0.8 else Vector((0.0, 1.0, 0.0))
            rx = nrm.cross(ref).normalized()
            ry = nrm.cross(rx).normalized()
            for kp in range(18):
                frac = kp / 17.0
                ang = kp * 2.39996
                rad_r = 0.005 + 0.026 * (frac ** 0.85)
                cup_h = 0.026 * (1.0 - 0.35 * frac)
                span_ang = 0.72 + 0.42 * frac
                ring_b, ring_m, ring_t = [], [], []
                for ks in range(5):
                    sa = ang - span_ang * 0.5 + span_ang * (ks / 4.0)
                    rdir = rx * math.cos(sa) + ry * math.sin(sa)
                    flare = 1.0 + 0.28 * frac * math.sin(math.pi * (ks / 4.0))
                    ring_b.append(bm.verts.new(r_ctr + rdir * (rad_r * 0.42)))
                    ring_m.append(bm.verts.new(r_ctr + rdir * (rad_r * 1.06) + nrm * (cup_h * 0.52)))
                    ring_t.append(bm.verts.new(r_ctr + rdir * (rad_r * flare) + nrm * cup_h))
                for ks in range(4):
                    for q in (
                        (ring_b[ks], ring_b[ks + 1], ring_m[ks + 1], ring_m[ks]),
                        (ring_m[ks], ring_m[ks + 1], ring_t[ks + 1], ring_t[ks]),
                    ):
                        f = bm.faces.new(q)
                        f.material_index = 3

        for kl in range(38):
            az = kl * golden_ang * 1.7
            is_collar = kl < 22
            r0 = random.uniform(0.038, 0.052) if is_collar else random.uniform(0.03, 0.07)
            z0 = random.uniform(0.198, 0.222) if is_collar else random.uniform(0.26, 0.34)
            p_base = Vector((r0 * math.cos(az), r0 * math.sin(az), z0))
            out_d = Vector((math.cos(az), math.sin(az), -0.18 if is_collar else 0.58)).normalized()
            side_d = out_d.cross(Vector((0.0, 0.0, 1.0))).normalized()
            up_d = side_d.cross(out_d).normalized()
            L = random.uniform(0.068, 0.095)
            W = L * 0.26
            v0 = bm.verts.new(p_base)
            v1 = bm.verts.new(p_base + out_d * (L * 0.38) - side_d * W + up_d * 0.008)
            v2 = bm.verts.new(p_base + out_d * (L * 0.75) - side_d * (W * 0.65) + up_d * 0.004)
            v3 = bm.verts.new(p_base + out_d * L - up_d * 0.008)
            v4 = bm.verts.new(p_base + out_d * (L * 0.75) + side_d * (W * 0.65) + up_d * 0.004)
            v5 = bm.verts.new(p_base + out_d * (L * 0.38) + side_d * W + up_d * 0.008)
            for q in ((v0, v1, v2, v3), (v0, v3, v4, v5)):
                f = bm.faces.new(q)
                f.material_index = 4

        obj = _new_obj("FloralVaseHydrangea", bm, m_vase)
        for extra_m in (m_hyd_ivory, m_hyd_champ, m_rose, m_foliage):
            obj.data.materials.append(extra_m)
        _finalize_and_save(raw_out_dir / "om_floral_vase_hydrangea.blend", rep_m=0.25, angle_deg=50.0)

    # ------------------------------------------------------------------------
    # 6. om_wall_sconce_pleated (220x150x420mm)
    # ------------------------------------------------------------------------
    def build_om_wall_sconce_pleated() -> None:
        bpy.ops.wm.read_factory_settings(use_empty=True)
        random.seed(606)

        m_brass = _make_mat("Brushed_Brass_Fixture", "#C59E5F", rough=0.21, metallic=0.92)
        m_alab = _make_mat(
            "Warm_Alabaster_Shade",
            "#FFE7BE",
            rough=0.28,
            coat=0.18,
            emit_hx="#FFE0AE",
            emit_strength=0.95,
        )

        bm = bmesh.new()

        def _add_beveled_box(cx: float, cy: float, cz: float, sx: float, sy: float, sz: float, mat_idx: int = 0) -> None:
            bb = bmesh.new()
            bmesh.ops.create_cube(bb, size=1.0)
            for v in bb.verts:
                v.co.x *= sx
                v.co.y *= sy
                v.co.z *= sz
            bmesh.ops.bevel(bb, geom=bb.edges[:], offset=min(0.0025, min(sx, sy, sz) * 0.24), segments=2, profile=0.5, affect="EDGES")
            for v in bb.verts:
                v.co += Vector((cx, cy, cz))
            for f in bb.faces:
                f.material_index = mat_idx
            tm = bpy.data.meshes.new("_bx")
            bb.to_mesh(tm)
            bb.free()
            bm.from_mesh(tm)
            bpy.data.meshes.remove(tm)

        _add_beveled_box(0.0, -0.068, 0.195, 0.096, 0.014, 0.210, 0)
        _add_beveled_box(0.0, -0.059, 0.195, 0.072, 0.010, 0.176, 0)
        for kz_s in (0.125, 0.265):
            _sweep_tube_bm(
                bm,
                [Vector((-0.026, -0.054, kz_s)), Vector((-0.026, -0.048, kz_s))],
                [0.0045, 0.0035],
                sides=12,
                cap_ends=True,
                mat_idx=0,
            )
            _sweep_tube_bm(
                bm,
                [Vector((0.026, -0.054, kz_s)), Vector((0.026, -0.048, kz_s))],
                [0.0045, 0.0035],
                sides=12,
                cap_ends=True,
                mat_idx=0,
            )

        arm_pts = [
            Vector((0.0, -0.056, 0.168)),
            Vector((0.0, -0.022, 0.146)),
            Vector((0.0, 0.006, 0.152)),
            Vector((0.0, 0.016, 0.228)),
        ]
        _sweep_tube_bm(bm, arm_pts, [0.009, 0.0075, 0.0075, 0.0085], sides=14, cap_ends=True, mat_idx=0)

        spire_prof = [
            (0.0008, 0.002), (0.0035, 0.038), (0.0085, 0.105), (0.014, 0.138),
            (0.019, 0.154), (0.013, 0.166), (0.016, 0.178), (0.010, 0.228), (0.024, 0.236), (0.001, 0.238),
        ]
        bm_sp = bmesh.new()
        _lathe_profile_bm(bm_sp, spire_prof, segs=24, mat_idx=0)
        for v in bm_sp.verts:
            v.co.y += 0.016
        tm_sp = bpy.data.meshes.new("_sp")
        bm_sp.to_mesh(tm_sp)
        bm_sp.free()
        bm.from_mesh(tm_sp)
        bpy.data.meshes.remove(tm_sp)

        arc_span = math.radians(210.0)
        ang0 = math.radians(-15.0)
        shade_cy = -0.016
        for z_b, z_t, r_b, r_t, n_pleats in ((0.236, 0.348, 0.102, 0.076, 26), (0.344, 0.416, 0.079, 0.056, 22)):
            segs_p = n_pleats * 4
            nz_sh = 10
            rings_out, rings_in = [], []
            for jz in range(nz_sh + 1):
                tz = jz / float(nz_sh)
                zz = z_b + (z_t - z_b) * tz
                rb = r_b + (r_t - r_b) * tz
                r_o, r_i = [], []
                for ks in range(segs_p + 1):
                    u = ks / float(segs_p)
                    ang = ang0 + u * arc_span
                    pleat = 0.0068 * (1.0 - 0.25 * tz) * math.cos(n_pleats * u * 2.0 * math.pi)
                    rr = rb + pleat
                    ca, sa = math.cos(ang), math.sin(ang)
                    r_o.append(bm.verts.new((rr * ca, shade_cy + rr * sa, zz)))
                    r_i.append(bm.verts.new(((rr - 0.0045) * ca, shade_cy + (rr - 0.0045) * sa, zz)))
                rings_out.append(r_o)
                rings_in.append(r_i)

            for jz in range(nz_sh):
                ro0, ro1 = rings_out[jz], rings_out[jz + 1]
                ri0, ri1 = rings_in[jz], rings_in[jz + 1]
                for ks in range(segs_p):
                    f1 = bm.faces.new((ro0[ks], ro0[ks + 1], ro1[ks + 1], ro1[ks]))
                    f2 = bm.faces.new((ri0[ks], ri1[ks], ri1[ks + 1], ri0[ks + 1]))
                    f1.material_index = 1
                    f2.material_index = 1
            for ks in range(segs_p):
                ft = bm.faces.new((rings_out[-1][ks], rings_out[-1][ks + 1], rings_in[-1][ks + 1], rings_in[-1][ks]))
                fb = bm.faces.new((rings_in[0][ks], rings_in[0][ks + 1], rings_out[0][ks + 1], rings_out[0][ks]))
                ft.material_index = 1
                fb.material_index = 1

            for z_band, r_band in ((z_b + 0.002, r_b + 0.003), (z_t - 0.002, r_t + 0.003)):
                band_pts = [
                    Vector((
                        r_band * math.cos(ang0 + (k / 36.0) * arc_span),
                        shade_cy + r_band * math.sin(ang0 + (k / 36.0) * arc_span),
                        z_band,
                    ))
                    for k in range(37)
                ]
                _sweep_tube_bm(bm, band_pts, 0.0022, sides=8, cap_ends=True, mat_idx=0)

        obj = _new_obj("WallSconcePleated", bm, m_brass)
        obj.data.materials.append(m_alab)
        _finalize_and_save(raw_out_dir / "om_wall_sconce_pleated.blend", rep_m=0.22, angle_deg=42.0)

    # ------------------------------------------------------------------------
    # 7. om_decor_bottles (160x95x145mm)
    # ------------------------------------------------------------------------
    def build_om_decor_bottles() -> None:
        bpy.ops.wm.read_factory_settings(use_empty=True)
        random.seed(707)

        m_tray = _make_mat("Warm_Calacatta_Tray", "#EFE9DD", rough=0.16, coat=0.75)
        m_amber = _make_mat("Amber_Glass_Bottle", "#8A4717", rough=0.05, coat=0.90, alpha=0.68, transmission=0.84)
        m_brass = _make_mat("Brushed_Brass_Cap", "#C69F5F", rough=0.20, metallic=0.92)
        m_label = _make_mat("Ivory_Paper_Label", "#F5F0E4", rough=0.78)
        m_bulb = _make_mat("Dark_Charcoal_Bulb", "#221F1D", rough=0.66)

        bm = bmesh.new()

        n_az = 64
        tray_prof = [
            (0.001, 0.000), (0.94, 0.000), (1.00, 0.003), (1.00, 0.012),
            (0.96, 0.014), (0.89, 0.014), (0.87, 0.006), (0.001, 0.006),
        ]
        t_rings = []
        for rf, zz in tray_prof:
            ring = []
            for k in range(n_az):
                ang = 2.0 * math.pi * k / n_az
                ca, sa = math.cos(ang), math.sin(ang)
                sx = math.copysign(abs(ca) ** 0.72, ca) * 0.080 * rf
                sy = math.copysign(abs(sa) ** 0.78, sa) * 0.0475 * rf
                ring.append(bm.verts.new((sx, sy, zz)))
            t_rings.append(ring)
        for j in range(len(t_rings) - 1):
            r0, r1 = t_rings[j], t_rings[j + 1]
            for k in range(n_az):
                k1 = (k + 1) % n_az
                f = bm.faces.new((r0[k], r1[k], r1[k1], r0[k1]))
                f.material_index = 0

        def _add_lathe_at(
            ox: float, oy: float, prof: list[tuple[float, float]], *, segs: int = 36, flutes: int = 0, f_amp: float = 0.0, fz: tuple[float, float] = (0.0, 1.0), mat_idx: int = 1
        ) -> None:
            b_sub = bmesh.new()
            _lathe_profile_bm(b_sub, prof, segs=segs, flute_cnt=flutes, flute_amp=f_amp, flute_z_range=fz, mat_idx=mat_idx)
            for v in b_sub.verts:
                v.co.x += ox
                v.co.y += oy
            tm = bpy.data.meshes.new("_lt")
            b_sub.to_mesh(tm)
            b_sub.free()
            bm.from_mesh(tm)
            bpy.data.meshes.remove(tm)

        b1x, b1y = -0.040, -0.004
        _add_lathe_at(
            b1x, b1y,
            [
                (0.001, 0.006), (0.021, 0.006), (0.0235, 0.010), (0.0235, 0.082),
                (0.0185, 0.095), (0.0095, 0.104), (0.0095, 0.112), (0.006, 0.112),
            ],
            segs=40, mat_idx=1,
        )
        b_lbl1 = bmesh.new()
        _lathe_profile_bm(
            b_lbl1, [(0.0238, 0.024), (0.0238, 0.072)], segs=28, arc_rad=math.radians(230.0), start_ang=math.radians(-25.0), mat_idx=3
        )
        for v in b_lbl1.verts:
            v.co.x += b1x
            v.co.y += b1y
        tm_l1 = bpy.data.meshes.new("_l1")
        b_lbl1.to_mesh(tm_l1)
        b_lbl1.free()
        bm.from_mesh(tm_l1)
        bpy.data.meshes.remove(tm_l1)

        _add_lathe_at(
            b1x, b1y,
            [
                (0.0105, 0.110), (0.0112, 0.111), (0.0112, 0.125), (0.0042, 0.126),
                (0.0042, 0.136), (0.0078, 0.137), (0.0078, 0.144), (0.001, 0.145),
            ],
            segs=32, flutes=24, f_amp=0.00035, fz=(0.111, 0.124), mat_idx=2,
        )
        spout_pts = [
            Vector((b1x, b1y, 0.141)),
            Vector((b1x + 0.006, b1y + 0.012, 0.1415)),
            Vector((b1x + 0.010, b1y + 0.023, 0.1375)),
        ]
        _sweep_tube_bm(bm, spout_pts, [0.0028, 0.0024, 0.0017], sides=10, cap_ends=True, mat_idx=2)

        b2x, b2y = 0.008, -0.010
        _add_lathe_at(
            b2x, b2y,
            [
                (0.001, 0.006), (0.0165, 0.006), (0.0185, 0.009), (0.0185, 0.064),
                (0.0135, 0.074), (0.0082, 0.080), (0.0082, 0.086),
            ],
            segs=36, mat_idx=1,
        )
        b_lbl2 = bmesh.new()
        _lathe_profile_bm(
            b_lbl2, [(0.0188, 0.019), (0.0188, 0.056)], segs=24, arc_rad=math.radians(220.0), start_ang=math.radians(-20.0), mat_idx=3
        )
        for v in b_lbl2.verts:
            v.co.x += b2x
            v.co.y += b2y
        tm_l2 = bpy.data.meshes.new("_l2")
        b_lbl2.to_mesh(tm_l2)
        b_lbl2.free()
        bm.from_mesh(tm_l2)
        bpy.data.meshes.remove(tm_l2)
        _add_lathe_at(
            b2x, b2y,
            [(0.0092, 0.084), (0.0098, 0.085), (0.0098, 0.096), (0.0065, 0.097)],
            segs=32, flutes=22, f_amp=0.0003, fz=(0.085, 0.095), mat_idx=2,
        )
        _add_lathe_at(
            b2x, b2y,
            [(0.0062, 0.096), (0.0068, 0.103), (0.0058, 0.111), (0.001, 0.114)],
            segs=24, mat_idx=4,
        )

        b3x, b3y = 0.044, 0.008
        _add_lathe_at(
            b3x, b3y,
            [
                (0.001, 0.006), (0.017, 0.006), (0.0195, 0.009), (0.0195, 0.048),
                (0.0155, 0.054), (0.0135, 0.058),
            ],
            segs=48, flutes=18, f_amp=0.0008, fz=(0.011, 0.047), mat_idx=1,
        )
        _add_lathe_at(
            b3x, b3y,
            [(0.0145, 0.056), (0.0162, 0.058), (0.0162, 0.074), (0.0148, 0.076), (0.001, 0.076)],
            segs=36, mat_idx=2,
        )

        obj = _new_obj("ApothecaryDecorBottles", bm, m_tray)
        for extra_m in (m_amber, m_brass, m_label, m_bulb):
            obj.data.materials.append(extra_m)
        _finalize_and_save(raw_out_dir / "om_decor_bottles.blend", rep_m=0.14, angle_deg=40.0)

    # ------------------------------------------------------------------------
    # Shared helper for Hardcover Art Monographs (used by om_books_set_a & om_books_set_b)
    # ------------------------------------------------------------------------
    def _append_bm_part(dst_bm, src_bm, mat_idx: int, xform: Matrix | None = None) -> None:
        if xform is not None:
            bmesh.ops.transform(src_bm, matrix=xform, verts=src_bm.verts[:])
        for f in src_bm.faces:
            f.material_index = mat_idx
        tm = bpy.data.meshes.new("_bk_part")
        src_bm.to_mesh(tm)
        src_bm.free()
        dst_bm.from_mesh(tm)
        bpy.data.meshes.remove(tm)

    def _add_hardcover_monograph(
        dst_bm,
        *,
        thk: float,
        depth: float,
        height: float,
        cover_mi: int,
        page_mi: int,
        foil_mi: int,
        label_mi: int,
        xform: Matrix,
        hub_count: int = 4,
        slipcase_back_mi: int | None = None,
    ) -> None:
        """Build one architectural hardcover monograph in local coords:
        X = thickness [-thk/2..+thk/2], Y = depth [-depth/2..+depth/2] (+Y = curved spine facing viewer!),
        Z = height [0..height]. Includes beveled boards, rounded spine, striated page block, raised hubs & brass foil!
        """
        brd = 0.0028
        over = 0.0032
        hw, hd = thk * 0.5, depth * 0.5

        # 1. Left & Right Beveled Hardcover Boards
        for sgn_x in (-1.0, 1.0):
            bb = bmesh.new()
            bmesh.ops.create_cube(bb, size=1.0)
            for v in bb.verts:
                v.co.x = v.co.x * brd + sgn_x * (hw - brd * 0.5)
                v.co.y = v.co.y * (depth - 0.004) - 0.002
                v.co.z = (v.co.z + 0.5) * height
            bmesh.ops.bevel(bb, geom=bb.edges[:], offset=0.0007, segments=2, profile=0.5, affect="EDGES")
            _append_bm_part(dst_bm, bb, cover_mi, xform)

        # 2. Rounded Spine Shell facing +Y (from y = hd - 0.008 curving out to y = hd + 0.003)
        bs = bmesh.new()
        n_arc, n_z = 12, 18
        sp_out, sp_in = [], []
        for jz in range(n_z + 1):
            zz = height * (jz / float(n_z))
            ro, ri = [], []
            for ka in range(n_arc + 1):
                ua = -1.0 + 2.0 * (ka / float(n_arc))
                arch_y = (hd - 0.004) + 0.0055 * (1.0 - ua * ua)
                ro.append(bs.verts.new((ua * hw, arch_y, zz)))
                ri.append(bs.verts.new((ua * (hw - brd * 0.85), arch_y - brd, zz)))
            sp_out.append(ro)
            sp_in.append(ri)
        for jz in range(n_z):
            for ka in range(n_arc):
                bs.faces.new((sp_out[jz][ka], sp_out[jz][ka + 1], sp_out[jz + 1][ka + 1], sp_out[jz + 1][ka]))
                bs.faces.new((sp_in[jz][ka], sp_in[jz + 1][ka], sp_in[jz + 1][ka + 1], sp_in[jz][ka + 1]))
        for ka in range(n_arc):
            bs.faces.new((sp_out[-1][ka], sp_out[-1][ka + 1], sp_in[-1][ka + 1], sp_in[-1][ka]))
            bs.faces.new((sp_in[0][ka], sp_in[0][ka + 1], sp_out[0][ka + 1], sp_out[0][ka]))
        _append_bm_part(dst_bm, bs, cover_mi, xform)

        # 3. Recessed Cream Paper Page Block with Fine Page-Sheet Striation Ridges
        bp = bmesh.new()
        pw = max(0.006, thk - brd * 2.1)
        pd_y0, pd_y1 = -hd + over, hd - 0.005
        pz0, pz1 = over, height - over
        n_sheets = max(10, int(round(pw / 0.0016)))
        # Subdivided page block so fore-edge (-Y) & top/bottom edges have tactile micro-sheet grooves
        pg_grid = []
        ny_pg, nz_pg = 6, 8
        for ix in range(n_sheets + 1):
            ux = -0.5 + ix / float(n_sheets)
            groove = 0.00045 * ((ix % 2) * 2 - 1) if 0 < ix < n_sheets else 0.0
            plane = []
            for iy in range(ny_pg + 1):
                vy = pd_y0 + (pd_y1 - pd_y0) * (iy / float(ny_pg))
                col = []
                for iz in range(nz_pg + 1):
                    vz = pz0 + (pz1 - pz0) * (iz / float(nz_pg))
                    dy_g = groove if iy == 0 else 0.0
                    dz_g = groove if iz in (0, nz_pg) else 0.0
                    col.append(bp.verts.new((ux * pw, vy + dy_g, vz + dz_g)))
                plane.append(col)
            pg_grid.append(plane)
        for ix in range(n_sheets):
            for iz in range(nz_pg):
                # Fore-edge (-Y, iy=0) & spine back (iy=ny_pg)
                bp.faces.new((pg_grid[ix][0][iz], pg_grid[ix + 1][0][iz], pg_grid[ix + 1][0][iz + 1], pg_grid[ix][0][iz + 1]))
                bp.faces.new((pg_grid[ix][ny_pg][iz], pg_grid[ix][ny_pg][iz + 1], pg_grid[ix + 1][ny_pg][iz + 1], pg_grid[ix + 1][ny_pg][iz]))
            for iy in range(ny_pg):
                # Top (iz=nz_pg) & bottom (iz=0) page edges
                bp.faces.new((pg_grid[ix][iy][nz_pg], pg_grid[ix + 1][iy][nz_pg], pg_grid[ix + 1][iy + 1][nz_pg], pg_grid[ix][iy + 1][nz_pg]))
                bp.faces.new((pg_grid[ix][iy][0], pg_grid[ix][iy + 1][0], pg_grid[ix + 1][iy + 1][0], pg_grid[ix + 1][iy][0]))
        _append_bm_part(dst_bm, bp, page_mi, xform)

        # 4. Contrasting Spine Title Patch + Raised Classical Spine Hubs & Gilded Brushed-Brass Foil Bands on +Y
        bl = bmesh.new()
        lbl_z0, lbl_z1 = height * 0.56, height * 0.80
        l_rows = []
        for jz in range(5):
            zz = lbl_z0 + (lbl_z1 - lbl_z0) * (jz / 4.0)
            row = []
            for ka in range(9):
                ua = -0.82 + 1.64 * (ka / 8.0)
                arch_y = (hd - 0.0034) + 0.0056 * (1.0 - ua * ua)
                row.append(bl.verts.new((ua * hw, arch_y, zz)))
            l_rows.append(row)
        for jz in range(4):
            for ka in range(8):
                bl.faces.new((l_rows[jz][ka], l_rows[jz][ka + 1], l_rows[jz + 1][ka + 1], l_rows[jz + 1][ka]))
        _append_bm_part(dst_bm, bl, label_mi, xform)

        bf = bmesh.new()
        foil_zs = [height * 0.12, height * 0.55, height * 0.81, height * 0.90]
        if hub_count >= 3:
            foil_zs.extend([height * 0.28, height * 0.41])
        for fz in foil_zs:
            pts_f = [
                Vector(((-0.88 + 1.76 * (k / 10.0)) * hw, (hd - 0.0033) + 0.0057 * (1.0 - (-0.88 + 1.76 * (k / 10.0)) ** 2), fz))
                for k in range(11)
            ]
            _sweep_tube_bm(bf, pts_f, 0.0011, sides=6, cap_ends=True)
        # Cover board centerpiece inlaid plaque on +X face (becomes top cover when stacked horizontally!)
        bp_cov = bmesh.new()
        bmesh.ops.create_cube(bp_cov, size=1.0)
        for v in bp_cov.verts:
            v.co.x = v.co.x * 0.0008 + hw + 0.0003
            v.co.y = v.co.y * (depth * 0.44) + 0.006
            v.co.z = v.co.z * (height * 0.42) + height * 0.54
        _append_bm_part(dst_bm, bp_cov, label_mi, xform)
        # Thin gilded brass border frame around cover plaque
        frame_y, frame_z = depth * 0.24, height * 0.23
        yc0, zc0 = 0.006, height * 0.54
        rect_pts = [
            Vector((hw + 0.0005, yc0 - frame_y, zc0 - frame_z)),
            Vector((hw + 0.0005, yc0 + frame_y, zc0 - frame_z)),
            Vector((hw + 0.0005, yc0 + frame_y, zc0 + frame_z)),
            Vector((hw + 0.0005, yc0 - frame_y, zc0 + frame_z)),
        ]
        _sweep_tube_bm(bf, rect_pts, 0.0008, sides=6, closed=True)
        _append_bm_part(dst_bm, bf, foil_mi, xform)

        # Optional French slipcase back band on -Y so 180-deg rotated bookcase placements also show rich cloth/brass!
        if slipcase_back_mi is not None:
            bsl = bmesh.new()
            bmesh.ops.create_cube(bsl, size=1.0)
            for v in bsl.verts:
                v.co.x = v.co.x * (thk + 0.0012)
                v.co.y = v.co.y * 0.014 - hd + 0.006
                v.co.z = (v.co.z + 0.5) * (height + 0.001)
            bmesh.ops.bevel(bsl, geom=bsl.edges[:], offset=0.0008, segments=2, profile=0.5, affect="EDGES")
            _append_bm_part(dst_bm, bsl, slipcase_back_mi, xform)
            bfs = bmesh.new()
            for fz_b in (height * 0.16, height * 0.78):
                _sweep_tube_bm(
                    bfs,
                    [Vector((-hw, -hd - 0.0012, fz_b)), Vector((hw, -hd - 0.0012, fz_b))],
                    0.0009,
                    sides=6,
                    cap_ends=True,
                )
            _append_bm_part(dst_bm, bfs, foil_mi, xform)

    # ------------------------------------------------------------------------
    # 8. om_books_set_a (280x190x225mm)
    #    5 Multi-Material Upright & Leaning Art Monographs + Travertine Sphere on Brass L-Arch Bookend
    # ------------------------------------------------------------------------
    def build_om_books_set_a() -> None:
        bpy.ops.wm.read_factory_settings(use_empty=True)
        random.seed(808)

        m_olive = _make_mat("Book_Olive_Linen_Cloth", "#3A4B39", rough=0.84, sheen=0.78)
        m_oatmeal = _make_mat("Book_Oatmeal_Linen_Cloth", "#D6C9B6", rough=0.85, sheen=0.80)
        m_espresso = _make_mat("Book_Espresso_Leather", "#382419", rough=0.40, sheen=0.24, coat=0.24)
        m_cognac = _make_mat("Book_Cognac_Leather", "#7D4525", rough=0.36, sheen=0.24, coat=0.28)
        m_champ = _make_mat("Book_Champagne_Linen_Cloth", "#EAE1D2", rough=0.84, sheen=0.78)
        m_pages = _make_mat("Book_Cream_Page_Block", "#F2EAD9", rough=0.78)
        m_brass = _make_mat("Book_Brass_Foil_Band", "#C7A05E", rough=0.21, metallic=0.92)
        m_trav = _make_mat("Book_Travertine_Stone", "#B4A590", rough=0.62)
        m_walnut = _make_mat("Book_Walnut_Wood_Base", "#462E1E", rough=0.28, coat=0.25)

        bm = bmesh.new()
        # Material indices: 0=olive, 1=oatmeal, 2=espresso, 3=cognac, 4=champagne, 5=pages, 6=brass, 7=travertine, 8=walnut

        # 4 Upright Varied-Height Hardcover Art Monographs on Left (x = -0.138 .. -0.008m)
        upright_specs = [
            # (cx, y_off, thk, depth, height, cov_mi, lbl_mi, slip_mi)
            (-0.121, 0.000, 0.034, 0.186, 0.224, 0, 2, 0),
            (-0.089, -0.003, 0.028, 0.178, 0.206, 1, 0, 3),
            (-0.056, 0.002, 0.036, 0.184, 0.219, 2, 3, 2),
            (-0.024, -0.002, 0.026, 0.172, 0.194, 3, 1, None),
        ]
        for cx, y_off, thk, dep, h_bk, c_mi, l_mi, sl_mi in upright_specs:
            xf = Matrix.Translation((cx, y_off, 0.0))
            _add_hardcover_monograph(
                bm,
                thk=thk,
                depth=dep,
                height=h_bk,
                cover_mi=c_mi,
                page_mi=5,
                foil_mi=6,
                label_mi=l_mi,
                xform=xf,
                slipcase_back_mi=sl_mi,
            )

        # 5th Book: Naturally Leaning at 14.5 deg against the architectural bookend!
        lean_ang = math.radians(14.5)
        thk5, h5 = 0.028, 0.204
        # Pivot bottom-left corner at x = -0.010, z = 0 so it leans right (+X) without dipping below z=0
        xf_lean = (
            Matrix.Translation((0.016, 0.001, thk5 * 0.5 * math.sin(lean_ang)))
            @ Euler((0.0, lean_ang, 0.0), "XYZ").to_matrix().to_4x4()
        )
        _add_hardcover_monograph(
            bm,
            thk=thk5,
            depth=0.176,
            height=h5,
            cover_mi=4,
            page_mi=5,
            foil_mi=6,
            label_mi=0,
            xform=xf_lean,
            slipcase_back_mi=2,
        )

        # Right Side (x = +0.050 .. +0.138m): Brushed-Brass L-Arch Bookend + Walnut Plinth + Honed Travertine Sphere!
        def _box_part(cx: float, cy: float, cz: float, sx: float, sy: float, sz: float, mi: int) -> None:
            bb = bmesh.new()
            bmesh.ops.create_cube(bb, size=1.0)
            for v in bb.verts:
                v.co.x *= sx
                v.co.y *= sy
                v.co.z *= sz
            bmesh.ops.bevel(bb, geom=bb.edges[:], offset=min(0.002, min(sx, sy, sz) * 0.24), segments=2, profile=0.5, affect="EDGES")
            _append_bm_part(bm, bb, mi, Matrix.Translation((cx, cy, cz)))

        # Brass horizontal tongue & arched vertical bookend upright plate
        _box_part(0.088, 0.0, 0.0025, 0.098, 0.136, 0.005, 6)
        _box_part(0.056, 0.0, 0.072, 0.006, 0.118, 0.138, 6)
        # Decorative arched brass hoop framing the upright plate
        arch_pts = [
            Vector((0.061, -0.044 + 0.088 * (k / 24.0), 0.005 + 0.148 * math.sin(math.pi * (k / 24.0)) ** 0.72))
            for k in range(25)
        ]
        b_arch = bmesh.new()
        _sweep_tube_bm(b_arch, arch_pts, 0.0032, sides=10, cap_ends=True)
        _append_bm_part(bm, b_arch, 6)

        # Chamfered Smoked-Walnut Pedestal Block + Sculpted Honed Roman-Travertine Sphere (r=41mm)
        _box_part(0.098, 0.0, 0.015, 0.074, 0.092, 0.020, 8)
        b_ring = bmesh.new()
        _lathe_profile_bm(b_ring, [(0.024, 0.024), (0.028, 0.026), (0.028, 0.031), (0.022, 0.032)], segs=36)
        _append_bm_part(bm, b_ring, 6, Matrix.Translation((0.098, 0.0, 0.0)))

        b_sph = bmesh.new()
        bmesh.ops.create_uvsphere(b_sph, u_segments=42, v_segments=28, radius=0.041)
        _append_bm_part(bm, b_sph, 7, Matrix.Translation((0.098, 0.0, 0.070)))

        obj = _new_obj("ArtBooksSetA", bm, m_olive)
        for extra_m in (m_oatmeal, m_espresso, m_cognac, m_champ, m_pages, m_brass, m_trav, m_walnut):
            obj.data.materials.append(extra_m)
        _finalize_and_save(raw_out_dir / "om_books_set_a.blend", rep_m=0.24, angle_deg=44.0)

    # ------------------------------------------------------------------------
    # 9. om_books_set_b (235x190x85mm)
    #    Horizontal Trio of Multi-Material Coffee-Table Art Monographs + Brass/Travertine Objet d'Art
    # ------------------------------------------------------------------------
    def build_om_books_set_b() -> None:
        bpy.ops.wm.read_factory_settings(use_empty=True)
        random.seed(909)

        m_olive = _make_mat("Book_Olive_Linen_Cloth", "#3A4B39", rough=0.84, sheen=0.78)
        m_cognac = _make_mat("Book_Cognac_Leather", "#7A4324", rough=0.36, sheen=0.24, coat=0.28)
        m_oatmeal = _make_mat("Book_Oatmeal_Linen_Cloth", "#E3D8C7", rough=0.84, sheen=0.78)
        m_espresso = _make_mat("Book_Espresso_Leather", "#382419", rough=0.40, sheen=0.24, coat=0.24)
        m_pages = _make_mat("Book_Cream_Page_Block", "#F2EAD9", rough=0.78)
        m_brass = _make_mat("Book_Brass_Foil_Band", "#C7A05E", rough=0.20, metallic=0.92)
        m_trav = _make_mat("Book_Travertine_Stone", "#B6A792", rough=0.60)

        bm = bmesh.new()
        # Material indices: 0=olive, 1=cognac, 2=oatmeal, 3=espresso, 4=pages, 5=brass, 6=travertine
        # Rotate upright monograph by -90 deg around Y so +X cover board faces UP (+Z) and +Y spine faces FRONT (+Y)!
        lay_flat = Euler((0.0, -math.pi * 0.5, 0.0), "XYZ").to_matrix().to_4x4()

        stack_specs = [
            # (z_bot, thk, width_x, depth_y, rot_z_deg, dx, dy, cov_mi, lbl_mi)
            (0.000, 0.024, 0.232, 0.186, 0.0, 0.000, 0.000, 0, 2),
            (0.024, 0.022, 0.214, 0.172, 5.2, -0.003, 0.002, 1, 3),
            (0.046, 0.019, 0.196, 0.156, -3.6, 0.004, -0.002, 2, 0),
        ]
        for z_bot, thk, wx, dy, rz_deg, ox, oy, c_mi, l_mi in stack_specs:
            # Before lay_flat: local Z is [0..wx], centered via -wx/2 shift along X after -90 deg Y rotation
            xf = (
                Matrix.Translation((ox, oy, z_bot + thk * 0.5))
                @ Euler((0.0, 0.0, math.radians(rz_deg)), "XYZ").to_matrix().to_4x4()
                @ Matrix.Translation((wx * 0.5, 0.0, 0.0))
                @ lay_flat
            )
            _add_hardcover_monograph(
                bm,
                thk=thk,
                depth=dy,
                height=wx,
                cover_mi=c_mi,
                page_mi=4,
                foil_mi=5,
                label_mi=l_mi,
                xform=xf,
                hub_count=3,
            )

        # Crown Objet d'Art on top book (z = 0.065 .. 0.085m): Honed Travertine Pebble + Interlocking Brass Ring Knot
        b_peb = bmesh.new()
        bmesh.ops.create_uvsphere(b_peb, u_segments=36, v_segments=24, radius=0.026)
        for v in b_peb.verts:
            v.co.x *= 1.32
            v.co.y *= 1.05
            v.co.z *= 0.36
        _append_bm_part(bm, b_peb, 6, Matrix.Translation((-0.014, 0.004, 0.074)))

        for ang_x, ang_y, ox_r, oz_r in ((16.0, 8.0, 0.020, 0.073), (-22.0, -14.0, 0.032, 0.076)):
            b_tor = bmesh.new()
            ring_p = [
                Vector((0.024 * math.cos(2.0 * math.pi * k / 32), 0.024 * math.sin(2.0 * math.pi * k / 32), 0.0))
                for k in range(32)
            ]
            _sweep_tube_bm(b_tor, ring_p, 0.0034, sides=12, closed=True)
            xf_r = (
                Matrix.Translation((ox_r, -0.004, oz_r))
                @ Euler((math.radians(ang_x), math.radians(ang_y), 0.25), "XYZ").to_matrix().to_4x4()
            )
            _append_bm_part(bm, b_tor, 5, xf_r)

        obj = _new_obj("ArtBooksSetB", bm, m_olive)
        for extra_m in (m_cognac, m_oatmeal, m_espresso, m_pages, m_brass, m_trav):
            obj.data.materials.append(extra_m)
        _finalize_and_save(raw_out_dir / "om_books_set_b.blend", rep_m=0.22, angle_deg=44.0)

    # ------------------------------------------------------------------------
    # 10. om_faucet_kitchen (100x230x410mm)
    #     Brushed-Brass Architectural Pull-Down Spring Gooseneck Kitchen Faucet (+Y forward spout!)
    # ------------------------------------------------------------------------
    def build_om_faucet_kitchen() -> None:
        bpy.ops.wm.read_factory_settings(use_empty=True)
        m_brass = _make_mat("Faucet_Brushed_Brass", "#C59E5E", rough=0.20, metallic=0.92)
        m_hose = _make_mat("Faucet_Dark_Charcoal_Hose", "#221E1C", rough=0.44, metallic=0.18)

        bm = bmesh.new()
        y_col, y_sp = -0.088, 0.092

        # 1. Stepped Ø54mm deck escutcheon + vertical column + swivel collar at (0, -0.088, 0..0.176m)
        b_col = bmesh.new()
        _lathe_profile_bm(
            b_col,
            [
                (0.001, 0.000), (0.027, 0.000), (0.027, 0.007), (0.0245, 0.011),
                (0.022, 0.012), (0.022, 0.124), (0.0205, 0.127), (0.0215, 0.130),
                (0.017, 0.146), (0.0155, 0.168), (0.0142, 0.176), (0.001, 0.176),
            ],
            segs=48,
        )
        _append_bm_part(bm, b_col, 0, Matrix.Translation((0.0, y_col, 0.0)))

        # 2. +X Side single-lever mixer cartridge boss (x = 0.018..0.048) + vertical tactile pin lever
        b_mx = bmesh.new()
        _lathe_profile_bm(
            b_mx,
            [
                (0.001, 0.000), (0.0145, 0.000), (0.0145, 0.022),
                (0.0155, 0.024), (0.0155, 0.032), (0.0135, 0.035), (0.001, 0.036),
            ],
            segs=36,
        )
        _append_bm_part(
            bm,
            b_mx,
            0,
            Matrix.Translation((0.016, y_col, 0.068)) @ Euler((0.0, math.pi * 0.5, 0.0), "XYZ").to_matrix().to_4x4(),
        )
        b_lv = bmesh.new()
        lv_pts = [Vector((0.043, y_col + 0.008 * (k / 10.0), 0.072 + 0.070 * (k / 10.0))) for k in range(11)]
        _sweep_tube_bm(b_lv, lv_pts, [0.0052 - 0.0008 * (k / 10.0) for k in range(11)], sides=16, cap_ends=True)
        _append_bm_part(bm, b_lv, 0)

        # 3. Horizontal magnetic docking support arm from (0, -0.088, 0.156) forward (+Y) to cradle at (0, +0.092, 0.156)
        b_arm = bmesh.new()
        bmesh.ops.create_cube(b_arm, size=1.0)
        for v in b_arm.verts:
            v.co.x *= 0.011
            v.co.y = v.co.y * 0.168 + 0.002
            v.co.z = v.co.z * 0.0075 + 0.156
        bmesh.ops.bevel(b_arm, geom=b_arm.edges[:], offset=0.0014, segments=2, profile=0.5, affect="EDGES")
        _append_bm_part(bm, b_arm, 0)

        b_crd = bmesh.new()
        _lathe_profile_bm(
            b_crd,
            [(0.0145, 0.150), (0.0185, 0.151), (0.0185, 0.161), (0.0145, 0.162)],
            segs=36,
        )
        _append_bm_part(bm, b_crd, 0, Matrix.Translation((0.0, y_sp, 0.0)))

        # 4. High-arch gooseneck centerline (+Y forward!) for inner dark flexible hose + 34-turn brass spring coil
        z_arch, r_arch = 0.306, 0.090
        y_mid = 0.5 * (y_col + y_sp)  # +0.002m
        hose_pts: list[Vector] = []
        for k in range(12):
            hose_pts.append(Vector((0.0, y_col, 0.170 + (z_arch - 0.170) * (k / 12.0))))
        for k in range(41):
            th = math.pi * (k / 40.0)
            hose_pts.append(Vector((0.0, y_mid - r_arch * math.cos(th), z_arch + r_arch * math.sin(th))))
        for k in range(1, 13):
            hose_pts.append(Vector((0.0, y_sp, z_arch - (z_arch - 0.176) * (k / 12.0))))
        b_hose = bmesh.new()
        _sweep_tube_bm(b_hose, hose_pts, 0.0070, sides=16, cap_ends=True)
        _append_bm_part(bm, b_hose, 1)

        # Twist-free 34-turn helical brushed-brass spring around gooseneck (z=0.180 rear -> apex 0.410 -> z=0.232 front)
        sp_curve: list[Vector] = []
        for k in range(180):
            f = k / 179.0
            if f < 0.24:
                t = f / 0.24
                sp_curve.append(Vector((0.0, y_col, 0.180 + (z_arch - 0.180) * t)))
            elif f <= 0.84:
                th = math.pi * ((f - 0.24) / 0.60)
                sp_curve.append(Vector((0.0, y_mid - r_arch * math.cos(th), z_arch + r_arch * math.sin(th))))
            else:
                t = (f - 0.84) / 0.16
                sp_curve.append(Vector((0.0, y_sp, z_arch - (z_arch - 0.232) * t)))

        helix_pts: list[Vector] = []
        n_sp = len(sp_curve)
        n_turns, r_coil = 34.0, 0.0118
        n_sub = 540
        for m_i in range(n_sub + 1):
            u = m_i / float(n_sub)
            idx_f = u * (n_sp - 1)
            i0 = min(n_sp - 2, int(idx_f))
            frac = idx_f - i0
            c_pt = sp_curve[i0].lerp(sp_curve[i0 + 1], frac)
            tan = (sp_curve[min(n_sp - 1, i0 + 1)] - sp_curve[max(0, i0 - 1)]).normalized()
            b_vec = Vector((1.0, 0.0, 0.0))
            n_vec = tan.cross(b_vec).normalized()
            phi = 2.0 * math.pi * n_turns * u
            helix_pts.append(c_pt + (b_vec * math.cos(phi) + n_vec * math.sin(phi)) * r_coil)

        b_spr = bmesh.new()
        _sweep_tube_bm(b_spr, helix_pts, 0.0020, sides=8, cap_ends=True)
        _append_bm_part(bm, b_spr, 0)

        # Spring retainer ferrules at rear (z=0.176) and front (z=0.228)
        for y_f, z0_f, z1_f in ((y_col, 0.168, 0.181), (y_sp, 0.224, 0.234)):
            bf = bmesh.new()
            _lathe_profile_bm(
                bf,
                [(0.007, z0_f), (0.0142, z0_f), (0.0142, z1_f), (0.007, z1_f)],
                segs=36,
            )
            _append_bm_part(bm, bf, 0, Matrix.Translation((0.0, y_f, 0.0)))

        # 5. Pull-down flared brass spray head at (0, +0.092, 0.074..0.225m) aiming straight down (-Z) into basin
        b_sp = bmesh.new()
        _lathe_profile_bm(
            b_sp,
            [
                (0.0195, 0.075), (0.0230, 0.077), (0.0218, 0.096),
                (0.0162, 0.132), (0.0146, 0.164), (0.0118, 0.225), (0.007, 0.225),
            ],
            segs=48,
        )
        _append_bm_part(bm, b_sp, 0, Matrix.Translation((0.0, y_sp, 0.0)))

        b_aer = bmesh.new()
        _lathe_profile_bm(
            b_aer,
            [(0.001, 0.0735), (0.0192, 0.0735), (0.0196, 0.076), (0.001, 0.076)],
            segs=36,
        )
        _append_bm_part(bm, b_aer, 1, Matrix.Translation((0.0, y_sp, 0.0)))

        obj = _new_obj("KitchenFaucetPullDown", bm, m_brass)
        obj.data.materials.append(m_hose)
        _finalize_and_save(raw_out_dir / "om_faucet_kitchen.blend", rep_m=0.18, angle_deg=44.0)

    # ------------------------------------------------------------------------
    # 11. om_shower_set (280x400x1150mm)
    #     Unified Brushed-Brass Architectural Thermostatic Rain-Shower Column:
    #     -Y = Flush wall escutcheons (y = -0.200m), +Y = Horizontal Ø250mm rain-shower disc (y_max = +0.200m)
    # ------------------------------------------------------------------------
    def build_om_shower_set() -> None:
        bpy.ops.wm.read_factory_settings(use_empty=True)
        m_brass = _make_mat("Shower_Brushed_Brass", "#C59E5E", rough=0.20, metallic=0.92)
        m_dark = _make_mat("Shower_Dark_Charcoal_Nozzle", "#221E1C", rough=0.42, metallic=0.22)

        bm = bmesh.new()
        y_wall, y_riser, y_head = -0.200, -0.154, 0.075
        z_mix = 0.115
        rot_to_y = Euler((-math.pi * 0.5, 0.0, 0.0), "XYZ").to_matrix().to_4x4()
        rot_to_x = Euler((0.0, math.pi * 0.5, 0.0), "XYZ").to_matrix().to_4x4()

        # 1. Twin flush wall escutcheon rosettes at (x = +-0.075, y = -0.200..-0.165, z = 0.115)
        for sgn_x in (-1.0, 1.0):
            br = bmesh.new()
            _lathe_profile_bm(
                br,
                [
                    (0.001, 0.000), (0.031, 0.000), (0.031, 0.007), (0.028, 0.010),
                    (0.014, 0.011), (0.014, 0.038), (0.001, 0.038),
                ],
                segs=42,
            )
            _append_bm_part(bm, br, 0, Matrix.Translation((sgn_x * 0.075, y_wall, z_mix)) @ rot_to_y)

        # 2. Horizontal chamfered thermostatic mixer bar (x = -0.140..+0.140, y = -0.154, z = 0.115)
        b_bar = bmesh.new()
        _lathe_profile_bm(
            b_bar,
            [
                (0.001, -0.140), (0.0195, -0.140), (0.0212, -0.138), (0.0212, -0.112),
                (0.0185, -0.111), (0.0185, -0.107), (0.0212, -0.106), (0.0212, 0.106),
                (0.0185, 0.107), (0.0185, 0.111), (0.0212, 0.112), (0.0212, 0.138),
                (0.0195, 0.140), (0.001, 0.140),
            ],
            segs=48,
            flute_cnt=32,
            flute_amp=0.0005,
            flute_z_range=(-0.137, -0.113),
        )
        _append_bm_part(bm, b_bar, 0, Matrix.Translation((0.0, y_riser, z_mix)) @ rot_to_x)

        # Dark charcoal temperature/flow index rings + tactile 38C override button
        for x_ring in (-0.109, 0.109):
            bi = bmesh.new()
            _lathe_profile_bm(bi, [(0.0180, -0.002), (0.0194, -0.002), (0.0194, 0.002), (0.0180, 0.002)], segs=36)
            _append_bm_part(bm, bi, 1, Matrix.Translation((x_ring, y_riser, z_mix)) @ rot_to_x)

        # Top riser union collar & bottom hand-shower hose outlet nipple on mixer bar
        b_top_u = bmesh.new()
        _lathe_profile_bm(b_top_u, [(0.001, 0.130), (0.0155, 0.130), (0.0155, 0.150), (0.0115, 0.154)], segs=32)
        _append_bm_part(bm, b_top_u, 0, Matrix.Translation((0.0, y_riser, 0.0)))

        b_nip = bmesh.new()
        _lathe_profile_bm(b_nip, [(0.008, 0.078), (0.0115, 0.080), (0.0115, 0.098), (0.001, 0.098)], segs=28)
        _append_bm_part(bm, b_nip, 0, Matrix.Translation((0.052, y_riser, 0.0)))

        # 3. Upper wall mounting rosette & standoff bracket at z = 0.865 (y = -0.200 .. -0.154)
        b_ub = bmesh.new()
        _lathe_profile_bm(
            b_ub,
            [
                (0.001, 0.000), (0.022, 0.000), (0.022, 0.006), (0.019, 0.008),
                (0.0095, 0.009), (0.0095, 0.046), (0.001, 0.046),
            ],
            segs=36,
        )
        _append_bm_part(bm, b_ub, 0, Matrix.Translation((0.0, y_wall, 0.865)) @ rot_to_y)
        b_uc = bmesh.new()
        _lathe_profile_bm(b_uc, [(0.010, 0.850), (0.015, 0.852), (0.015, 0.878), (0.010, 0.880)], segs=32)
        _append_bm_part(bm, b_uc, 0, Matrix.Translation((0.0, y_riser, 0.0)))

        # 4. Continuous Ø20mm vertical riser column + 180-deg top gooseneck arm curving forward (+Y) to (0, +0.075, 0.988)
        z_bend = 1.025
        r_bend = 0.5 * (y_head - y_riser)  # 0.1145m -> apex z = 1.025 + 0.1145 + 0.0105 = 1.150m!
        y_bc = 0.5 * (y_riser + y_head)    # -0.0395m
        riser_pts: list[Vector] = []
        for k in range(22):
            riser_pts.append(Vector((0.0, y_riser, 0.144 + (z_bend - 0.144) * (k / 22.0))))
        for k in range(41):
            th = math.pi * (k / 40.0)
            riser_pts.append(Vector((0.0, y_bc - r_bend * math.cos(th), z_bend + r_bend * math.sin(th))))
        for k in range(1, 7):
            riser_pts.append(Vector((0.0, y_head, z_bend - (z_bend - 0.986) * (k / 6.0))))
        b_ris = bmesh.new()
        _sweep_tube_bm(b_ris, riser_pts, 0.0105, sides=24, cap_ends=True)
        _append_bm_part(bm, b_ris, 0)

        # 5. HORIZONTAL Ø250mm (r = 0.125m) ultra-slim beveled overhead rain-shower disc at (0, +0.075, 0.974m)!
        b_head = bmesh.new()
        _lathe_profile_bm(
            b_head,
            [
                (0.001, 0.996), (0.016, 0.996), (0.016, 0.984), (0.022, 0.981),
                (0.122, 0.980), (0.125, 0.978), (0.125, 0.971), (0.122, 0.9695),
                (0.001, 0.9695),
            ],
            segs=64,
        )
        _append_bm_part(bm, b_head, 0, Matrix.Translation((0.0, y_head, 0.0)))

        # Dark charcoal underside spray plate + 72 downward micro silicone rain nozzles
        b_plate = bmesh.new()
        _lathe_profile_bm(
            b_plate,
            [(0.001, 0.9682), (0.116, 0.9682), (0.117, 0.970), (0.001, 0.970)],
            segs=56,
        )
        _append_bm_part(bm, b_plate, 1, Matrix.Translation((0.0, y_head, 0.0)))

        for r_ring, n_noz in ((0.026, 8), (0.054, 16), (0.082, 22), (0.106, 26)):
            for kn in range(n_noz):
                ang_n = 2.0 * math.pi * kn / n_noz
                nx_p = r_ring * math.cos(ang_n)
                ny_p = y_head + r_ring * math.sin(ang_n)
                bn = bmesh.new()
                bmesh.ops.create_cone(bn, cap_ends=True, cap_tris=False, segments=8, radius1=0.0016, radius2=0.0022, depth=0.0045)
                _append_bm_part(bm, bn, 1, Matrix.Translation((nx_p, ny_p, 0.9665)))

        # 6. Adjustable riser slider clamp (z=0.545) + cylindrical brass hand-shower wand + smooth catenary hose
        b_sl = bmesh.new()
        _lathe_profile_bm(b_sl, [(0.010, 0.526), (0.0165, 0.528), (0.0165, 0.562), (0.010, 0.564)], segs=32)
        _append_bm_part(bm, b_sl, 0, Matrix.Translation((0.0, y_riser, 0.0)))

        b_br = bmesh.new()
        _sweep_tube_bm(
            b_br,
            [Vector((0.012, y_riser, 0.545)), Vector((0.042, y_riser + 0.004, 0.545)), Vector((0.072, y_riser + 0.008, 0.545))],
            0.0085,
            sides=16,
            cap_ends=True,
        )
        _append_bm_part(bm, b_br, 0)

        # Cylindrical hand-shower wand at x = +0.072m tilted 14 deg forward (+Y)
        wand_xf = (
            Matrix.Translation((0.072, y_riser + 0.010, 0.545))
            @ Euler((-math.radians(14.0), 0.0, 0.0), "XYZ").to_matrix().to_4x4()
        )
        b_wnd = bmesh.new()
        _lathe_profile_bm(
            b_wnd,
            [
                (0.001, -0.072), (0.0105, -0.072), (0.0115, -0.050),
                (0.0132, -0.048), (0.0132, 0.088), (0.0155, 0.098),
                (0.0155, 0.148), (0.0140, 0.150), (0.001, 0.150),
            ],
            segs=36,
        )
        _append_bm_part(bm, b_wnd, 0, wand_xf)

        # Dark spray face on front (+Y) of upper hand-shower wand
        b_wf = bmesh.new()
        bmesh.ops.create_cone(b_wf, cap_ends=True, cap_tris=False, segments=24, radius1=0.018, radius2=0.018, depth=0.004)
        for v in b_wf.verts:
            v.co.z *= 1.35
        _append_bm_part(bm, b_wf, 1, wand_xf @ Matrix.Translation((0.0, 0.0145, 0.122)) @ rot_to_y)

        # Continuous catenary flexible hose from mixer bottom (0.052, -0.154, 0.080) -> U-loop z=0.007 -> wand base!
        wand_bot = wand_xf @ Vector((0.0, 0.0, -0.070))
        wand_dir = (wand_xf.to_3x3() @ Vector((0.0, 0.0, -1.0))).normalized()
        p0 = Vector((0.052, y_riser, 0.082))
        p1 = Vector((0.054, y_riser + 0.006, 0.007))
        p2 = Vector((0.068, y_riser + 0.026, 0.007))
        p3 = wand_bot + wand_dir * 0.11
        p4 = wand_bot

        def _cubic_bez(a: Vector, b: Vector, c: Vector, d: Vector, t: float) -> Vector:
            u = 1.0 - t
            return a * (u ** 3) + b * (3.0 * (u ** 2) * t) + c * (3.0 * u * (t ** 2)) + d * (t ** 3)

        cat_pts: list[Vector] = []
        for k in range(25):
            t = k / 24.0
            cat_pts.append(_cubic_bez(p0, Vector((0.052, y_riser + 0.002, 0.024)), p1, p1.lerp(p2, 0.5), t))
        for k in range(1, 29):
            t = k / 28.0
            cat_pts.append(_cubic_bez(p1.lerp(p2, 0.5), p2, p3, p4, t))
        # Clamp minimum centerline z to 0.0070 so bottom of r=0.0070 hose sits right on z=0.000m
        for pt in cat_pts:
            pt.z = max(0.0070, pt.z)
        b_cat = bmesh.new()
        _sweep_tube_bm(b_cat, cat_pts, 0.0068, sides=16, cap_ends=True)
        _append_bm_part(bm, b_cat, 0)

        obj = _new_obj("ThermostaticRainShowerSet", bm, m_brass)
        obj.data.materials.append(m_dark)
        _finalize_and_save(raw_out_dir / "om_shower_set.blend", rep_m=0.25, angle_deg=44.0)

    if _want("om_pillow_creased"):
        build_om_pillow_creased()
    if _want("om_bay_cushion_piped"):
        build_om_bay_cushion_piped()
    if _want("om_bedding_set_plush"):
        build_om_bedding_set_plush()
    if _want("om_plant_olive_pot"):
        build_om_plant_olive_pot()
    if _want("om_floral_vase_hydrangea"):
        build_om_floral_vase_hydrangea()
    if _want("om_wall_sconce_pleated"):
        build_om_wall_sconce_pleated()
    if _want("om_decor_bottles"):
        build_om_decor_bottles()
    if _want("om_books_set_a"):
        build_om_books_set_a()
    if _want("om_books_set_b"):
        build_om_books_set_b()
    if _want("om_faucet_kitchen"):
        build_om_faucet_kitchen()
    if _want("om_shower_set"):
        build_om_shower_set()


# ============================================================================
# Outer `.venv` Driver Mode
# ============================================================================


def build_and_register_all(repo_root: Path | None = None, only_ids: set[str] | None = None) -> dict[str, object]:
    root = (repo_root or Path(__file__).resolve().parent.parent).resolve()
    src_dir = root / "src"
    if str(src_dir) not in sys.path:
        sys.path.insert(0, str(src_dir))

    from hd.assets.normalizer import find_blender_binary, prep_asset
    from hd.assets.registry import default_library_dir, register_verified_asset

    blender_bin = find_blender_binary()
    if blender_bin is None:
        raise RuntimeError("Blender binary not found; cannot build high-poly soft assets.")

    selected_specs = [s for s in ASSET_SPECS if only_ids is None or str(s["asset_id"]) in only_ids]
    if not selected_specs:
        raise ValueError(f"No matching ASSET_SPECS for --only={sorted(only_ids or ())}")

    lib_dir = default_library_dir(root)
    results: list[dict[str, object]] = []
    total_bytes = 0

    with tempfile.TemporaryDirectory(prefix="hd_soft_assets_") as tmp_str:
        tmp_dir = Path(tmp_str)
        raw_dir = tmp_dir / "raw"
        work_assets = tmp_dir / "work_assets"

        cmd = [
            blender_bin,
            "-b",
            "--factory-startup",
            "--python-exit-code",
            "1",
            "-P",
            str(Path(__file__).resolve()),
            "--",
            "--generate-raw",
            str(raw_dir),
        ]
        if only_ids is not None:
            cmd.append(",".join(sorted(only_ids)))

        proc = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
        if proc.returncode != 0:
            raise RuntimeError(
                f"Blender raw soft-asset build failed (rc={proc.returncode}):\n{proc.stdout}\n{proc.stderr}"
            )

        for spec in selected_specs:
            aid = str(spec["asset_id"])
            raw_blend = raw_dir / f"{aid}.blend"
            if not raw_blend.is_file():
                raise FileNotFoundError(f"Expected raw asset blend missing: {raw_blend}")

            size_mm = tuple(float(v) for v in spec["size_mm"])  # type: ignore[union-attr]
            prep_asset(
                raw_blend,
                aid,
                size_mm,  # type: ignore[arg-type]
                work_assets,
                align_front_deg=0.0,
                preserve_xy_aspect=bool(spec["preserve_xy_aspect"]),
                max_faces=int(spec["max_faces"]),  # type: ignore[arg-type]
                save_blend=True,
            )
            reg = register_verified_asset(
                work_assets / aid,
                category=str(spec["category"]),
                tags=list(spec["tags"]),  # type: ignore[arg-type]
                library_dir=lib_dir,
                notes=str(spec["notes"]),
            )
            glb_p = Path(str(reg["normalized_glb"]))
            blend_p = Path(str(reg["normalized_blend"]))
            glb_kb = round(glb_p.stat().st_size / 1024.0, 1)
            blend_kb = round(blend_p.stat().st_size / 1024.0, 1)
            total_bytes += glb_p.stat().st_size + blend_p.stat().st_size
            results.append(
                {
                    "asset_id": aid,
                    "category": spec["category"],
                    "size_mm": list(size_mm),
                    "glb_kb": glb_kb,
                    "blend_kb": blend_kb,
                }
            )

    index_txt = (lib_dir / "index.json").read_text(encoding="utf-8")
    if "/Users/" in index_txt:
        raise AssertionError(f"Non-portable /Users/ path leaked into {lib_dir / 'index.json'}")
    for meta_p in sorted(lib_dir.glob("*/meta.json")):
        if "/Users/" in meta_p.read_text(encoding="utf-8"):
            raise AssertionError(f"Non-portable /Users/ path leaked into {meta_p}")

    return {
        "ok": True,
        "built_count": len(results),
        "total_new_weight_mb": round(total_bytes / (1024.0 * 1024.0), 2),
        "assets": results,
    }


def _main() -> int:
    if "--" in sys.argv:
        w_argv = sys.argv[sys.argv.index("--") + 1 :]
        if len(w_argv) in (2, 3) and w_argv[0] == "--generate-raw":
            only_w = {s.strip() for s in w_argv[2].split(",") if s.strip()} if len(w_argv) == 3 else None
            _run_blender_worker(Path(w_argv[1]), only_ids=only_w)
            return 0
    parser = argparse.ArgumentParser(description="Build & register sculpted/cloth-simulated 3D soft & decor assets.")
    parser.add_argument("--only", type=str, default="", help="Optional comma-separated asset_ids to rebuild.")
    args = parser.parse_args()
    only_set = {s.strip() for s in args.only.split(",") if s.strip()} or None
    summary = build_and_register_all(only_ids=only_set)
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(_main())
