"""Pure Blender (`bpy`/`mathutils`) headless Clay & Cycles AgX + Gobo + IES PBR render-suite executor (stdlib + Blender only)."""
from __future__ import annotations

import json, math, sys
from pathlib import Path
import bpy  # type: ignore[import-not-found]
from mathutils import Vector  # type: ignore[import-not-found]

def _kelvin_rgb(temp_k: int) -> tuple[float, float, float]:
    frac = max(0.0, min(1.0, (max(2200.0, min(6500.0, float(temp_k))) - 2700.0) / 2800.0))
    return (1.0, round(0.86 + 0.12 * frac, 3), round(0.70 + 0.28 * frac, 3))

def _hide_emitter_rays(obj) -> None:
    for tgt, attrs in ((obj, ("visible_camera", "visible_glossy", "visible_transmission")), (getattr(obj, "cycles_visibility", None), ("camera", "glossy", "transmission"))):
        for a in (attrs if tgt is not None else ()):
            if hasattr(tgt, a): setattr(tgt, a, False)

def _set_shadow_only_rays(obj) -> None:
    for tgt, f_attrs, t_attr in ((obj, ("visible_camera", "visible_diffuse", "visible_glossy", "visible_transmission", "visible_volume_scatter"), "visible_shadow"), (getattr(obj, "cycles_visibility", None), ("camera", "diffuse", "glossy", "transmission", "scatter"), "shadow")):
        if tgt is not None:
            for a in f_attrs:
                if hasattr(tgt, a): setattr(tgt, a, False)
            if hasattr(tgt, t_attr): setattr(tgt, t_attr, True)

def _configure_compositor_glare(scene, *, enabled: bool) -> None:
    if hasattr(scene, "compositor_effects"):
        scene.compositor_effects.clear()
        if not enabled: return
        tree = bpy.data.node_groups.get("_SuiteGlare") or bpy.data.node_groups.new("_SuiteGlare", "CompositorNodeTree")
        tree.nodes.clear(); tree.interface.clear()
        for io in ("INPUT", "OUTPUT"): tree.interface.new_socket(name="Image", in_out=io, socket_type="NodeSocketColor")
        gin, gout, gl = tree.nodes.new("NodeGroupInput"), tree.nodes.new("NodeGroupOutput"), tree.nodes.new("CompositorNodeGlare")
        gl.inputs["Type"].default_value, gl.inputs["Quality"].default_value = "Fog Glow", "High"
        gl.inputs["Threshold"].default_value, gl.inputs["Strength"].default_value, gl.inputs["Size"].default_value = 1.9, 0.24, 0.28
        if "Tint" in gl.inputs: gl.inputs["Tint"].default_value = (1.0, 0.96, 0.90, 1.0)
        tree.links.new(gin.outputs["Image"], gl.inputs["Image"]); tree.links.new(gl.outputs["Image"], gout.inputs["Image"])
        eff = scene.compositor_effects.new("SuiteFogGlow"); eff.node_group, eff.enable_for_render = tree, True
    elif hasattr(scene, "node_tree"):
        scene.use_nodes = enabled
        if enabled and scene.node_tree is not None:
            nt = scene.node_tree; nt.nodes.clear()
            rl, gl, cp = nt.nodes.new("CompositorNodeRLayers"), nt.nodes.new("CompositorNodeGlare"), nt.nodes.new("CompositorNodeComposite")
            gl.glare_type, gl.quality, gl.threshold, gl.mix, gl.size = "FOG_GLOW", "HIGH", 1.9, -0.76, 6
            nt.links.new(rl.outputs["Image"], gl.inputs["Image"]); nt.links.new(gl.outputs["Image"], cp.inputs["Image"])

def _configure_cycles_gpu_and_agx(scene, samples: int) -> None:
    scene.render.engine, scene.cycles.samples, scene.cycles.use_denoising = "CYCLES", max(4, int(samples)), True
    try: scene.cycles.denoiser = "OPENIMAGEDENOISE"
    except TypeError: scene.cycles.use_denoising = True
    scene.cycles.use_adaptive_sampling, scene.cycles.adaptive_threshold = True, 0.02
    scene.cycles.max_bounces, scene.cycles.diffuse_bounces, scene.cycles.glossy_bounces, scene.cycles.transmission_bounces, scene.cycles.transparent_max_bounces = 7, 3, 4, 6, 8
    prefs = bpy.context.preferences.addons.get("cycles")
    if prefs is not None and hasattr(prefs.preferences, "compute_device_type"):
        for dev_type in ("METAL", "OPTIX", "CUDA"):
            ok = True
            try: prefs.preferences.compute_device_type = dev_type
            except TypeError: ok = False
            if not ok: continue
            if hasattr(prefs.preferences, "get_devices"): prefs.preferences.get_devices()
            if any(getattr(d, "type", "") != "CPU" for d in getattr(prefs.preferences, "devices", [])):
                for dev in prefs.preferences.devices: dev.use = (getattr(dev, "type", "") != "CPU")
                if hasattr(prefs.preferences, "metalrt"):
                    try: prefs.preferences.metalrt = "OFF"
                    except TypeError: ok = True
                scene.cycles.device = "GPU"; break
    vt = scene.view_settings
    try: vt.view_transform = "AgX"
    except TypeError: vt.view_transform = "Standard"
    if vt.view_transform == "AgX":
        for lk in ("AgX - Medium High Contrast", "Medium High Contrast"):
            try: vt.look = lk; break
            except TypeError: vt.look = "None"
    vt.exposure, scene.render.image_settings.file_format = 0.52, "PNG"

def _reset_light_collection(scene):
    if (col := bpy.data.collections.get("_SuiteLights")) is not None:
        for obj in list(col.objects):
            data = obj.data; bpy.data.objects.remove(obj, do_unlink=True)
            if isinstance(data, bpy.types.Light): bpy.data.lights.remove(data, do_unlink=True)
            elif isinstance(data, bpy.types.Mesh): bpy.data.meshes.remove(data, do_unlink=True)
        return col
    col = bpy.data.collections.new("_SuiteLights"); scene.collection.children.link(col); return col

def _add_light(col, name: str, ltype: str, loc: tuple[float, float, float]):
    ldata = bpy.data.lights.new(name, type=ltype); lobj = bpy.data.objects.new(name, ldata); lobj.location = loc; col.objects.link(lobj); return lobj, ldata

def _wire_ies_point_light(ldata, ies_filepath: str, strength: float, kelvin_k: float, soft_size: float) -> None:
    ldata.energy, ldata.shadow_soft_size, ldata.use_nodes = 1.0, soft_size, True
    nt = ldata.node_tree; nt.nodes.clear()
    out, em, ies, bb = nt.nodes.new("ShaderNodeOutputLight"), nt.nodes.new("ShaderNodeEmission"), nt.nodes.new("ShaderNodeTexIES"), nt.nodes.new("ShaderNodeBlackbody")
    ies.mode, ies.filepath, ies.inputs["Strength"].default_value, bb.inputs["Temperature"].default_value = "EXTERNAL", ies_filepath, strength, kelvin_k
    for s, d in ((bb.outputs["Color"], em.inputs["Color"]), (ies.outputs["Factor"], em.inputs["Strength"]), (em.outputs["Emission"], out.inputs["Surface"])): nt.links.new(s, d)

def _wire_blackbody_point_light(ldata, energy: float, kelvin_k: float, soft_size: float) -> None:
    ldata.energy, ldata.shadow_soft_size, ldata.color, ldata.use_nodes = energy, soft_size, (1.0, 0.56, 0.24), True
    nt = ldata.node_tree; nt.nodes.clear()
    out, em, bb = nt.nodes.new("ShaderNodeOutputLight"), nt.nodes.new("ShaderNodeEmission"), nt.nodes.new("ShaderNodeBlackbody")
    bb.inputs["Temperature"].default_value, em.inputs["Strength"].default_value = kelvin_k, 1.0
    nt.links.new(bb.outputs["Color"], em.inputs["Color"]); nt.links.new(em.outputs["Emission"], out.inputs["Surface"])

def _spawn_window_portals(col, portals: list[dict[str, object]]) -> None:
    for idx, wp in enumerate(portals):
        if not wp.get("is_exterior", True): continue
        cx, cy, cz = (float(v) for v in wp["center_m"])  # type: ignore[union-attr]
        p_obj, p_data = _add_light(col, f"WinPortal_{idx}", "AREA", (cx, cy, cz))
        p_data.shape, p_data.size, p_data.size_y = "RECTANGLE", max(0.20, float(wp["width_m"])), max(0.20, float(wp["height_m"]))  # type: ignore[arg-type]
        p_obj.rotation_euler = Vector([float(v) for v in wp["inward_dir"]]).to_track_quat("-Z", "Y").to_euler()  # type: ignore[union-attr]
        if hasattr(p_data, "cycles") and hasattr(p_data.cycles, "is_portal"): p_data.cycles.is_portal = True
        _hide_emitter_rays(p_obj)

def _build_gobo_material():
    mat = bpy.data.materials.get("_SuiteGoboFoliage") or bpy.data.materials.new("_SuiteGoboFoliage")
    mat.use_nodes = True; nt = mat.node_tree; nt.nodes.clear()
    out, tr, cr = nt.nodes.new("ShaderNodeOutputMaterial"), nt.nodes.new("ShaderNodeBsdfTransparent"), nt.nodes.new("ShaderNodeValToRGB")
    mx, nz, vo, tc = nt.nodes.new("ShaderNodeMix"), nt.nodes.new("ShaderNodeTexNoise"), nt.nodes.new("ShaderNodeTexVoronoi"), nt.nodes.new("ShaderNodeTexCoord")
    nz.inputs["Scale"].default_value, nz.inputs["Detail"].default_value, nz.inputs["Distortion"].default_value = 4.2, 5.0, 0.6
    vo.inputs["Scale"].default_value, mx.data_type, mx.inputs["Factor"].default_value = 7.5, "FLOAT", 0.35
    cr.color_ramp.elements[0].position, cr.color_ramp.elements[0].color = 0.415, (0.32, 0.34, 0.28, 1.0)
    cr.color_ramp.elements[1].position, cr.color_ramp.elements[1].color = 0.475, (1.0, 1.0, 1.0, 1.0)
    for s, d in ((tc.outputs["Generated"], nz.inputs["Vector"]), (tc.outputs["Generated"], vo.inputs["Vector"]), (nz.outputs["Factor"], mx.inputs["A"]), (vo.outputs["Distance"], mx.inputs["B"]), (mx.outputs["Result"], cr.inputs["Factor"]), (cr.outputs["Color"], tr.inputs["Color"]), (tr.outputs["BSDF"], out.inputs["Surface"])):
        nt.links.new(s, d)
    return mat

def _spawn_gobo_canopies(col, portals: list[dict[str, object]]) -> None:
    gmat = _build_gobo_material()
    for idx, wp in enumerate(portals):
        if not wp.get("is_exterior", True): continue
        out_v = Vector([float(v) for v in wp["outward_dir"]])  # type: ignore[union-attr]
        if out_v.length > 1e-6: out_v.normalize()
        wc = wp.get("wall_center_mm")
        w_cent = Vector([float(v) / 1000.0 for v in wc]) if (isinstance(wc, list) and len(wc) == 3) else (Vector([float(v) for v in wp["center_m"]]) - out_v * (float(wp.get("offset_mm", 650.0)) / 1000.0))  # type: ignore[union-attr,arg-type]
        hw, hh = max(0.22, float(wp["width_m"]) * 1.1), max(0.22, float(wp["height_m"]) * 1.1)  # type: ignore[arg-type]
        mesh = bpy.data.meshes.new(f"GoboCanopy_{idx}")
        mesh.from_pydata([(-hw, -hh, 0.0), (hw, -hh, 0.0), (hw, hh, 0.0), (-hw, hh, 0.0)], [], [(0, 1, 2, 3)])
        mesh.update(); mesh.materials.append(gmat)
        g_obj, in_v = bpy.data.objects.new(f"GoboCanopy_{idx}", mesh), Vector([float(v) for v in wp["inward_dir"]])  # type: ignore[union-attr]
        g_obj.location, g_obj.rotation_euler = tuple(w_cent + out_v * 1.55 + Vector((0.0, 0.0, 0.45))), Vector((in_v.x, in_v.y, -0.25)).to_track_quat("-Z", "Y").to_euler()
        _set_shadow_only_rays(g_obj); col.objects.link(g_obj)

def _build_clay_material():
    mat = bpy.data.materials.get("_SuitePureClay") or bpy.data.materials.new("_SuitePureClay")
    mat.use_nodes = True; nt = mat.node_tree; nt.nodes.clear()
    out, bsdf, ao, mix = nt.nodes.new("ShaderNodeOutputMaterial"), nt.nodes.new("ShaderNodeBsdfPrincipled"), nt.nodes.new("ShaderNodeAmbientOcclusion"), nt.nodes.new("ShaderNodeMix")
    bsdf.inputs["Roughness"].default_value = 0.76
    if "Specular IOR Level" in bsdf.inputs: bsdf.inputs["Specular IOR Level"].default_value = 0.25
    ao.samples, ao.inputs["Color"].default_value = 8, (0.83, 0.81, 0.77, 1.0)
    if "Distance" in ao.inputs: ao.inputs["Distance"].default_value = 0.38
    mix.data_type, mix.inputs["Factor"].default_value, mix.inputs["A"].default_value = "RGBA", 0.42, (0.83, 0.81, 0.77, 1.0)
    for s, d in ((ao.outputs["Color"], mix.inputs["B"]), (mix.outputs["Result"], bsdf.inputs["Base Color"]), (bsdf.outputs["BSDF"], out.inputs["Surface"])): nt.links.new(s, d)
    return mat

def _setup_world(scene, *, hdri_path: str | None, strength: float, warm_rgba: tuple[float, float, float, float], cam_strength: float = 1.18, rot_deg: float = 0.0, horizon_z: float = 0.0):
    world = scene.world or bpy.data.worlds.new("SuiteWorld"); scene.world, world.use_nodes = world, True
    nt = world.node_tree; nt.nodes.clear()
    out, bg = nt.nodes.new("ShaderNodeOutputWorld"), nt.nodes.new("ShaderNodeBackground"); bg.inputs["Strength"].default_value = strength
    if hdri_path and Path(hdri_path).is_file():
        tc, mp, env = nt.nodes.new("ShaderNodeTexCoord"), nt.nodes.new("ShaderNodeMapping"), nt.nodes.new("ShaderNodeTexEnvironment")
        mp.inputs["Rotation"].default_value[2], mp.inputs["Location"].default_value[2] = math.radians(rot_deg), horizon_z
        env.image = bpy.data.images.load(hdri_path, check_existing=True)
        bg_c, bg_b, lp = nt.nodes.new("ShaderNodeBackground"), nt.nodes.new("ShaderNodeBackground"), nt.nodes.new("ShaderNodeLightPath")
        vis_m, mul, mx_c, mx, bf = nt.nodes.new("ShaderNodeMath"), nt.nodes.new("ShaderNodeMath"), nt.nodes.new("ShaderNodeMixShader"), nt.nodes.new("ShaderNodeMixShader"), nt.nodes.new("ShaderNodeValue")
        bg_c.name, bg_c.inputs["Strength"].default_value, vis_m.operation, mul.operation = "CamHdriBg", cam_strength, "MAXIMUM", "MULTIPLY"
        bf.name, bf.outputs[0].default_value, bg_b.inputs["Color"].default_value, bg_b.inputs["Strength"].default_value = "BirdCamFac", 0.0, (0.87, 0.86, 0.84, 1.0), 1.0
        for s, d in ((tc.outputs["Generated"], mp.inputs["Vector"]), (mp.outputs["Vector"], env.inputs["Vector"]), (env.outputs["Color"], bg.inputs["Color"]), (env.outputs["Color"], bg_c.inputs["Color"]), (lp.outputs["Is Camera Ray"], vis_m.inputs[0]), (lp.outputs["Is Transmission Ray"], vis_m.inputs[1]), (vis_m.outputs[0], mx_c.inputs[0]), (bg.outputs["Background"], mx_c.inputs[1]), (bg_c.outputs["Background"], mx_c.inputs[2]), (lp.outputs["Is Camera Ray"], mul.inputs[0]), (bf.outputs[0], mul.inputs[1]), (mul.outputs[0], mx.inputs[0]), (mx_c.outputs["Shader"], mx.inputs[1]), (bg_b.outputs["Background"], mx.inputs[2]), (mx.outputs["Shader"], out.inputs["Surface"])):
            nt.links.new(s, d)
    else:
        bg.inputs["Color"].default_value = warm_rgba; nt.links.new(bg.outputs["Background"], out.inputs["Surface"])
    return bg

CUTAWAY_CLAY_COLORS: dict[str, tuple[float, float, float, float]] = {
    "WallCapMat": (0.28, 0.29, 0.32, 1.0), "OakParquet": (0.88, 0.86, 0.83, 1.0), "TravertineTile": (0.89, 0.88, 0.85, 1.0),
    "WindowGlass": (0.88, 0.91, 0.94, 0.18), "IvorySheer": (0.97, 0.97, 0.96, 0.38), "SmokedWalnut": (0.86, 0.84, 0.81, 1.0), "DarkBronze": (0.44, 0.44, 0.45, 1.0),
}
PURE_CLAY_COLORS: dict[str, tuple[float, float, float, float]] = {
    "WallCapMat": (0.42, 0.43, 0.45, 1.0), "WindowGlass": (0.90, 0.93, 0.96, 0.14), "IvorySheer": (0.97, 0.97, 0.96, 0.44),
}

def _configure_workbench_cutaway(scene, *, pure_clay: bool = False) -> list[tuple[object, tuple[float, ...], float, float]]:
    _configure_compositor_glare(scene, enabled=False)
    scene.render.engine, scene.render.image_settings.file_format = "BLENDER_WORKBENCH", "PNG"
    scene.view_settings.view_transform, scene.view_settings.exposure = "Standard", (0.04 if pure_clay else 0.30)
    scene.world = scene.world or bpy.data.worlds.new("CutawayWorld"); scene.world.color = (0.96, 0.97, 0.98)
    sh = scene.display.shading; sh.light, sh.color_type, sh.show_cavity = ("FLAT" if pure_clay else "STUDIO"), "MATERIAL", True
    for k, v in (("cavity_type", "BOTH"), ("cavity_ridge_factor", 1.25 if pure_clay else 1.55), ("cavity_valley_factor", 1.85 if pure_clay else 1.45), ("curvature_ridge_factor", 1.10), ("curvature_valley_factor", 1.35), ("show_object_outline", not pure_clay), ("object_outline_color", (0.17, 0.20, 0.24)), ("show_shadows", not pure_clay), ("shadow_intensity", 0.16)):
        if hasattr(sh, k): setattr(sh, k, v)
    cmap, base_col = (PURE_CLAY_COLORS, (0.95, 0.94, 0.92, 1.0)) if pure_clay else (CUTAWAY_CLAY_COLORS, (0.94, 0.93, 0.91, 1.0))
    saved = [(m, tuple(m.diffuse_color), m.roughness, m.metallic) for m in bpy.data.materials]
    for m in bpy.data.materials: m.diffuse_color, m.roughness, m.metallic = cmap.get(m.name.split(".")[0], base_col), 0.82, 0.0
    return saved

def _render_views_for_stage(scene, cam_obj, cam_data, views: list[dict[str, object]], stage_key: str, bg_node, bird_bg: float, room_bg: float, res_ovr: list[int] | None = None) -> None:
    for vcfg in views:
        if not isinstance(out_map := vcfg.get("outputs"), dict) or stage_key not in out_map: continue
        is_bird = str(vcfg.get("view")) == "birdseye"
        hide_ceil = bool(vcfg.get("hide_room_ceilings", is_bird))
        for obj in bpy.data.objects:
            if obj.name.startswith("Ceiling_"): obj.hide_render, obj.hide_viewport = hide_ceil, hide_ceil
        if bg_node is not None:
            bg_node.inputs["Strength"].default_value = bird_bg if is_bird else room_bg
            if scene.world and scene.world.node_tree and (bf := scene.world.node_tree.nodes.get("BirdCamFac")): bf.outputs[0].default_value = 1.0 if is_bird else 0.0
        cam_data.lens, cam_data.shift_y = float(vcfg["focal_mm"]), float(vcfg.get("shift_y", 0.0))  # type: ignore[arg-type]
        cam_data.clip_start, cam_data.clip_end = float(vcfg.get("clip_start", 0.12)), float(vcfg.get("clip_end", 200.0))  # type: ignore[arg-type]
        eye, tgt = Vector([float(x) for x in vcfg["eye_m"]]), Vector([float(x) for x in vcfg["target_m"]])  # type: ignore[union-attr]
        cam_obj.location, cam_obj.rotation_euler, scene.camera = eye, (tgt - eye).to_track_quat("-Z", "Y").to_euler(), cam_obj
        dof_fstop = vcfg.get("dof_fstop")
        cam_data.dof.use_dof = bool(dof_fstop is not None and float(dof_fstop) > 0.0)  # type: ignore[arg-type]
        if cam_data.dof.use_dof:
            cam_data.dof.aperture_fstop = float(dof_fstop)  # type: ignore[arg-type]
            cam_data.dof.focus_distance = float(vcfg.get("focus_distance_m") or (tgt - eye).length)  # type: ignore[arg-type]
        scene.render.resolution_x, scene.render.resolution_y = (int(res_ovr[0]), int(res_ovr[1])) if (isinstance(res_ovr, list) and len(res_ovr) == 2) else ((2560, 1440) if is_bird else (1920, 1080))
        out_fp = Path(str(out_map[stage_key])); out_fp.parent.mkdir(parents=True, exist_ok=True)
        scene.render.filepath = str(out_fp); bpy.ops.render.render(write_still=True)

def run_suite_render(job_path: Path) -> None:
    """Execute automated `"clay"`, `"pbr"`, `"both"`, or `"cutaway"` rendering from `render_suite_job.json`."""
    job = json.loads(job_path.read_text(encoding="utf-8"))
    scene, samples, stage = bpy.context.scene, int(job.get("samples", 32)), str(job.get("stage", "pbr"))
    views, portals = list(job.get("views", [])), list(job.get("window_portals", []))
    cam_data = bpy.data.cameras.new("SuiteCam"); cam_obj = bpy.data.objects.new("SuiteCam", cam_data); scene.collection.objects.link(cam_obj)
    room_centers = views[0].get("room_light_centers_m", []) if views else []

    if stage == "cutaway":
        saved_mats = _configure_workbench_cutaway(scene)
        _render_views_for_stage(scene, cam_obj, cam_data, views, "cutaway", None, 1.0, 1.0, job.get("resolution"))
        for m, dc, rgh, met in saved_mats: m.diffuse_color, m.roughness, m.metallic = dc, rgh, met
        return

    if stage in {"clay", "both"}:
        saved_glass = [(o, o.hide_render) for o in bpy.data.objects if "Glass" in o.name or "ShowerDoor" in o.name]
        for o, _ in saved_glass: o.hide_render = True
        if str(job.get("clay_engine", "workbench")) == "cycles":
            _configure_compositor_glare(scene, enabled=False); col = _reset_light_collection(scene)
            _configure_cycles_gpu_and_agx(scene, max(16, min(samples, 28)))
            bg = _setup_world(scene, hdri_path=None, strength=1.15, warm_rgba=(0.95, 0.94, 0.91, 1.0))
            sun_o, sun_d = _add_light(col, "ClaySun", "SUN", (0.0, 0.0, 9.0))
            sun_o.rotation_euler, sun_d.energy, sun_d.angle, sun_d.color = (math.radians(46.0), math.radians(12.0), math.radians(-36.0)), 2.0, math.radians(16.0), (1.0, 0.98, 0.94)
            _spawn_window_portals(col, portals)
            for idx, (rx, ry) in enumerate(room_centers):  # type: ignore[arg-type]
                ao_obj, ao_data = _add_light(col, f"ClayFill_{idx}", "AREA", (float(rx), float(ry), 2.35))
                ao_data.size, ao_data.energy, ao_data.color = 1.8, 75.0, (0.98, 0.97, 0.95); _hide_emitter_rays(ao_obj)
            bpy.context.view_layer.material_override = _build_clay_material()
            _render_views_for_stage(scene, cam_obj, cam_data, views, "clay", bg, 1.25, 0.95, job.get("resolution"))
            bpy.context.view_layer.material_override = None
        else:
            saved_mats = _configure_workbench_cutaway(scene, pure_clay=True)
            _render_views_for_stage(scene, cam_obj, cam_data, views, "clay", None, 1.0, 1.0, job.get("resolution"))
            for m, dc, rgh, met in saved_mats: m.diffuse_color, m.roughness, m.metallic = dc, rgh, met
        for o, prev_h in saved_glass: o.hide_render = prev_h

    if stage in {"pbr", "both"}:
        col = _reset_light_collection(scene)
        _configure_cycles_gpu_and_agx(scene, samples); _configure_compositor_glare(scene, enabled=True)
        hdri_p = job.get("hdri_path"); has_hdri = isinstance(hdri_p, str) and Path(hdri_p).is_file()
        bg = _setup_world(scene, hdri_path=str(hdri_p) if has_hdri else None, strength=1.95 if has_hdri else 1.15, warm_rgba=(0.97, 0.95, 0.90, 1.0), cam_strength=float(job.get("hdri_camera_strength", 1.18)), rot_deg=float(job.get("hdri_rotation_deg", 0.0)), horizon_z=float(job.get("hdri_horizon_z", 0.0)))
        sun_o, sun_d = _add_light(col, "GoldenSun", "SUN", (0.0, 0.0, 10.0))
        sun_o.rotation_euler, sun_d.energy, sun_d.angle, sun_d.color = (math.radians(52.0), math.radians(10.0), math.radians(-42.0)), (2.45 if has_hdri else 2.85), math.radians(2.4), (1.0, 0.95, 0.86)
        _spawn_window_portals(col, portals); _spawn_gobo_canopies(col, portals)

        ies_dl, raw_k, bath_cs = job.get("ies_downlight_path"), int(job.get("color_temp_k", 2850)), list(job.get("bath_centers_m", []))
        has_ies_dl, dl_kelvin = isinstance(ies_dl, str) and Path(ies_dl).is_file(), float(2850 if raw_k >= 3100 else min(3000, max(2700, raw_k)))
        dl_rgb = _kelvin_rgb(int(dl_kelvin))
        for idx, (dx, dy, dz) in enumerate(job.get("downlights_m", [])):
            in_b = any(math.hypot(float(dx) - float(bx), float(dy) - float(by)) < 2.2 for bx, by in bath_cs)
            dl_o, dl_d = _add_light(col, f"DownIES_{idx}" if has_ies_dl else f"DownSpot_{idx}", "POINT" if has_ies_dl else "SPOT", (float(dx), float(dy), float(dz)))
            if has_ies_dl: _wire_ies_point_light(dl_d, str(ies_dl), 145.0 if in_b else 96.0, dl_kelvin, 0.024 if in_b else 0.022)
            else: dl_d.energy, dl_d.color, dl_d.spot_size, dl_d.spot_blend, dl_d.shadow_soft_size = (92.0 if in_b else 64.0), dl_rgb, math.radians(62.0), 0.45, 0.05
            _hide_emitter_rays(dl_o)
        ies_cab, cab_list, n_bwash = job.get("ies_cabinet_path"), list(job.get("cabinet_lights_m", [])), int(job.get("bath_washer_count", 0))
        has_ies_cab, cab_rgb = isinstance(ies_cab, str) and Path(ies_cab).is_file(), _kelvin_rgb(2700)
        for idx, (cx, cy, cz) in enumerate(cab_list):
            is_bw = n_bwash > 0 and idx >= len(cab_list) - n_bwash
            cb_o, cb_d = _add_light(col, f"CabWash_{idx}", "POINT", (float(cx), float(cy), float(cz)))
            if has_ies_cab: _wire_ies_point_light(cb_d, str(ies_cab), 168.0 if is_bw else 40.0, 2750.0 if is_bw else 2700.0, 0.028 if is_bw else 0.015)
            else: cb_d.energy, cb_d.shadow_soft_size, cb_d.color = (82.0 if is_bw else 21.0), 0.02, cab_rgb
            _hide_emitter_rays(cb_o)
        ies_sc = job.get("ies_sconce_path"); has_ies_sc = isinstance(ies_sc, str) and Path(ies_sc).is_file()
        for idx, (sx, sy, sz) in enumerate(job.get("sconce_lights_m", [])):
            sc_o, sc_d = _add_light(col, f"SconceIES_{idx}", "POINT", (float(sx), float(sy), float(sz)))
            if has_ies_sc: _wire_ies_point_light(sc_d, str(ies_sc), 28.0, 2700.0, 0.024)
            else: sc_d.energy, sc_d.shadow_soft_size, sc_d.color = 16.0, 0.024, cab_rgb
            _hide_emitter_rays(sc_o)
        bounce_rgb = _kelvin_rgb(3200)
        for idx, (rx, ry) in enumerate(room_centers):  # type: ignore[arg-type]
            is_bath = any(math.hypot(float(rx) - float(bx), float(ry) - float(by)) < 0.25 for bx, by in bath_cs)
            fl_o, fl_d = _add_light(col, f"RoomBounce_{idx}", "AREA", (float(rx), float(ry), 2.36))
            fl_d.size, fl_d.energy, fl_d.color = 2.0, (8.5 if is_bath else 12.5), bounce_rgb; _hide_emitter_rays(fl_o)
        _render_views_for_stage(scene, cam_obj, cam_data, views, "pbr", bg, 1.18 if has_hdri else 1.05, 1.95 if has_hdri else 1.15, job.get("resolution"))
        _configure_compositor_glare(scene, enabled=False)

if __name__ == "__main__":
    argv = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else []
    if len(argv) != 1: raise SystemExit("Usage: blender -b scene.blend -P bpy_suite_render.py -- <render_suite_job.json>")
    run_suite_render(Path(argv[0]))
