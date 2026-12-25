"""Pure Blender (`bpy`/`bmesh`/`mathutils`) headless build & render runner.

ONLY imports Python stdlib, `bpy_hardscape`, `bpy_items`, `bpy_pbr`, and Blender built-ins; NEVER imports `hd`.
"""

from __future__ import annotations

import json
import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import bmesh  # type: ignore[import-not-found]
import bpy  # type: ignore[import-not-found]
import bpy_pbr  # type: ignore[import-not-found]
from bpy_groups import organize_blend_collections_and_tags  # type: ignore[import-not-found]
from bpy_hardscape import build_hardscape_3d  # type: ignore[import-not-found]
from bpy_items import add_prim, build_item_3d, reset_items_cache, set_no_shadow  # type: ignore[import-not-found]
from bpy_pbr import apply_scene_world_uvs, build_pbr_materials  # type: ignore[import-not-found]
from mathutils import Vector  # type: ignore[import-not-found]

WET_KEYWORDS = ("卫", "厨", "洗", "宠", "设备", "阳台")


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


def _build_opening_trims(data: dict[str, object], mats: dict[str, object]) -> None:
    """Add multi-pane window mullions, gridded glass sliding partitions, and stepped door architraves."""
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
        rz = math.atan2(uy, ux)
        ow, oh, osill = op["width_mm"] / 1000.0, op["height_mm"] / 1000.0, op.get("sill_mm", 0.0) / 1000.0
        wt = max(0.06, w.get("thickness_mm", 200.0) / 1000.0)
        cx = (sx + ux * (op["offset_mm"] + op["width_mm"] / 2.0)) / 1000.0
        cy = (sy + uy * (op["offset_mm"] + op["width_mm"] / 2.0)) / 1000.0
        oid, kind = op["id"], op["kind"]

        if kind == "window":
            ft = 0.036
            for tag, dz in (("WinTop", osill + oh - ft / 2.0), ("WinBot", osill + ft / 2.0)):
                add_prim(f"Obs_{tag}_{oid}", (cx, cy, dz), (ow, 0.056, ft), rz, mats["dark_metal"])
            for tag, sgn in (("WinL", -1.0), ("WinR", 1.0)):
                off = sgn * (ow / 2.0 - ft / 2.0)
                add_prim(f"Obs_{tag}_{oid}", (cx + ux * off, cy + uy * off, osill + oh / 2.0), (ft, 0.056, oh), rz, mats["dark_metal"])
            # Intermediate vertical window mullions every ~780mm on wide casement/panoramic windows
            n_panes = max(1, int(round(ow / 0.78)))
            for kp in range(1, n_panes):
                off = -ow / 2.0 + kp * (ow / n_panes)
                add_prim(f"Obs_WinMul_{kp}_{oid}", (cx + ux * off, cy + uy * off, osill + oh / 2.0), (0.028, 0.048, oh - ft), rz, mats["dark_metal"])
        elif kind == "arch":
            add_prim(f"Obs_Head_{oid}", (cx, cy, osill + oh - 0.018), (ow, wt + 0.028, 0.036), rz, mats["walnut"])
            for sgn, tag in ((-1.0, "L"), (1.0, "R")):
                add_prim(f"Obs_Jamb{tag}_{oid}", (cx + ux * sgn * (ow / 2.0 - 0.018), cy + uy * sgn * (ow / 2.0 - 0.018), osill + oh / 2.0), (0.036, wt + 0.028, oh), rz, mats["walnut"])
        elif kind == "sliding_door" and ow >= 0.65:
            nx, ny, n_lf = -uy, ux, (2 if ow < 2.1 else 3)
            lw, lh = (ow - 0.056) / n_lf + 0.024, oh - 0.044
            add_prim(f"Obs_Head_{oid}", (cx, cy, osill + oh - 0.020), (ow, wt + 0.028, 0.040), rz, mats["dark_metal"])
            for sgn, tag in ((-1.0, "L"), (1.0, "R")):
                add_prim(f"Obs_Jamb{tag}_{oid}", (cx + ux * sgn * (ow / 2.0 - 0.018), cy + uy * sgn * (ow / 2.0 - 0.018), osill + oh / 2.0), (0.036, wt + 0.028, oh), rz, mats["dark_metal"])
            for kl in range(n_lf):
                u_off = -ow / 2.0 + 0.028 + lw / 2.0 + kl * ((ow - 0.056 - lw) / max(1, n_lf - 1)) if n_lf > 1 else 0.0
                lx, ly = cx + ux * u_off + nx * ((kl - (n_lf - 1) / 2.0) * 0.022), cy + uy * u_off + ny * ((kl - (n_lf - 1) / 2.0) * 0.022)
                for st_tag, st_u in (("SL", -lw / 2.0 + 0.014), ("SR", lw / 2.0 - 0.014)):
                    add_prim(f"Obs_Slide{st_tag}{kl}_{oid}", (lx + ux * st_u, ly + uy * st_u, osill + lh / 2.0 + 0.004), (0.028, 0.020, lh), rz, mats["dark_metal"])
                for rl_tag, rl_z in (("RT", osill + lh - 0.010), ("RB", osill + 0.018)):
                    add_prim(f"Obs_Slide{rl_tag}{kl}_{oid}", (lx, ly, rl_z), (lw, 0.020, 0.024), rz, mats["dark_metal"])
                set_no_shadow(add_prim(f"Obs_PartGlass_{kl}_{oid}", (lx, ly, osill + lh / 2.0 + 0.004), (max(0.1, lw - 0.056), 0.008, max(0.1, lh - 0.048)), rz, mats["glass"]))
        elif kind == "door":
            add_prim(f"Obs_DoorHead_{oid}", (cx, cy, osill + oh + 0.022), (ow + 0.11, wt + 0.038, 0.064), rz, mats["door"])
            for sgn, tag in ((-1.0, "L"), (1.0, "R")):
                off = sgn * (ow / 2.0 + 0.018)
                add_prim(f"Obs_DoorJamb{tag}_{oid}", (cx + ux * off, cy + uy * off, osill + (oh + 0.05) / 2.0), (0.064, wt + 0.034, oh + 0.05), rz, mats["door"])
            if 0.55 <= ow <= 1.30:
                lw, lt, lh = ow - 0.024, 0.042, oh - 0.014
                open_rad = (-1.0 if str(op.get("swing", "")).endswith("right") else 1.0) * math.radians(8.0)
                hx, hy, lang = cx - ux * (ow / 2.0 - 0.016), cy - uy * (ow / 2.0 - 0.016), rz + open_rad
                lux, luy = math.cos(lang), math.sin(lang)
                add_prim(f"Obs_DoorLeaf_{oid}", (hx + lux * (lw / 2.0), hy + luy * (lw / 2.0), osill + lh / 2.0 + 0.004), (lw, lt, lh), lang, mats["door"])
                px_h, py_h = hx + lux * (lw - 0.08), hy + luy * (lw - 0.08)
                for sgn_f, ftag in ((-1.0, "A"), (1.0, "B")):
                    add_prim(f"Obs_DrLev{ftag}_{oid}", (px_h - luy * sgn_f * (lt / 2.0 + 0.024), py_h + lux * sgn_f * (lt / 2.0 + 0.024), 1.02), (0.11, 0.016, 0.016), lang, mats["dark_metal"])


def _build_rooms_and_walls(data: dict[str, object], mats: dict[str, object]) -> None:
    ceil_h_m = float(data.get("base_shell", {}).get("ceiling_height_mm", 2800.0)) / 1000.0  # type: ignore[attr-defined]
    has_hs = isinstance(data.get("hardscape"), dict)
    for room in data.get("rooms", []):  # type: ignore[attr-defined]
        is_wet = any(k in str(room["name"]) for k in WET_KEYWORDS)
        _make_room_slab(f"Floor_{room['id']}", room["polygon"], 0.0, mats["wall_cap"] if has_hs else (mats["wet_floor"] if is_wet else mats["oak_floor"]))
        if not has_hs:
            _make_room_slab(f"Ceiling_{room['id']}", room["polygon"], ceil_h_m, mats["wall"], face_down=True)

    shells = data.get("fused_wall_shells", [])
    if shells:
        max_h_m = max([2.8, *((float(s.get("z_min_mm", 0.0)) + float(s["height_mm"])) / 1000.0 for s in shells)])  # type: ignore[attr-defined]
        top_m = float(data.get("base_shell", {}).get("ceiling_height_mm", max_h_m * 1000.0)) / 1000.0  # type: ignore[attr-defined]
        by_wall: dict[str, list[dict[str, object]]] = {}
        for sh in shells:  # type: ignore[union-attr]
            wid = str(sh.get("wall_id") or "")
            wname = f"Wall_{'Ext' if sh.get('is_exterior', True) else 'Int'}_{wid}" if wid else "WallShell"
            by_wall.setdefault(wname, []).append(sh)
        for wname, w_shells in by_wall.items():
            _extrude_shells(w_shells, wname, mats["wall"], cap_mat=mats["wall_cap"], cap_z_min=top_m - 0.012)
    if len(ob := data.get("base_shell", {}).get("outer_boundary", [])) >= 3:  # type: ignore[attr-defined]
        _extrude_shells([{"outer": ob, "z_min_mm": -650.0, "height_mm": 648.0}], "FoundationPlinth", mats.get("stone_sill", mats["wall"]))

    g_shells = data.get("window_glass_shells")
    if g_shells is not None:
        set_no_shadow(_extrude_shells(g_shells, "WindowGlass", mats["glass"]))  # type: ignore[arg-type]

    _build_opening_trims(data, mats)
    if has_hs:
        build_hardscape_3d(data, mats, add_prim)
    for obs in data.get("base_shell", {}).get("fixed_obstacles", []):  # type: ignore[attr-defined]
        is_beam = obs.get("kind") == "beam" and obs.get("soffit_z_mm") is not None
        ins, z_bot = (0.012, obs["soffit_z_mm"] / 1000.0 + 0.004) if is_beam else (0.0, 0.0)
        h_m = max(0.04, (ceil_h_m - 0.004 - z_bot) if is_beam else (obs.get("height_mm", 2800.0) / 1000.0 - ins))
        w_m, d_m = max(0.04, obs["width_mm"] / 1000.0 - ins), max(0.04, obs["depth_mm"] / 1000.0 - ins)
        add_prim(f"{'Ceiling_Beam' if is_beam else 'Obs'}_{obs['id']}", (obs["center"][0] / 1000.0, obs["center"][1] / 1000.0, z_bot + h_m / 2.0), (w_m, d_m, h_m), 0.0, mats["wall" if is_beam else "obstacle"])


def run_build(resolved_json: Path, out_blend: Path) -> None:
    """Build complete multi-room floorplan .blend from pre-resolved JSON."""
    data = json.loads(resolved_json.read_text(encoding="utf-8"))
    state_str = str(data.get("state_path") or "")
    bpy.ops.wm.read_factory_settings(use_empty=True)
    reset_items_cache(resolved_json, state_str)
    curtain_rids = {str(sp.get("room_id", "")) for sp in ((data.get("hardscape") or {}).get("curtain_spans") or [])}  # type: ignore[union-attr]
    mats, repeat_by_name = build_pbr_materials(resolved_json, state_str)
    _build_rooms_and_walls(data, mats)
    for item in data.get("items", []):  # type: ignore[attr-defined]
        sym_s, nm_s = str(item.get("symbol") or ""), str(item.get("name") or "")
        if str(item.get("room_id", "")) in curtain_rids and (sym_s in {"curtain", "sheer"} or "窗帘" in nm_s or "纱帘" in nm_s):
            continue
        build_item_3d(item, mats)
    apply_scene_world_uvs(repeat_by_name)
    upgrade_fn = getattr(bpy_pbr, "upgrade_imported_asset_materials", None)
    if callable(upgrade_fn):
        upgrade_fn(mats, resolved_json, state_str)
    organize_blend_collections_and_tags(data)
    bpy.ops.wm.save_as_mainfile(filepath=str(out_blend.resolve()))


def _find_render_hdri(cam_cfg_path: Path) -> Path | None:
    roots = list(cam_cfg_path.resolve().parents)[:5] + (list(Path(bpy.data.filepath).resolve().parents)[:5] if bpy.data.filepath else [])
    shared = Path(__file__).resolve().parents[3] / "textures_library" / "hdri"
    for hdir in [*(r / "assets" / "hdri" for r in roots), shared]:
        if not hdir.is_dir(): continue
        for pref in ("residential_garden_4k.hdr", "sunny_park_2k.hdr"):
            if (hdir / pref).is_file(): return (hdir / pref).resolve()
        if hdrs := (sorted(hdir.glob("*.hdr")) or sorted(hdir.glob("*.exr"))): return hdrs[0].resolve()
    return None


def run_render(cam_cfg_path: Path, out_image: Path) -> None:
    """Configure AgX color management, HDRI world, 2850K warm lights, GPU Cycles, and render."""
    cfg = json.loads(cam_cfg_path.read_text(encoding="utf-8"))
    scene, hide_ceil = bpy.context.scene, bool(cfg.get("hide_room_ceilings", False))
    for obj in bpy.data.objects:
        if obj.name.startswith("Ceiling_"):
            obj.hide_render, obj.hide_viewport = hide_ceil, hide_ceil

    vt = scene.view_settings
    try: vt.view_transform = "AgX"
    except TypeError: vt.view_transform = "Standard"
    if vt.view_transform == "AgX":
        for lk in ("AgX - Medium High Contrast", "Medium High Contrast"):
            try:
                vt.look = lk
                break
            except TypeError: vt.look = "None"
    vt.exposure = 0.52

    world = scene.world or bpy.data.worlds.new("StudioWorld")
    scene.world, world.use_nodes = world, True
    nt = world.node_tree
    nt.nodes.clear()
    out_w, bg = nt.nodes.new("ShaderNodeOutputWorld"), nt.nodes.new("ShaderNodeBackground")
    nt.links.new(bg.outputs["Background"], out_w.inputs["Surface"])
    hdri_p = _find_render_hdri(cam_cfg_path)
    if hdri_p is not None:
        tc, env = nt.nodes.new("ShaderNodeTexCoord"), nt.nodes.new("ShaderNodeTexEnvironment")
        env.image = bpy.data.images.load(str(hdri_p), check_existing=True)
        nt.links.new(tc.outputs["Generated"], env.inputs["Vector"])
        nt.links.new(env.outputs["Color"], bg.inputs["Color"])
        bg.inputs["Strength"].default_value = 1.45 if cfg["view"] == "birdseye" else 1.55
    else:
        bg.inputs["Color"].default_value = (0.97, 0.94, 0.88, 1.0)
        bg.inputs["Strength"].default_value = 0.95 if cfg["view"] == "birdseye" else 0.65

    cam_data = bpy.data.cameras.new("AutoCam")
    cam_data.lens, cam_data.shift_y = float(cfg["focal_mm"]), float(cfg.get("shift_y", 0.0))
    cam_data.clip_start, cam_data.clip_end = float(cfg.get("clip_start", 0.12)), float(cfg.get("clip_end", 200.0))
    cam_obj = bpy.data.objects.new("AutoCam", cam_data)
    bpy.context.collection.objects.link(cam_obj)
    eye, target = Vector(cfg["eye_m"]), Vector(cfg["target_m"])
    cam_obj.location, cam_obj.rotation_euler = eye, (target - eye).to_track_quat("-Z", "Y").to_euler()
    scene.camera = cam_obj

    bpy.ops.object.light_add(type="SUN", location=(0.0, 0.0, 8.0))
    sun = bpy.context.active_object
    sun.rotation_euler, sun.data.energy, sun.data.color = (math.radians(50.0), math.radians(12.0), math.radians(-40.0)), (2.6 if hdri_p else 3.2), (1.0, 0.93, 0.81)
    for idx, (rx, ry) in enumerate(cfg.get("room_light_centers_m", []), start=1):
        bpy.ops.object.light_add(type="AREA", location=(rx, ry, 2.42))
        area = bpy.context.active_object
        area.name, area.data.size, area.data.energy, area.data.color = f"RoomLight_{idx}", 1.6, 155.0, (1.0, 0.87, 0.72)

    valid_engines = {e.identifier for e in bpy.types.RenderSettings.bl_rna.properties["engine"].enum_items}
    if cfg["mode"] == "draft":
        scene.render.engine = "BLENDER_EEVEE" if "BLENDER_EEVEE" in valid_engines else "BLENDER_EEVEE_NEXT"
        scene.render.resolution_x, scene.render.resolution_y = 1600, 1000
    else:
        scene.render.engine, scene.cycles.samples, scene.cycles.use_denoising = "CYCLES", 48, True
        scene.cycles.use_adaptive_sampling, scene.cycles.adaptive_threshold = True, 0.025
        scene.cycles.max_bounces, scene.cycles.transparent_max_bounces = 5, 5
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
