"""Pure Blender (`bpy`/`bmesh`/`mathutils`) headless build & render runner.

ONLY imports Python stdlib, `bpy_items`, and Blender built-ins; NEVER imports `hd` or `.venv` packages.
"""

from __future__ import annotations

import json
import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import bmesh  # type: ignore[import-not-found]
import bpy  # type: ignore[import-not-found]
from bpy_items import add_prim, build_item_3d, set_no_shadow  # type: ignore[import-not-found]
from mathutils import Vector  # type: ignore[import-not-found]

WET_KEYWORDS = ("卫", "厨", "洗", "宠", "设备", "阳台")


def _hex_rgba(hex_color: str, alpha: float = 1.0) -> tuple[float, float, float, float]:
    c = hex_color.lstrip("#")
    return (0.92, 0.90, 0.86, alpha) if len(c) != 6 else (int(c[0:2], 16) / 255.0, int(c[2:4], 16) / 255.0, int(c[4:6], 16) / 255.0, alpha)


def _make_mat(name: str, rgba: tuple[float, float, float, float], rough: float = 0.5, met: float = 0.0, alpha: float = 1.0):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    bsdf = mat.node_tree.nodes.get("Principled BSDF")
    if bsdf is not None:
        for k, v in (("Base Color", rgba), ("Roughness", rough), ("Metallic", met), ("Alpha", alpha)):
            if k in bsdf.inputs and (k != "Alpha" or alpha < 1.0):
                bsdf.inputs[k].default_value = v
    if alpha < 1.0 and hasattr(mat, "blend_method"):
        mat.blend_method = "BLEND"
    return mat


def _make_room_slab(name: str, pts_mm: list[list[float]], z_m: float, mat, *, face_down: bool = False) -> None:
    pts = list(pts_mm[:-1]) if len(pts_mm) >= 2 and pts_mm[0] == pts_mm[-1] else list(pts_mm)
    if len(pts) < 3:
        return
    mesh, bm = bpy.data.meshes.new(name), bmesh.new()
    verts = [bm.verts.new((p[0] / 1000.0, p[1] / 1000.0, z_m)) for p in pts]
    bmesh.ops.triangle_fill(bm, use_beauty=True, use_dissolve=False, edges=[bm.edges.new((verts[i], verts[(i + 1) % len(verts)])) for i in range(len(verts))])
    for f in bm.faces:
        if (f.normal.z > 0.0) if face_down else (f.normal.z < 0.0):
            f.normal_flip()
    bm.to_mesh(mesh)
    bm.free()
    obj = bpy.data.objects.new(name, mesh)
    obj.data.materials.append(mat)
    bpy.context.collection.objects.link(obj)


def _extrude_shells(shells: list[dict[str, object]], name: str, mat, *, cap_mat=None, cap_z_min: float | None = None):
    if not shells:
        return None
    bm_all = bmesh.new()
    for sh in shells:
        pts, z0_m, h_m = sh["outer"], float(sh.get("z_min_mm", 0.0)) / 1000.0, float(sh["height_mm"]) / 1000.0  # type: ignore[index]
        if len(pts) < 3 or h_m <= 1e-4:
            continue
        bm_p = bmesh.new()
        verts = [bm_p.verts.new((p[0] / 1000.0, p[1] / 1000.0, z0_m)) for p in pts]
        res = bmesh.ops.triangle_fill(bm_p, use_beauty=True, use_dissolve=False, edges=[bm_p.edges.new((verts[i], verts[(i + 1) % len(verts)])) for i in range(len(verts))])
        faces = [g for g in res.get("geom", []) if isinstance(g, bmesh.types.BMFace)]
        if faces:
            ext = bmesh.ops.extrude_face_region(bm_p, geom=faces)
            bmesh.ops.translate(bm_p, verts=[g for g in ext["geom"] if isinstance(g, bmesh.types.BMVert)], vec=(0.0, 0.0, h_m))
            bmesh.ops.recalc_face_normals(bm_p, faces=bm_p.faces[:])
            tmp = bpy.data.meshes.new(f"_tmp_{name}")
            bm_p.to_mesh(tmp)
            bm_all.from_mesh(tmp)
            bpy.data.meshes.remove(tmp)
        bm_p.free()
    mesh = bpy.data.meshes.new(name)
    bm_all.to_mesh(mesh)
    bm_all.free()
    obj = bpy.data.objects.new(name, mesh)
    obj.data.materials.append(mat)
    if cap_mat is not None:
        obj.data.materials.append(cap_mat)
        for poly in obj.data.polygons:
            poly.material_index = 1 if (cap_z_min is not None and poly.normal.z > 0.85 and poly.center.z > cap_z_min) else 0
    bpy.context.collection.objects.link(obj)
    return obj


def _build_rooms_and_walls(data: dict[str, object], mats: dict[str, object]) -> None:
    ceil_h_m = float(data.get("base_shell", {}).get("ceiling_height_mm", 2800.0)) / 1000.0  # type: ignore[attr-defined]
    for room in data.get("rooms", []):  # type: ignore[attr-defined]
        is_wet = any(k in str(room["name"]) for k in WET_KEYWORDS)
        _make_room_slab(f"Floor_{room['id']}", room["polygon"], 0.0, mats["wet_floor"] if is_wet else mats["oak_floor"])
        _make_room_slab(f"Ceiling_{room['id']}", room["polygon"], ceil_h_m, mats["wall"], face_down=True)

    shells = data.get("fused_wall_shells", [])
    if shells:
        max_h_m = max([2.8, *((float(s.get("z_min_mm", 0.0)) + float(s["height_mm"])) / 1000.0 for s in shells)])  # type: ignore[attr-defined]
        top_m = float(data.get("base_shell", {}).get("ceiling_height_mm", max_h_m * 1000.0)) / 1000.0  # type: ignore[attr-defined]
        _extrude_shells(shells, "WallShell", mats["wall"], cap_mat=mats["wall_cap"], cap_z_min=top_m - 0.08)  # type: ignore[arg-type]

    g_shells = data.get("window_glass_shells")
    if g_shells is not None:
        set_no_shadow(_extrude_shells(g_shells, "WindowGlass", mats["glass"]))  # type: ignore[arg-type]

    for obs in data.get("base_shell", {}).get("fixed_obstacles", []):  # type: ignore[attr-defined]
        w_m, d_m, h_m = obs["width_mm"] / 1000.0, obs["depth_mm"] / 1000.0, obs.get("height_mm", 2800.0) / 1000.0
        add_prim(f"Obs_{obs['id']}", (obs["center"][0] / 1000.0, obs["center"][1] / 1000.0, h_m / 2.0), (w_m, d_m, h_m), 0.0, mats["obstacle"])


def run_build(resolved_json: Path, out_blend: Path) -> None:
    """Build complete multi-room floorplan .blend from pre-resolved JSON."""
    data = json.loads(resolved_json.read_text(encoding="utf-8"))
    bpy.ops.wm.read_factory_settings(use_empty=True)
    wall_hex = data.get("variant", {}).get("style", {}).get("wall_color", "#F5F2EB")
    mat_specs = [
        ("wall", "WallMat", wall_hex, 0.78, 0.0, 1.0), ("wall_cap", "WallCapMat", "#1E293B", 0.60, 0.0, 1.0),
        ("oak_floor", "OakFloor", "#B88B5E", 0.45, 0.0, 1.0), ("wet_floor", "WetTile", "#CBD5E1", 0.35, 0.0, 1.0),
        ("glass", "WindowGlass", "#BAE6FD", 0.08, 0.0, 0.22), ("obstacle", "ObstacleMat", "#475569", 0.65, 0.0, 1.0),
        ("walnut", "WalnutWood", "#5C3D28", 0.42, 0.0, 1.0), ("door", "CabinetDoor", "#EFECE6", 0.45, 0.0, 1.0),
        ("sofa", "SofaFabric", "#EAE6DF", 0.85, 0.0, 1.0), ("fabric_white", "FabricWhite", "#F8F6F0", 0.85, 0.0, 1.0),
        ("headboard", "Headboard", "#94A3B8", 0.80, 0.0, 1.0), ("ceramic", "CeramicWhite", "#F8FAFC", 0.15, 0.0, 1.0),
        ("metal", "BrushedMetal", "#94A3B8", 0.32, 0.65, 1.0), ("dark_metal", "DarkMetal", "#1E293B", 0.28, 0.82, 1.0),
        ("stone_sill", "StoneSill", "#E2E8F0", 0.25, 0.0, 1.0), ("curtain", "CurtainDrapes", "#EAE4DA", 0.90, 0.0, 1.0),
        ("sheer", "CurtainSheer", "#F8FAFC", 0.55, 0.0, 0.38),
    ]
    mats = {k: _make_mat(name, _hex_rgba(hx), rough, met, alp) for k, name, hx, rough, met, alp in mat_specs}
    _build_rooms_and_walls(data, mats)
    for item in data.get("items", []):  # type: ignore[attr-defined]
        build_item_3d(item, mats)
    bpy.ops.wm.save_as_mainfile(filepath=str(out_blend.resolve()))


def run_render(cam_cfg_path: Path, out_image: Path) -> None:
    """Configure camera, ceilings, studio lighting, Metal GPU Cycles, and render."""
    cfg = json.loads(cam_cfg_path.read_text(encoding="utf-8"))
    scene, hide_ceil = bpy.context.scene, bool(cfg.get("hide_room_ceilings", False))
    for obj in bpy.data.objects:
        if obj.name.startswith("Ceiling_"):
            obj.hide_render, obj.hide_viewport = hide_ceil, hide_ceil
    scene.world = scene.world or bpy.data.worlds.new("StudioWorld")
    scene.world.use_nodes = True
    bg = scene.world.node_tree.nodes.get("Background")
    if bg is not None:
        bg.inputs[0].default_value = (0.93, 0.95, 0.98, 1.0)
        bg.inputs[1].default_value = 0.95 if cfg["view"] == "birdseye" else 0.45

    cam_data = bpy.data.cameras.new("AutoCam")
    cam_data.lens, cam_data.shift_y = float(cfg["focal_mm"]), float(cfg.get("shift_y", 0.0))
    cam_obj = bpy.data.objects.new("AutoCam", cam_data)
    bpy.context.collection.objects.link(cam_obj)
    eye, target = Vector(cfg["eye_m"]), Vector(cfg["target_m"])
    cam_obj.location, cam_obj.rotation_euler = eye, (target - eye).to_track_quat("-Z", "Y").to_euler()
    scene.camera = cam_obj

    bpy.ops.object.light_add(type="SUN", location=(0.0, 0.0, 8.0))
    sun = bpy.context.active_object
    sun.rotation_euler, sun.data.energy, sun.data.color = (math.radians(42.0), math.radians(12.0), math.radians(-35.0)), 3.2, (1.0, 0.96, 0.90)
    for idx, (rx, ry) in enumerate(cfg.get("room_light_centers_m", []), start=1):
        bpy.ops.object.light_add(type="AREA", location=(rx, ry, 2.68))
        area = bpy.context.active_object
        area.name, area.data.size, area.data.energy, area.data.color = f"RoomLight_{idx}", 1.8, 220.0, (1.0, 0.94, 0.86)

    valid_engines = {e.identifier for e in bpy.types.RenderSettings.bl_rna.properties["engine"].enum_items}
    if cfg["mode"] == "draft":
        scene.render.engine = "BLENDER_EEVEE" if "BLENDER_EEVEE" in valid_engines else "BLENDER_EEVEE_NEXT"
        scene.render.resolution_x, scene.render.resolution_y = 1600, 1000
    else:
        scene.render.engine, scene.cycles.samples, scene.cycles.use_denoising = "CYCLES", 48, True
        scene.cycles.use_adaptive_sampling, scene.cycles.adaptive_threshold = True, 0.025
        scene.cycles.max_bounces, scene.cycles.transparent_max_bounces = 4, 4
        prefs = bpy.context.preferences.addons.get("cycles")
        if prefs is not None and hasattr(prefs.preferences, "compute_device_type"):
            dev_enum = {e.identifier for e in prefs.preferences.bl_rna.properties["compute_device_type"].enum_items}
            for dev_type in ("METAL", "CUDA", "OPTIX"):
                if dev_type in dev_enum:
                    prefs.preferences.compute_device_type = dev_type
                    if hasattr(prefs.preferences, "get_devices"):
                        prefs.preferences.get_devices()
                    for dev in getattr(prefs.preferences, "devices", []):
                        dev.use = True
                    scene.cycles.device = "GPU"
                    break
        scene.render.resolution_x, scene.render.resolution_y = (3840, 2160) if cfg["view"] == "birdseye" else (2560, 1440)
    scene.render.filepath = str(out_image.resolve())
    bpy.ops.render.render(write_still=True)


if __name__ == "__main__":
    args = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else []
    if len(args) != 3 or args[0] not in {"build", "render"}:
        raise SystemExit("Usage: blender -b -P bpy_runner.py -- <build|render> <input.json> <output>")
    run_build(Path(args[1]), Path(args[2])) if args[0] == "build" else run_render(Path(args[1]), Path(args[2]))
