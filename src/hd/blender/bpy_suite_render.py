"""Pure Blender (`bpy`/`mathutils`) headless Clay & Cycles PBR render-suite executor (stdlib + Blender only)."""

from __future__ import annotations

import json
import math
import sys
from pathlib import Path

import bpy  # type: ignore[import-not-found]
from mathutils import Vector  # type: ignore[import-not-found]


def _kelvin_rgb(temp_k: int) -> tuple[float, float, float]:
    t = max(2200.0, min(6500.0, float(temp_k)))
    frac = max(0.0, min(1.0, (t - 2700.0) / (5500.0 - 2700.0)))
    return (1.0, round(0.86 + 0.12 * frac, 3), round(0.70 + 0.28 * frac, 3))


def _hide_emitter_rays(obj) -> None:
    for attr in ("visible_camera", "visible_glossy", "visible_transmission"):
        if hasattr(obj, attr):
            setattr(obj, attr, False)
    cvis = getattr(obj, "cycles_visibility", None)
    if cvis is not None:
        for attr in ("camera", "glossy", "transmission"):
            if hasattr(cvis, attr):
                setattr(cvis, attr, False)


def _configure_cycles_gpu_and_agx(scene, samples: int) -> None:
    scene.render.engine = "CYCLES"
    scene.cycles.samples = max(4, int(samples))
    scene.cycles.use_denoising = True
    if hasattr(scene.cycles, "denoiser"):
        den_enum = {e.identifier for e in scene.cycles.bl_rna.properties["denoiser"].enum_items}
        if "OPENIMAGEDENOISE" in den_enum:
            scene.cycles.denoiser = "OPENIMAGEDENOISE"
    scene.cycles.use_adaptive_sampling, scene.cycles.adaptive_threshold = True, 0.02
    scene.cycles.max_bounces, scene.cycles.diffuse_bounces, scene.cycles.glossy_bounces = 6, 3, 3
    scene.cycles.transmission_bounces, scene.cycles.transparent_max_bounces = 5, 6

    prefs = bpy.context.preferences.addons.get("cycles")
    if prefs is not None and hasattr(prefs.preferences, "compute_device_type"):
        dev_enum = {e.identifier for e in prefs.preferences.bl_rna.properties["compute_device_type"].enum_items}
        for dev_type in ("METAL", "OPTIX", "CUDA"):
            if dev_type in dev_enum:
                prefs.preferences.compute_device_type = dev_type
                if hasattr(prefs.preferences, "get_devices"):
                    prefs.preferences.get_devices()
                gpus = [d for d in getattr(prefs.preferences, "devices", []) if getattr(d, "type", "") != "CPU"]
                if gpus:
                    for dev in prefs.preferences.devices:
                        dev.use = True
                    scene.cycles.device = "GPU"
                    break

    vt = scene.view_settings
    transforms = {e.identifier for e in vt.bl_rna.properties["view_transform"].enum_items}
    if "AgX" in transforms:
        vt.view_transform = "AgX"
        looks = {e.identifier for e in vt.bl_rna.properties["look"].enum_items}
        if "AgX - Medium High Contrast" in looks:
            vt.look = "AgX - Medium High Contrast"
    scene.render.image_settings.file_format = "PNG"


def _reset_light_collection(scene):
    col = bpy.data.collections.get("_SuiteLights")
    if col is not None:
        for obj in list(col.objects):
            data = obj.data
            bpy.data.objects.remove(obj, do_unlink=True)
            if isinstance(data, bpy.types.Light):
                bpy.data.lights.remove(data, do_unlink=True)
    else:
        col = bpy.data.collections.new("_SuiteLights")
        scene.collection.children.link(col)
    return col


def _add_light(col, name: str, ltype: str, loc: tuple[float, float, float]):
    ldata = bpy.data.lights.new(name, type=ltype)
    lobj = bpy.data.objects.new(name, ldata)
    lobj.location = loc
    col.objects.link(lobj)
    return lobj, ldata


def _spawn_window_portals(col, portals: list[dict[str, object]]) -> None:
    for idx, wp in enumerate(portals):
        if not wp.get("is_exterior", True):
            continue
        cx, cy, cz = (float(v) for v in wp["center_m"])  # type: ignore[union-attr]
        p_obj, p_data = _add_light(col, f"WinPortal_{idx}", "AREA", (cx, cy, cz))
        p_data.shape = "RECTANGLE"
        p_data.size = max(0.20, float(wp["width_m"]))  # type: ignore[arg-type]
        p_data.size_y = max(0.20, float(wp["height_m"]))  # type: ignore[arg-type]
        inward = Vector([float(v) for v in wp["inward_dir"]])  # type: ignore[union-attr]
        p_obj.rotation_euler = inward.to_track_quat("-Z", "Y").to_euler()
        if hasattr(p_data, "cycles") and hasattr(p_data.cycles, "is_portal"):
            p_data.cycles.is_portal = True
        _hide_emitter_rays(p_obj)


def _build_clay_material():
    mat = bpy.data.materials.get("_SuitePureClay") or bpy.data.materials.new("_SuitePureClay")
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out, bsdf = nt.nodes.new("ShaderNodeOutputMaterial"), nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.inputs["Roughness"].default_value = 0.76
    if "Specular IOR Level" in bsdf.inputs:
        bsdf.inputs["Specular IOR Level"].default_value = 0.25
    ao, mix = nt.nodes.new("ShaderNodeAmbientOcclusion"), nt.nodes.new("ShaderNodeMix")
    ao.samples, ao.inputs["Color"].default_value = 8, (0.83, 0.81, 0.77, 1.0)
    if "Distance" in ao.inputs:
        ao.inputs["Distance"].default_value = 0.38
    mix.data_type, mix.inputs["Factor"].default_value, mix.inputs["A"].default_value = "RGBA", 0.42, (0.83, 0.81, 0.77, 1.0)
    nt.links.new(ao.outputs["Color"], mix.inputs["B"])
    nt.links.new(mix.outputs["Result"], bsdf.inputs["Base Color"])
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    return mat


def _setup_world(scene, *, hdri_path: str | None, strength: float, warm_rgba: tuple[float, float, float, float]):
    world = scene.world or bpy.data.worlds.new("SuiteWorld")
    scene.world, world.use_nodes = world, True
    nt = world.node_tree
    nt.nodes.clear()
    out, bg = nt.nodes.new("ShaderNodeOutputWorld"), nt.nodes.new("ShaderNodeBackground")
    bg.inputs["Strength"].default_value = strength
    if hdri_path and Path(hdri_path).is_file():
        tc, env = nt.nodes.new("ShaderNodeTexCoord"), nt.nodes.new("ShaderNodeTexEnvironment")
        env.image = bpy.data.images.load(hdri_path, check_existing=True)
        nt.links.new(tc.outputs["Generated"], env.inputs["Vector"])
        nt.links.new(env.outputs["Color"], bg.inputs["Color"])
    else:
        bg.inputs["Color"].default_value = warm_rgba
    nt.links.new(bg.outputs["Background"], out.inputs["Surface"])
    return bg


CUTAWAY_CLAY_COLORS: dict[str, tuple[float, float, float, float]] = {
    "WallCapMat": (0.28, 0.29, 0.32, 1.0), "OakParquet": (0.88, 0.86, 0.83, 1.0),
    "TravertineTile": (0.89, 0.88, 0.85, 1.0), "WindowGlass": (0.88, 0.91, 0.94, 0.18),
    "IvorySheer": (0.97, 0.97, 0.96, 0.38), "SmokedWalnut": (0.86, 0.84, 0.81, 1.0),
    "DarkBronze": (0.44, 0.44, 0.45, 1.0),
}


def _configure_workbench_cutaway(scene) -> list[tuple[object, tuple[float, ...], float, float]]:
    scene.render.engine = "BLENDER_WORKBENCH"
    scene.render.image_settings.file_format = "PNG"
    scene.view_settings.view_transform = "Standard"
    scene.view_settings.exposure = 0.30
    scene.world = scene.world or bpy.data.worlds.new("CutawayWorld")
    scene.world.color = (0.96, 0.97, 0.98)
    sh = scene.display.shading
    sh.light, sh.color_type, sh.show_cavity = "STUDIO", "MATERIAL", True
    for k, v in (("cavity_type", "BOTH"), ("cavity_ridge_factor", 1.55), ("cavity_valley_factor", 1.45),
                 ("show_object_outline", True), ("object_outline_color", (0.17, 0.20, 0.24)),
                 ("show_shadows", True), ("shadow_intensity", 0.16)):
        if hasattr(sh, k):
            setattr(sh, k, v)
    saved = [(m, tuple(m.diffuse_color), m.roughness, m.metallic) for m in bpy.data.materials]
    for m in bpy.data.materials:
        m.diffuse_color = CUTAWAY_CLAY_COLORS.get(m.name.split(".")[0], (0.94, 0.93, 0.91, 1.0))
        m.roughness, m.metallic = 0.82, 0.0
    return saved


def _render_views_for_stage(scene, cam_obj, cam_data, views: list[dict[str, object]], stage_key: str, bg_node, bird_bg: float, room_bg: float, res_ovr: list[int] | None = None) -> None:
    for vcfg in views:
        out_map = vcfg.get("outputs")
        if not isinstance(out_map, dict) or stage_key not in out_map:
            continue
        is_bird = str(vcfg.get("view")) == "birdseye"
        hide_ceil = bool(vcfg.get("hide_room_ceilings", is_bird))
        for obj in bpy.data.objects:
            if obj.name.startswith("Ceiling_"):
                obj.hide_render = hide_ceil
                obj.hide_viewport = hide_ceil
        if bg_node is not None:
            bg_node.inputs["Strength"].default_value = bird_bg if is_bird else room_bg

        cam_data.lens, cam_data.shift_y = float(vcfg["focal_mm"]), float(vcfg.get("shift_y", 0.0))  # type: ignore[arg-type]
        cam_data.clip_start, cam_data.clip_end = float(vcfg.get("clip_start", 0.1)), float(vcfg.get("clip_end", 200.0))  # type: ignore[arg-type]
        eye = Vector([float(x) for x in vcfg["eye_m"]])  # type: ignore[union-attr]
        tgt = Vector([float(x) for x in vcfg["target_m"]])  # type: ignore[union-attr]
        cam_obj.location = eye
        cam_obj.rotation_euler = (tgt - eye).to_track_quat("-Z", "Y").to_euler()
        scene.camera = cam_obj
        def_res = (2560, 1440) if is_bird else (1920, 1080)
        rx, ry = (int(res_ovr[0]), int(res_ovr[1])) if (isinstance(res_ovr, list) and len(res_ovr) == 2) else def_res
        scene.render.resolution_x, scene.render.resolution_y = rx, ry
        out_fp = Path(str(out_map[stage_key]))
        out_fp.parent.mkdir(parents=True, exist_ok=True)
        scene.render.filepath = str(out_fp)
        bpy.ops.render.render(write_still=True)


def run_suite_render(job_path: Path) -> None:
    """Execute automated `"clay"`, `"pbr"`, `"both"`, or `"cutaway"` rendering from `render_suite_job.json`."""
    job = json.loads(job_path.read_text(encoding="utf-8"))
    scene = bpy.context.scene
    samples = int(job.get("samples", 32))
    stage = str(job.get("stage", "pbr"))
    views: list[dict[str, object]] = list(job.get("views", []))
    portals: list[dict[str, object]] = list(job.get("window_portals", []))

    cam_data = bpy.data.cameras.new("SuiteCam")
    cam_obj = bpy.data.objects.new("SuiteCam", cam_data)
    scene.collection.objects.link(cam_obj)
    room_centers = views[0].get("room_light_centers_m", []) if views else []

    if stage == "cutaway":
        saved_mats = _configure_workbench_cutaway(scene)
        _render_views_for_stage(scene, cam_obj, cam_data, views, "cutaway", None, 1.0, 1.0, job.get("resolution"))
        for m, dc, rgh, met in saved_mats:
            m.diffuse_color, m.roughness, m.metallic = dc, rgh, met
        return

    _configure_cycles_gpu_and_agx(scene, samples)

    if stage in {"clay", "both"}:
        col = _reset_light_collection(scene)
        _configure_cycles_gpu_and_agx(scene, max(16, min(samples, 28)))
        bg = _setup_world(scene, hdri_path=None, strength=1.15, warm_rgba=(0.95, 0.94, 0.91, 1.0))
        sun_o, sun_d = _add_light(col, "ClaySun", "SUN", (0.0, 0.0, 9.0))
        sun_o.rotation_euler = (math.radians(46.0), math.radians(12.0), math.radians(-36.0))
        sun_d.energy, sun_d.angle, sun_d.color = 2.0, math.radians(16.0), (1.0, 0.98, 0.94)
        _spawn_window_portals(col, portals)
        for idx, (rx, ry) in enumerate(room_centers):  # type: ignore[arg-type]
            ao_obj, ao_data = _add_light(col, f"ClayFill_{idx}", "AREA", (float(rx), float(ry), 2.35))
            ao_data.size, ao_data.energy, ao_data.color = 1.8, 75.0, (0.98, 0.97, 0.95)
            _hide_emitter_rays(ao_obj)

        saved_glass = [(o, o.hide_render) for o in bpy.data.objects if "Glass" in o.name or "ShowerDoor" in o.name]
        for o, _ in saved_glass:
            o.hide_render = True
        bpy.context.view_layer.material_override = _build_clay_material()
        _render_views_for_stage(scene, cam_obj, cam_data, views, "clay", bg, 1.25, 0.95, job.get("resolution"))
        bpy.context.view_layer.material_override = None
        for o, prev_h in saved_glass:
            o.hide_render = prev_h

    if stage in {"pbr", "both"}:
        col = _reset_light_collection(scene)
        _configure_cycles_gpu_and_agx(scene, samples)
        hdri_p = job.get("hdri_path")
        has_hdri = isinstance(hdri_p, str) and Path(hdri_p).is_file()
        bg = _setup_world(scene, hdri_path=str(hdri_p) if has_hdri else None, strength=1.55, warm_rgba=(0.97, 0.94, 0.88, 1.0))
        sun_o, sun_d = _add_light(col, "GoldenSun", "SUN", (0.0, 0.0, 10.0))
        sun_o.rotation_euler = (math.radians(52.0), math.radians(10.0), math.radians(-42.0))
        sun_d.energy, sun_d.angle, sun_d.color = (2.6 if has_hdri else 3.4), math.radians(1.6), (1.0, 0.93, 0.81)
        _spawn_window_portals(col, portals)

        warm_rgb = _kelvin_rgb(int(job.get("color_temp_k", 3500)))
        for idx, (dx, dy, dz) in enumerate(job.get("downlights_m", [])):
            sp_o, sp_d = _add_light(col, f"DownSpot_{idx}", "SPOT", (float(dx), float(dy), float(dz)))
            sp_d.energy, sp_d.color = 36.0, warm_rgb
            sp_d.spot_size, sp_d.spot_blend, sp_d.shadow_soft_size = math.radians(88.0), 0.55, 0.08
            _hide_emitter_rays(sp_o)
        for idx, (rx, ry) in enumerate(room_centers):  # type: ignore[arg-type]
            fl_o, fl_d = _add_light(col, f"RoomBounce_{idx}", "AREA", (float(rx), float(ry), 2.36))
            fl_d.size, fl_d.energy, fl_d.color = 1.6, 48.0, warm_rgb
            _hide_emitter_rays(fl_o)

        _render_views_for_stage(scene, cam_obj, cam_data, views, "pbr", bg, 1.45 if has_hdri else 1.15, 1.65 if has_hdri else 0.90, job.get("resolution"))


if __name__ == "__main__":
    argv = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else []
    if len(argv) != 1:
        raise SystemExit("Usage: blender -b scene.blend -P bpy_suite_render.py -- <render_suite_job.json>")
    run_suite_render(Path(argv[0]))
