"""Pure Blender (`bpy`/`bmesh`/`mathutils`) standalone cabinet studio builder & 3-mode renderer."""
from __future__ import annotations
import json, math, re, shutil, sys
from html import escape
from pathlib import Path
import bmesh, bpy  # type: ignore[import-not-found]
from mathutils import Vector  # type: ignore[import-not-found]

STUDIO_MAT_SPECS = [
    ("walnut", "SmokedWalnut", "#462D1D", 0.28, 0.0, 1.0, 0.0, "smoked_walnut", 1.00, 0.62, 0.28, 0.22), ("door", "ChampagneLacquer", "#DDD0BC", 0.25, 0.0, 1.0, 0.0, "limewash_plaster", 2.40, 0.10, 0.44, 0.15),
    ("pearl_mosaic", "PearlMosaic", "#EFEAE0", 0.15, 0.12, 1.0, 0.16, "pearl_mosaic", 0.65, 0.88, 0.76, 0.08), ("brass", "BrushedBrass", "#C29B5C", 0.22, 0.91, 1.0, 0.0, "", 1.00, 0.0, 0.0, 0.0),
    ("glass", "ClearGlass", "#E6F1F5", 0.02, 0.0, 0.14, 0.0, "", 1.00, 0.0, 0.0, 0.0), ("led_warm", "WarmLED3000K", "#FFD58E", 0.20, 0.0, 1.0, 6.2, "", 0.50, 0.0, 0.0, 0.0),
    ("dark_metal", "DarkMetal", "#26211E", 0.26, 0.86, 1.0, 0.0, "", 1.00, 0.0, 0.0, 0.0), ("metal", "ChampagneMetal", "#BD9E69", 0.24, 0.88, 1.0, 0.0, "", 1.00, 0.0, 0.0, 0.0),
    ("ceramic", "CeramicWhite", "#F8F7F3", 0.10, 0.0, 1.0, 0.0, "", 1.00, 0.0, 0.85, 0.04), ("warm_marble", "WarmCalacatta", "#EFE9DD", 0.13, 0.0, 1.0, 0.0, "warm_calacatta", 1.50, 0.30, 0.80, 0.05),
]


def _safe_id(raw: str) -> str:
    return re.sub(r"[^A-Za-z0-9_.-]+", "_", raw).strip("_") or "id"

def _hide_rays(obj) -> None:
    for tgt, attrs in ((obj, ("visible_camera", "visible_glossy", "visible_transmission")), (getattr(obj, "cycles_visibility", None), ("camera", "glossy", "transmission"))):
        for a in (attrs if tgt is not None else ()):
            if hasattr(tgt, a): setattr(tgt, a, False)

def _build_studio_materials(tex_dir: Path | None):
    mats, repeats, dae_meta, img_cache = {}, {}, {"_DefaultMat": ((0.82, 0.79, 0.74, 1.0), None)}, {}
    def _tex(nt, tc, fp: Path, *, nc: bool = False):
        k = f"{fp}|{'nc' if nc else 's'}"
        if k not in img_cache:
            im = bpy.data.images.load(str(fp))
            if nc and hasattr(im, "colorspace_settings"): im.colorspace_settings.name = "Non-Color"
            img_cache[k] = im
        nd = nt.nodes.new("ShaderNodeTexImage")
        nd.image = img_cache[k]
        nt.links.new(tc.outputs["UV"], nd.inputs["Vector"])
        return nd

    for key, name, hx, rough, met, alpha, emit, stem, rep_m, nor_s, coat_w, coat_r in STUDIO_MAT_SPECS:
        c = hx.lstrip("#")
        rgba = (int(c[0:2], 16) / 255.0, int(c[2:4], 16) / 255.0, int(c[4:6], 16) / 255.0, alpha)
        mat = bpy.data.materials.new(name)
        mat.use_nodes, mat.diffuse_color, repeats[key] = True, rgba, rep_m
        nt, tex_fp = mat.node_tree, ((tex_dir / f"{stem}.jpg") if (tex_dir and stem) else None)
        has_tex = tex_fp is not None and tex_fp.is_file()
        dae_meta[name], bsdf = (rgba, tex_fp if (has_tex and key != "door") else None), nt.nodes.get("Principled BSDF")
        if bsdf is not None:
            for ik, val in (("Base Color", rgba), ("Roughness", rough), ("Metallic", met), ("Alpha", alpha)):
                if ik in bsdf.inputs and (ik != "Alpha" or alpha < 1.0): bsdf.inputs[ik].default_value = val
            if has_tex and tex_fp is not None:
                tc = nt.nodes.new("ShaderNodeTexCoord")
                ti = _tex(nt, tc, tex_fp)
                if key == "door":
                    mix = nt.nodes.new("ShaderNodeMix")
                    mix.data_type, mix.inputs["Factor"].default_value, mix.inputs["B"].default_value = "RGBA", 0.70, rgba
                    nt.links.new(ti.outputs["Color"], mix.inputs["A"]); nt.links.new(mix.outputs["Result"], bsdf.inputs["Base Color"])
                else:
                    nt.links.new(ti.outputs["Color"], bsdf.inputs["Base Color"])
                rgh_fp, nor_fp = tex_dir / f"{stem}_rough.jpg", tex_dir / f"{stem}_nor.jpg"  # type: ignore[operator]
                if rgh_fp.is_file() and key != "door" and "Roughness" in bsdf.inputs:
                    nt.links.new(_tex(nt, tc, rgh_fp, nc=True).outputs["Color"], bsdf.inputs["Roughness"])
                if nor_s > 0.0 and nor_fp.is_file() and "Normal" in bsdf.inputs:
                    nm = nt.nodes.new("ShaderNodeNormalMap"); nm.inputs["Strength"].default_value = nor_s
                    nt.links.new(_tex(nt, tc, nor_fp, nc=True).outputs["Color"], nm.inputs["Color"]); nt.links.new(nm.outputs["Normal"], bsdf.inputs["Normal"])
            if emit > 0.0 and "Emission Strength" in bsdf.inputs:
                bsdf.inputs["Emission Color"].default_value, bsdf.inputs["Emission Strength"].default_value = rgba, emit
            if coat_w > 0.0 and "Coat Weight" in bsdf.inputs:
                bsdf.inputs["Coat Weight"].default_value, bsdf.inputs["Coat Roughness"].default_value = coat_w, coat_r
        if alpha < 1.0 and hasattr(mat, "blend_method"): mat.blend_method = "BLEND"
        mats[key] = mat
    return mats, repeats, dae_meta

def _build_panel_object(idx: int, part: dict[str, object], mats: dict[str, object], repeats: dict[str, float], col_carcass, col_fronts):
    lgrp, role, mk, grain, cyl_axis = str(part.get("layer_group") or "carcass"), str(part.get("role") or "carcass"), str(part.get("material") or "walnut"), str(part.get("grain_axis") or "Z"), part.get("cyl_axis")
    cx, cy, cz = (float(v) / 1000.0 for v in part["center_mm"])  # type: ignore[union-attr]
    sx, sy, sz = (max(0.001, float(v) / 1000.0) for v in part["size_mm"])  # type: ignore[union-attr]
    oname, bm = f"{'Front' if lgrp == 'fronts' else 'Carcass'}_{idx:03d}_{_safe_id(str(part.get('code', 'P')))}_{role}", bmesh.new()
    if cyl_axis in {"Z", "X"}:
        bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=24, radius1=0.5, radius2=0.5, depth=1.0)
        for v in bm.verts:
            if cyl_axis == "X": v.co.x, v.co.y, v.co.z = v.co.z, v.co.y, -v.co.x
            v.co.x, v.co.y, v.co.z = v.co.x * sx, v.co.y * sy, v.co.z * sz
    else:
        bmesh.ops.create_cube(bm, size=1.0)
        for v in bm.verts: v.co.x, v.co.y, v.co.z = v.co.x * sx, v.co.y * sy, v.co.z * sz
        if min(sx, sy, sz) >= 0.010:
            bmesh.ops.bevel(bm, geom=bm.edges[:], offset=min(0.0015, min(sx, sy, sz) * 0.18), segments=1, profile=0.5, affect="EDGES")
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
    mesh = bpy.data.meshes.new(oname); bm.to_mesh(mesh); bm.free()
    if cyl_axis in {"Z", "X"}:
        for poly in mesh.polygons: poly.use_smooth = abs(poly.normal.z if cyl_axis == "Z" else poly.normal.x) < 0.75
    rep, ou, ov, uv_layer = repeats.get(mk, 1.0), (idx * 0.173) % 1.0, (idx * 0.317) % 1.0, mesh.uv_layers.new(name="UVMap")
    for poly in mesh.polygons:
        nx, ny, nz = abs(poly.normal.x), abs(poly.normal.y), abs(poly.normal.z)
        mode = 2 if (nz >= nx and nz >= ny) else (1 if ny >= nx else 0)
        for l_idx in poly.loop_indices:
            co = mesh.vertices[mesh.loops[l_idx].vertex_index].co
            wx, wy, wz = cx + co.x, cy + co.y, cz + co.z
            u, vc = ((-wy, wx) if mode == 2 else ((-wz, wx) if mode == 1 else (-wz, wy))) if grain == "X" else (((wx, wy) if mode == 2 else ((wx, wz) if mode == 1 else (-wz, wy))) if grain == "Y" else ((wx, wy) if mode == 2 else ((wx, wz) if mode == 1 else (wy, wz))))
            uv_layer.data[l_idx].uv = (u / rep + ou, vc / rep + ov)
    obj = bpy.data.objects.new(oname, mesh); obj.location = (cx, cy, cz)
    obj.data.materials.append(mats.get(mk) or mats["walnut"])
    if mk in {"glass", "led_warm"} and hasattr(obj, "visible_shadow"): obj.visible_shadow = False
    (col_fronts if lgrp == "fronts" else col_carcass).objects.link(obj)
    return obj

def _export_cabinet_collada(col_carcass, col_fronts, dae_meta: dict[str, tuple[tuple[float, float, float, float], Path | None]], out_dae: Path) -> None:
    groups = [("01_Carcass_Panels", list(col_carcass.objects)), ("02_Doors_Fronts", list(col_fronts.objects))]
    used_names = {"_DefaultMat", *(sm.name for _, objs in groups for o in objs for sm in o.data.materials if sm is not None)}
    out_dae.parent.mkdir(parents=True, exist_ok=True)
    tex_out, images_xml, effects_xml, mats_xml, copied, mat_syms = out_dae.parent / "textures", [], [], [], {}, {}
    for mname in sorted(used_names):
        sid, ((r, g, b, a), tex_fp) = _safe_id(mname), dae_meta.get(mname, ((0.82, 0.79, 0.74, 1.0), None))
        has_tex = tex_fp is not None and tex_fp.is_file()
        if has_tex and tex_fp is not None:
            tex_out.mkdir(parents=True, exist_ok=True)
            if tex_fp.name not in copied:
                copied[tex_fp.name] = f"img_{_safe_id(tex_fp.stem)}"; shutil.copy2(tex_fp, tex_out / tex_fp.name)
                images_xml.append(f'    <image id="{copied[tex_fp.name]}" name="{escape(tex_fp.stem)}"><init_from>textures/{escape(tex_fp.name)}</init_from></image>')
            newp, diff = f'<newparam sid="{sid}_s"><surface type="2D"><init_from>{copied[tex_fp.name]}</init_from></surface></newparam><newparam sid="{sid}_p"><sampler2D><source>{sid}_s</source></sampler2D></newparam>', f'<diffuse><texture texture="{sid}_p" texcoord="UV0"/></diffuse>'
        else:
            newp, diff = "", f"<diffuse><color>{r:.3f} {g:.3f} {b:.3f} 1</color></diffuse>"
        mat_syms[mname] = (f"mat_{sid}", f"msym_{sid}", has_tex)
        tr = f'<transparent opaque="A_ONE"><color>1 1 1 1</color></transparent><transparency><float>{a:.3f}</float></transparency>' if a < 0.98 else ""
        effects_xml.append(f'    <effect id="fx_{sid}"><profile_COMMON>{newp}<technique sid="common"><lambert>{diff}{tr}</lambert></technique></profile_COMMON></effect>')
        mats_xml.append(f'    <material id="mat_{sid}" name="{escape(mname)}"><instance_effect url="#fx_{sid}"/></material>')

    geoms_xml, nodes_xml = [], []
    for grp_name, objs in groups:
        children: list[str] = []
        for obj in objs:
            mesh, ox, oy, oz = obj.data, obj.location.x, obj.location.y, obj.location.z
            if not mesh.polygons: continue
            pos_s = " ".join(f"{(ox + v.co.x) * 1000.0:.2f} {(oy + v.co.y) * 1000.0:.2f} {(oz + v.co.z) * 1000.0:.2f}" for v in mesh.vertices)
            mat_id, sym, htex = mat_syms[mesh.materials[0].name if (len(mesh.materials) > 0 and mesh.materials[0] is not None) else "_DefaultMat"]
            uv_lay, uv_vals, p_toks = mesh.uv_layers.active, [], []
            for poly in mesh.polygons:
                for l_idx in poly.loop_indices:
                    vi = mesh.loops[l_idx].vertex_index
                    if uv_lay is not None and htex:
                        p_toks.append(f"{vi} {len(uv_vals)}"); uv_vals.append(f"{uv_lay.data[l_idx].uv.x:.4f} {uv_lay.data[l_idx].uv.y:.4f}")
                    else:
                        p_toks.append(str(vi))
            gid, vc_s = f"geo_{_safe_id(obj.name)}", " ".join(str(poly.loop_total) for poly in mesh.polygons)
            uv_src = f'      <source id="{gid}-uv"><float_array id="{gid}-uva" count="{len(uv_vals) * 2}">{" ".join(uv_vals)}</float_array><technique_common><accessor source="#{gid}-uva" count="{len(uv_vals)}" stride="2"><param name="S" type="float"/><param name="T" type="float"/></accessor></technique_common></source>\n' if uv_vals else ""
            uv_in, b_uv = (f'<input semantic="TEXCOORD" source="#{gid}-uv" offset="1" set="0"/>', '<bind_vertex_input semantic="UV0" input_semantic="TEXCOORD" input_set="0"/>') if uv_vals else ("", "")
            geoms_xml.append(f'    <geometry id="{gid}" name="{escape(obj.name)}"><mesh>\n      <source id="{gid}-pos"><float_array id="{gid}-pa" count="{len(mesh.vertices) * 3}">{pos_s}</float_array><technique_common><accessor source="#{gid}-pa" count="{len(mesh.vertices)}" stride="3"><param name="X" type="float"/><param name="Y" type="float"/><param name="Z" type="float"/></accessor></technique_common></source>\n{uv_src}      <vertices id="{gid}-vtx"><input semantic="POSITION" source="#{gid}-pos"/></vertices>\n      <polylist material="{sym}" count="{len(mesh.polygons)}"><input semantic="VERTEX" source="#{gid}-vtx" offset="0"/>{uv_in}<vcount>{vc_s}</vcount><p>{" ".join(p_toks)}</p></polylist>\n    </mesh></geometry>')
            children.append(f'        <node id="n_{_safe_id(obj.name)}" name="{escape(obj.name)}"><instance_geometry url="#{gid}"><bind_material><technique_common><instance_material symbol="{sym}" target="#{mat_id}">{b_uv}</instance_material></technique_common></bind_material></instance_geometry></node>')
        if children: nodes_xml.append(f'      <node id="grp_{_safe_id(grp_name)}" name="{escape(grp_name)}">\n' + "\n".join(children) + "\n      </node>")
    img_lib = ["  <library_images>", *images_xml, "  </library_images>"] if images_xml else []
    out_dae.write_text("\n".join(['<?xml version="1.0" encoding="utf-8"?>', '<COLLADA xmlns="http://www.collada.org/2005/11/COLLADASchema" version="1.4.1">', '  <asset><unit name="millimeter" meter="0.001"/><up_axis>Z_UP</up_axis></asset>', *img_lib, "  <library_effects>", *effects_xml, "  </library_effects>", "  <library_materials>", *mats_xml, "  </library_materials>", "  <library_geometries>", *geoms_xml, "  </library_geometries>", '  <library_visual_scenes><visual_scene id="Scene" name="Scene">', *nodes_xml, "  </visual_scene></library_visual_scenes>", '  <scene><instance_visual_scene url="#Scene"/></scene>', "</COLLADA>"]), encoding="utf-8")

def _render_studio_views(scene, col_fronts, records: list[tuple[object, dict[str, object], tuple[float, float, float]]], overall_m: tuple[float, float, float], samples: int, renders: dict[str, str]) -> None:
    w_m, d_m, h_m = overall_m
    col_rig = bpy.data.collections.new("99_Studio_Rig"); scene.collection.children.link(col_rig)
    bd_mat, bm = bpy.data.materials.new("StudioBackdrop"), bmesh.new(); bd_mat.use_nodes = True
    bd_bsdf = bd_mat.node_tree.nodes.get("Principled BSDF")
    if bd_bsdf is not None: bd_bsdf.inputs["Base Color"].default_value, bd_bsdf.inputs["Roughness"].default_value = (0.88, 0.86, 0.82, 1.0), 0.88
    cr = 0.24
    xw, yb, yf, zt = max(15.0, w_m * 8.0), -d_m / 2.0 - cr - 0.05, d_m / 2.0 + 14.0, max(11.0, h_m * 4.5)
    rows = [(bm.verts.new((-xw, py, pz)), bm.verts.new((xw, py, pz))) for py, pz in [(yf, 0.0), *((yb + cr - cr * math.sin(i * math.pi / 16.0), cr - cr * math.cos(i * math.pi / 16.0)) for i in range(9)), (yb, zt)]]
    for (l0, r0), (l1, r1) in zip(rows, rows[1:]): bm.faces.new((l0, r0, r1, l1))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
    bd_mesh = bpy.data.meshes.new("StudioBackdrop"); bm.to_mesh(bd_mesh); bm.free()
    for p in bd_mesh.polygons: p.use_smooth = True
    bd_obj = bpy.data.objects.new("StudioBackdrop", bd_mesh); bd_obj.data.materials.append(bd_mat); col_rig.objects.link(bd_obj)

    scene.render.engine, scene.cycles.samples, scene.cycles.use_denoising, scene.cycles.use_adaptive_sampling = "CYCLES", max(4, samples), True, True
    scene.cycles.adaptive_threshold, scene.cycles.max_bounces, scene.cycles.transparent_max_bounces = 0.025, 4, 4
    if hasattr(scene.cycles, "denoiser") and "OPENIMAGEDENOISE" in {e.identifier for e in scene.cycles.bl_rna.properties["denoiser"].enum_items}:
        scene.cycles.denoiser = "OPENIMAGEDENOISE"
    prefs = bpy.context.preferences.addons.get("cycles")
    if prefs is not None and hasattr(prefs.preferences, "compute_device_type"):
        dev_enum = {e.identifier for e in prefs.preferences.bl_rna.properties["compute_device_type"].enum_items}
        for dt in ("METAL", "OPTIX", "CUDA"):
            if dt in dev_enum:
                prefs.preferences.compute_device_type = dt
                if hasattr(prefs.preferences, "get_devices"): prefs.preferences.get_devices()
                if any(getattr(d, "type", "") != "CPU" for d in getattr(prefs.preferences, "devices", [])):
                    for d in prefs.preferences.devices: d.use = True
                    scene.cycles.device = "GPU"; break
    if "AgX" in {e.identifier for e in scene.view_settings.bl_rna.properties["view_transform"].enum_items}:
        scene.view_settings.view_transform = "AgX"
        if "AgX - Medium High Contrast" in {e.identifier for e in scene.view_settings.bl_rna.properties["look"].enum_items}:
            scene.view_settings.look = "AgX - Medium High Contrast"
    scene.world = scene.world or bpy.data.worlds.new("CabinetStudioWorld"); scene.world.use_nodes = True
    bg = scene.world.node_tree.nodes.get("Background")
    if bg is not None: bg.inputs[0].default_value, bg.inputs[1].default_value = (0.92, 0.90, 0.86, 1.0), 0.45

    rk, tgt_mid = max(2.8, max(w_m, h_m) * 1.45), Vector((0.0, 0.0, h_m * 0.48))
    for lname, loc, sz, eng, col in (("KeySoftbox", (-rk * 0.68, d_m / 2.0 + rk * 0.82, h_m * 0.78 + 0.45), 2.0, 21.0 * rk * rk, (1.0, 0.96, 0.90)), ("FillSoftbox", (rk * 0.78, d_m / 2.0 + rk * 0.84, h_m * 0.44), 2.4, 9.5 * rk * rk, (0.95, 0.97, 1.0)), ("RimSoftbox", (0.0, d_m / 2.0 + 0.90, h_m + 1.35), 2.0, 72.0, (1.0, 0.95, 0.88))):
        ld = bpy.data.lights.new(lname, type="AREA"); ld.size, ld.energy, ld.color = sz, eng, col
        lo = bpy.data.objects.new(lname, ld); lo.location, lo.rotation_euler = loc, (tgt_mid - Vector(loc)).to_track_quat("-Z", "Y").to_euler()
        _hide_rays(lo); col_rig.objects.link(lo)
    led_lights = []
    for idx_l, (_, prt, loc_m) in enumerate([r for r in records if r[1].get("role") == "led_channel"][:18]):
        ld = bpy.data.lights.new(f"ShelfGlow_{idx_l}", type="POINT")
        ld.energy, ld.shadow_soft_size, ld.color = max(1.8, float(prt["size_mm"][0]) / 1000.0 * 4.2), 0.04, (1.0, 0.81, 0.52)  # type: ignore[index]
        lo = bpy.data.objects.new(f"ShelfGlow_{idx_l}", ld); lo.location = (loc_m[0], loc_m[1], loc_m[2] - 0.016)
        _hide_rays(lo); col_rig.objects.link(lo); led_lights.append(lo)

    scene.render.resolution_x, scene.render.resolution_y = 1600, 1200
    cam_d = bpy.data.cameras.new("StudioCam"); cam_d.sensor_fit, cam_d.sensor_width = "HORIZONTAL", 36.0
    cam_o = bpy.data.objects.new("StudioCam", cam_d); col_rig.objects.link(cam_o); scene.camera = cam_o

    def _aim_fit(lens_mm: float, target: Vector, eye_fn, fill: float) -> None:
        cam_d.lens, tan_x, tan_y = lens_mm, 18.0 / lens_mm, 13.5 / lens_mm
        pts = [Vector((o.location.x + sx, o.location.y + sy, o.location.z + sz)) for o, prt, _ in records for sx in (-float(prt["size_mm"][0]) / 2000.0, float(prt["size_mm"][0]) / 2000.0) for sy in (-float(prt["size_mm"][1]) / 2000.0, float(prt["size_mm"][1]) / 2000.0) for sz in (-float(prt["size_mm"][2]) / 2000.0, float(prt["size_mm"][2]) / 2000.0)]  # type: ignore[index]
        lo_d, hi_d = 0.4, 28.0
        for _ in range(22):
            mid, eye = 0.5 * (lo_d + hi_d), eye_fn(0.5 * (lo_d + hi_d))
            fwd = (target - eye).normalized(); rgt = fwd.cross(Vector((0.0, 0.0, 1.0))).normalized(); upv = rgt.cross(fwd).normalized()
            mx = max((99.0 if (p - eye).dot(fwd) <= 0.08 else max(abs((p - eye).dot(rgt)) / ((p - eye).dot(fwd) * tan_x), abs((p - eye).dot(upv)) / ((p - eye).dot(fwd) * tan_y))) for p in pts)
            lo_d, hi_d = (mid, hi_d) if mx > fill else (lo_d, mid)
        cam_o.location, cam_o.rotation_euler = eye_fn(hi_d), (target - eye_fn(hi_d)).to_track_quat("-Z", "Y").to_euler()

    def _shoot(out_str: str) -> None:
        fp, is_jpg = Path(out_str), Path(out_str).suffix.lower() in {".jpg", ".jpeg"}
        fp.parent.mkdir(parents=True, exist_ok=True)
        scene.render.image_settings.file_format = "JPEG" if is_jpg else "PNG"
        if is_jpg: scene.render.image_settings.quality = 94
        scene.render.filepath = str(fp.resolve()); bpy.ops.render.render(write_still=True)

    _aim_fit(38.0, tgt_mid, lambda dist: Vector((w_m * 0.42, d_m / 2.0 + dist, h_m * 0.50)), 0.76)
    if renders.get("closed_pbr"): _shoot(renders["closed_pbr"])
    if renders.get("open_carcass_pbr"):
        col_fronts.hide_render = True; _shoot(renders["open_carcass_pbr"]); col_fronts.hide_render = False
    if renders.get("exploded_clay"):
        clay = bpy.data.materials.new("StudioJoineryClay"); clay.use_nodes = True
        cnt = clay.node_tree; cnt.nodes.clear()
        cout, cbsdf, cao, cmix = cnt.nodes.new("ShaderNodeOutputMaterial"), cnt.nodes.new("ShaderNodeBsdfPrincipled"), cnt.nodes.new("ShaderNodeAmbientOcclusion"), cnt.nodes.new("ShaderNodeMix")
        cbsdf.inputs["Roughness"].default_value, cao.samples, cmix.data_type = 0.72, 12, "RGBA"
        cmix.inputs["A"].default_value, cmix.inputs["B"].default_value = (0.38, 0.35, 0.31, 1.0), (0.93, 0.90, 0.85, 1.0)
        if "Distance" in cao.inputs: cao.inputs["Distance"].default_value = 0.28
        cnt.links.new(cao.outputs["AO"], cmix.inputs["Factor"]); cnt.links.new(cmix.outputs["Result"], cbsdf.inputs["Base Color"]); cnt.links.new(cbsdf.outputs["BSDF"], cout.inputs["Surface"])
        saved_state = [(o, o.data.materials[0], getattr(o, "visible_shadow", True)) for o, _, _ in records]
        for o, _, _ in saved_state:
            o.data.materials[0] = clay
            if hasattr(o, "visible_shadow"): o.visible_shadow = True
        for obj, prt, (ox, oy, oz) in records:
            role, lgrp = str(prt.get("role", "")), str(prt.get("layer_group", "carcass"))
            dx, dy, dz = (0.0, 0.42, 0.0) if (lgrp == "fronts" or role in {"door_front", "flute_slat"}) else (((0.18 if ox > 0.02 else (-0.18 if ox < -0.02 else 0.0)), 0.14, 0.0) if role == "wrap_pilaster" else (((0.0, 0.0, 0.14) if oz >= h_m * 0.65 else ((0.0, 0.0, -0.14) if oz <= h_m * 0.25 else (0.18 if ox >= 0.0 else -0.18, 0.0, 0.0))) if role == "wrap_trim" else ((0.0, 0.0, -0.14) if role == "toe_kick" else ((0.0, -0.32, 0.0) if role == "back_panel" else (0.0, 0.0, 0.0)))))
            obj.location = (ox + dx, oy + dy, oz + dz)
        bd_obj.location = (0.0, -0.46, -0.22)
        if bd_bsdf is not None: bd_bsdf.inputs["Base Color"].default_value = (0.75, 0.73, 0.69, 1.0)
        for lo in led_lights: lo.hide_render = True
        _aim_fit(42.0, Vector((0.0, 0.05, h_m * 0.48)), lambda dist: Vector((w_m * 0.35 + dist * 0.52, d_m / 2.0 + dist * 0.86, h_m * 0.52 + dist * 0.14)), 0.78); _shoot(renders["exploded_clay"])
        bd_obj.location = (0.0, 0.0, 0.0)
        if bd_bsdf is not None: bd_bsdf.inputs["Base Color"].default_value = (0.88, 0.86, 0.82, 1.0)
        for (obj, _, orig), (o, prev_m, prev_s) in zip(records, saved_state):
            obj.location, o.data.materials[0] = orig, prev_m
            if hasattr(o, "visible_shadow"): o.visible_shadow = prev_s
        for lo in led_lights: lo.hide_render = False
        _aim_fit(38.0, tgt_mid, lambda dist: Vector((w_m * 0.42, d_m / 2.0 + dist, h_m * 0.50)), 0.76)

def run_cabinet_studio(job_path: Path) -> None:
    job = json.loads(job_path.read_text(encoding="utf-8"))
    compiled, tex_raw = job["compiled"], job.get("textures_dir")
    overall_m = tuple(float(v) / 1000.0 for v in compiled["spec"]["overall_mm"])
    tex_dir = Path(tex_raw) if (isinstance(tex_raw, str) and tex_raw and Path(tex_raw).is_dir()) else None
    bpy.ops.wm.read_factory_settings(use_empty=True); scene = bpy.context.scene
    col_carcass, col_fronts = bpy.data.collections.new("01_Carcass_Panels"), bpy.data.collections.new("02_Doors_Fronts")
    scene.collection.children.link(col_carcass); scene.collection.children.link(col_fronts)
    mats, repeats, dae_meta = _build_studio_materials(tex_dir)
    records = [(_build_panel_object(i, p, mats, repeats, col_carcass, col_fronts), p, tuple(float(v) / 1000.0 for v in p["center_mm"])) for i, p in enumerate(compiled.get("parts", []))]
    out_glb, out_dae, out_blend = Path(job["out_glb"]), Path(job["out_dae"]), Path(job["out_blend"])
    out_glb.parent.mkdir(parents=True, exist_ok=True); bpy.ops.object.select_all(action="DESELECT")
    for obj, _, _ in records: obj.select_set(True)
    if records: bpy.ops.export_scene.gltf(filepath=str(out_glb.resolve()), export_format="GLB", use_selection=True)
    _export_cabinet_collada(col_carcass, col_fronts, dae_meta, out_dae)
    if bool(job.get("render_views", True)) and records:
        _render_studio_views(scene, col_fronts, records, overall_m, int(job.get("samples", 28)), dict(job.get("renders", {})))  # type: ignore[arg-type]
    out_blend.parent.mkdir(parents=True, exist_ok=True); bpy.ops.wm.save_as_mainfile(filepath=str(out_blend.resolve()))

if __name__ == "__main__":
    argv = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else []
    if len(argv) != 1: raise SystemExit("Usage: blender -b -P bpy_cabinet_studio.py -- <studio_job.json>")
    run_cabinet_studio(Path(argv[0]))
