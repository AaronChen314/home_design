"""Headless Blender Python script template for 3D asset hygiene, normalization, and 2x2 quad previews."""

from __future__ import annotations

from pathlib import Path


def render_norm_bpy_script(
    source_path: Path, out_glb: Path, preview_png: Path,
    size_mm: tuple[float, float, float], align_front_deg: float,
    preserve_xy_aspect: bool, max_faces: int, *,
    quad_preview_png: Path | None = None, hygiene_json: Path | None = None,
    out_blend: Path | None = None,
) -> str:
    """Render deterministic headless Blender script for asset hygiene, GLB/.blend export, and quad sheet."""
    w_m, d_m, h_m = (round(v / 1000.0, 4) for v in size_mm)
    asset_dir = out_glb.resolve().parent
    stem_id = out_glb.stem[:-5] if out_glb.stem.endswith("_norm") else out_glb.stem
    quad_path = (quad_preview_png or (asset_dir / f"{stem_id}_quad_preview.png")).resolve()
    report_path = (hygiene_json or (asset_dir / "hygiene_report.json")).resolve()
    blend_str = str(out_blend.resolve()) if out_blend is not None else ""

    return f'''"""Auto-generated Blender asset hygiene, normalization & 2x2 cardinal preview script."""
import json, math, re
from pathlib import Path
import bpy
from mathutils import Vector

bpy.ops.wm.read_factory_settings(use_empty=True)
ext, src = {source_path.suffix.lower()!r}, {str(source_path.resolve())!r}
stripped_particle_modifiers = stripped_stray_curves = stripped_hair_ribbons = 0
stray_types = {{"CURVE", "CURVES", "HAIR", "POINTCLOUD"}}

if ext in {{".glb", ".gltf"}}: bpy.ops.import_scene.gltf(filepath=src)
elif ext == ".blend":
    with bpy.data.libraries.load(src, link=False) as (df, dt): dt.objects = list(df.objects)
    for o in [x for x in dt.objects if x is not None and x.type == "MESH"]: bpy.context.collection.objects.link(o)
elif ext == ".obj": bpy.ops.wm.obj_import(filepath=src)
elif ext == ".fbx": bpy.ops.import_scene.fbx(filepath=src)
else: raise ValueError(f"Unsupported 3D asset extension for Blender import: {{ext}}")

for stray in [o for o in list(bpy.data.objects) if o.type in stray_types]:
    stripped_stray_curves += 1
    stripped_particle_modifiers += sum(1 for m in stray.modifiers if m.type in {{"PARTICLE_SYSTEM", "NODES"}})
    bpy.data.objects.remove(stray, do_unlink=True)

raw_meshes = [o for o in bpy.context.scene.objects if o.type == "MESH" and not o.hide_render and len(o.data.vertices) >= 3]
if not raw_meshes:
    raise RuntimeError(f"No valid MESH objects imported from {{src}}")

def _dims(o):
    bb = [o.matrix_world @ Vector(c) for c in o.bound_box]
    return tuple(max(getattr(v, a) for v in bb) - min(getattr(v, a) for v in bb) for a in ("x", "y", "z"))

if len(raw_meshes) > 1:
    non_bg = [o for o in raw_meshes if max(_dims(o)[:2]) < 6.5]
    if non_bg:
        for drop in set(raw_meshes) - set(non_bg):
            bpy.data.objects.remove(drop, do_unlink=True)
        raw_meshes = non_bg

if len(raw_meshes) > 1:
    hair_toks = {{"hair", "fur", "fuzz", "haircard", "haircards", "whiskers", "strands"}}
    all_bb = [o.matrix_world @ Vector(c) for o in raw_meshes for c in o.bound_box]
    all_span = max(1e-4, *(max(getattr(v, a) for v in all_bb) - min(getattr(v, a) for v in all_bb) for a in ("x", "y", "z")))
    named_rib = {{o for o in raw_meshes if set(re.split(r"[^a-z0-9]+", o.name.lower())) & hair_toks}}
    micro_rib = {{o for o in raw_meshes if o not in named_rib and len(o.data.polygons) <= 16 and sorted(_dims(o))[2] < all_span * 0.08 and sorted(_dims(o))[0] < max(1e-5, sorted(_dims(o))[2] * 0.08)}}
    to_drop = named_rib | (micro_rib if len(micro_rib) >= 8 else set())
    kept = [o for o in raw_meshes if o not in to_drop]
    if to_drop and kept:
        for drop in to_drop:
            bpy.data.objects.remove(drop, do_unlink=True)
            stripped_hair_ribbons += 1
        raw_meshes = kept

fur_toks = {{"hair", "fur", "fuzz", "fringe", "strand", "strands", "carpet", "scatter", "particle"}}
bpy.ops.object.select_all(action="DESELECT")
for o in raw_meshes: o.select_set(True)
bpy.context.view_layer.objects.active = raw_meshes[0]
bpy.ops.object.make_single_user(object=True, obdata=True)
for o in raw_meshes:
    for mod in list(o.modifiers):
        ng = getattr(getattr(mod, "node_group", None), "name", "")
        if mod.type == "PARTICLE_SYSTEM" or (mod.type == "NODES" and (len(o.data.polygons) > 0 or (set(re.split(r"[^a-z0-9]+", f"{{mod.name}} {{ng}}".lower())) & fur_toks))):
            o.modifiers.remove(mod); stripped_particle_modifiers += 1
        elif mod.type == "SUBSURF":
            mod.levels, mod.render_levels = min(mod.levels, 1), min(mod.render_levels, 1)
bpy.ops.object.convert(target="MESH")
if len(bpy.context.selected_objects) > 1: bpy.ops.object.join()

root = bpy.context.view_layer.objects.active
root.name = "AssetRoot"
if len(root.data.polygons) > {max_faces}:
    dec = root.modifiers.new("HDDecimate", "DECIMATE")
    dec.ratio = max(0.05, {max_faces} / float(len(root.data.polygons)))
    bpy.ops.object.modifier_apply(modifier=dec.name)

transp_kw = ("glass", "sheer", "lens", "water", "transparent")
dark_kw = ("black", "iron", "steel", "dark", "charcoal", "bronze", "metal", "burner", "screen")
heal_rgba = (0.85, 0.82, 0.76, 1.0)
fixed_alpha_materials, healed_black_materials, seen_mats = [], [], set()

def _up_nodes(sock):
    out, stack = [], [lk.from_node for lk in sock.links]
    while stack:
        nd = stack.pop()
        if nd not in out:
            out.append(nd)
            stack.extend(lk.from_node for inp in nd.inputs for lk in inp.links)
    return out

for mat in root.data.materials:
    if mat is None or mat.name in seen_mats: continue
    seen_mats.add(mat.name)
    mlow = mat.name.lower()
    is_transp, is_dark_ok = any(k in mlow for k in transp_kw), any(k in mlow for k in dark_kw)
    if not getattr(mat, "use_nodes", False) or mat.node_tree is None:
        if not is_transp and float(mat.diffuse_color[3]) < 0.999:
            mat.diffuse_color = (*mat.diffuse_color[:3], 1.0); fixed_alpha_materials.append(mat.name)
        if sum(float(x) for x in mat.diffuse_color[:3]) < 0.05 and not is_dark_ok:
            mat.diffuse_color = heal_rgba; healed_black_materials.append(mat.name)
        continue
    nodes, links = mat.node_tree.nodes, mat.node_tree.links
    bsdf = next((n for n in nodes if n.type == "BSDF_PRINCIPLED"), None)
    if not is_transp:
        afix = False
        if bsdf is not None and "Alpha" in bsdf.inputs:
            a_in = bsdf.inputs["Alpha"]
            if a_in.is_linked or float(a_in.default_value) < 0.999:
                for lk in list(a_in.links): links.remove(lk)
                afix = True
            a_in.default_value = 1.0
        if hasattr(mat, "blend_method") and mat.blend_method != "OPAQUE": mat.blend_method, afix = "OPAQUE", True
        if hasattr(mat, "surface_render_method") and mat.surface_render_method == "BLENDED": mat.surface_render_method, afix = "DITHERED", True
        if float(mat.diffuse_color[3]) < 0.999: mat.diffuse_color, afix = (*mat.diffuse_color[:3], 1.0), True
        if afix: fixed_alpha_materials.append(mat.name)
    dead_tex = [n for n in nodes if n.type == "TEX_IMAGE" and (getattr(n, "image", None) is None or len(n.image.pixels) == 0)]
    for dn in dead_tex:
        for osock in dn.outputs:
            for lk in list(osock.links): links.remove(lk)
    if bsdf is None or "Base Color" not in bsdf.inputs:
        if dead_tex or (sum(float(x) for x in mat.diffuse_color[:3]) < 0.05 and not is_dark_ok):
            bsdf = bsdf or nodes.new("ShaderNodeBsdfPrincipled")
            out_nd = next((n for n in nodes if n.type == "OUTPUT_MATERIAL"), None) or nodes.new("ShaderNodeOutputMaterial")
            links.new(bsdf.outputs["BSDF"], out_nd.inputs["Surface"])
            bsdf.inputs["Base Color"].default_value = mat.diffuse_color = heal_rgba
            healed_black_materials.append(mat.name)
        continue
    bc_in = bsdf.inputs["Base Color"]
    rgba = tuple(float(x) for x in bc_in.default_value)
    vtex = [n for n in _up_nodes(bc_in) if n.type == "TEX_IMAGE" and getattr(n, "image", None) is not None and len(n.image.pixels) > 0 and getattr(n.image.colorspace_settings, "name", "sRGB") not in {{"Non-Color", "Raw"}}]
    if bc_in.is_linked and vtex:
        px = vtex[0].image.pixels
        samples = px[:: max(1, (len(px) // 4) // 400) * 4]
        cnt = max(1, len(samples) // 4)
        rgba = tuple(min(1.0, (sum(samples[i::4]) / cnt) ** 0.85) for i in range(3)) + (1.0,)
        bc_in.default_value = rgba
    elif dead_tex or (sum(rgba[:3]) < 0.05 and not is_dark_ok):
        for lk in list(bc_in.links):
            links.remove(lk)
        rgba = heal_rgba
        bc_in.default_value = rgba
        healed_black_materials.append(mat.name)
    mat.diffuse_color = rgba

for extra in [o for o in list(bpy.data.objects) if o != root]:
    bpy.data.objects.remove(extra, do_unlink=True)
bpy.ops.object.select_all(action="DESELECT")
root.select_set(True)
bpy.context.view_layer.objects.active = root
bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
root.rotation_mode, root.rotation_euler = "XYZ", (0.0, 0.0, math.radians({align_front_deg}))
bpy.ops.object.transform_apply(location=False, rotation=True, scale=False)

cur_w, cur_d, cur_h = (max(1e-6, v) for v in _dims(root))
s_xy = min({w_m} / cur_w, {d_m} / cur_d)
root.scale = (s_xy, s_xy, {h_m} / cur_h) if {bool(preserve_xy_aspect)} else ({w_m} / cur_w, {d_m} / cur_d, {h_m} / cur_h)
bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)

bb2 = [root.matrix_world @ Vector(c) for c in root.bound_box]
root.location = (root.location.x - (min(v.x for v in bb2) + max(v.x for v in bb2)) * 0.5, root.location.y - (min(v.y for v in bb2) + max(v.y for v in bb2)) * 0.5, root.location.z - min(v.z for v in bb2))
bpy.ops.object.transform_apply(location=True, rotation=False, scale=False)
if len(root.data.vertices) >= 400 and not root.data.has_custom_normals:
    if hasattr(bpy.ops.object, "shade_smooth_by_angle"):
        bpy.ops.object.shade_smooth_by_angle(angle=math.radians(46.0), keep_sharp_edges=True)
    else:
        for p_s in root.data.polygons: p_s.use_smooth = True
bpy.ops.export_scene.gltf(filepath={str(out_glb.resolve())!r}, export_format="GLB")
if {blend_str!r}:
    bpy.ops.wm.save_as_mainfile(filepath={blend_str!r}, compress=True)
Path({str(report_path)!r}).write_text(json.dumps({{"stripped_particle_modifiers": stripped_particle_modifiers, "stripped_stray_curves": stripped_stray_curves, "stripped_hair_ribbons": stripped_hair_ribbons, "fixed_alpha_materials": fixed_alpha_materials, "healed_black_materials": healed_black_materials}}, ensure_ascii=False, indent=2), encoding="utf-8")

bpy.ops.mesh.primitive_cube_add(size=1.0, location=(0.0, {d_m} * 0.58, 0.012))
bar = bpy.context.active_object
bar.scale = (max(0.18, {w_m} * 0.45), 0.045, 0.024)
rmat = bpy.data.materials.new("_FrontRed"); rmat.diffuse_color, rmat.roughness = (0.95, 0.06, 0.06, 1.0), 0.9
bar.data.materials.append(rmat)

cam_d = bpy.data.cameras.new("PrevCam"); cam_d.lens = 35.0
cam_o = bpy.data.objects.new("PrevCam", cam_d); bpy.context.collection.objects.link(cam_o)
dist = max({w_m}, {d_m}, {h_m}) * 1.95
eye, tgt = Vector((dist * 0.72, dist * 0.96, max(0.5, {h_m} * 1.25))), Vector((0.0, 0.0, {h_m} * 0.42))
cam_o.location, cam_o.rotation_euler = eye, (tgt - eye).to_track_quat("-Z", "Y").to_euler()
scn = bpy.context.scene
scn.camera, scn.render.engine = cam_o, "BLENDER_WORKBENCH"
scn.display.shading.light, scn.display.shading.color_type, scn.display.shading.show_cavity = "STUDIO", "MATERIAL", True
scn.render.resolution_x, scn.render.resolution_y, scn.render.filepath = 512, 512, {str(preview_png.resolve())!r}
bpy.ops.render.render(write_still=True)

span = max({w_m}, {d_m}, {h_m}, 0.05)
bt = max(0.02, span * 0.045)
bar.location, bar.scale = (0.0, {d_m} * 0.5 + bt * 1.1, bt * 0.5), (max(0.06, {w_m} * 0.55), bt, bt)
bpy.ops.mesh.primitive_cube_add(size=1.0, location=({w_m} * 0.5 + bt * 1.1, 0.0, bt * 0.5))
gbar = bpy.context.active_object; gbar.scale = (bt, max(0.06, {d_m} * 0.55), bt)
gmat = bpy.data.materials.new("_RightGreen"); gmat.diffuse_color, gmat.roughness = (0.06, 0.82, 0.14, 1.0), 0.9; gbar.data.materials.append(gmat)

qcam_d = bpy.data.cameras.new("QuadCam"); qcam_d.type, qcam_d.clip_start, qcam_d.clip_end = "ORTHO", 0.005, max(50.0, span * 20.0)
qcam_o = bpy.data.objects.new("QuadCam", qcam_d); bpy.context.collection.objects.link(qcam_o)
scn.camera, scn.render.resolution_x, scn.render.resolution_y = qcam_o, 200, 200
qd, mz = max(0.5, span * 2.5), {h_m} * 0.46
ez, quad_out, tiles = mz + qd * 0.16, Path({str(quad_path)!r}), {{}}
for tag, ev, osc, sr, sg in [("tl", Vector((0.0, qd, ez)), max({w_m}, {h_m} + bt * 2.0) * 1.30, True, False), ("tr", Vector((0.0, -qd, ez)), max({w_m}, {h_m} + bt * 2.0) * 1.30, False, False), ("bl", Vector((qd, 0.0, ez)), max({d_m}, {h_m} + bt * 2.0) * 1.30, False, True), ("br", Vector((-qd, 0.0, ez)), max({d_m}, {h_m} + bt * 2.0) * 1.30, False, False)]:
    bar.hide_render, gbar.hide_render, qcam_d.ortho_scale = (not sr), (not sg), max(0.08, osc)
    qcam_o.location, qcam_o.rotation_euler = ev, (Vector((0.0, 0.0, mz)) - ev).to_track_quat("-Z", "Y").to_euler()
    tp = quad_out.parent / f"_quad_tmp_{{tag}}.png"
    scn.render.filepath = str(tp)
    bpy.ops.render.render(write_still=True)
    im = bpy.data.images.load(str(tp))
    tiles[tag] = list(im.pixels[:])
    bpy.data.images.remove(im)
    tp.unlink(missing_ok=True)

qimg, qpx = bpy.data.images.new("QuadSheet", width=400, height=400, alpha=True), [0.0] * (400 * 400 * 4)
for r in range(200):
    s0, s1, b0, t0 = r * 800, (r + 1) * 800, r * 1600, (200 + r) * 1600
    qpx[b0 : b0 + 800], qpx[b0 + 800 : b0 + 1600] = tiles["bl"][s0:s1], tiles["br"][s0:s1]
    qpx[t0 : t0 + 800], qpx[t0 + 800 : t0 + 1600] = tiles["tl"][s0:s1], tiles["tr"][s0:s1]
div = [0.18, 0.20, 0.24, 1.0]
qpx[199 * 1600 : 201 * 1600] = div * 800
for y in range(400):
    qpx[y * 1600 + 796 : y * 1600 + 804] = div * 2
qimg.pixels[:] = qpx
qimg.filepath_raw, qimg.file_format = str(quad_out), "PNG"
qimg.save()
'''
