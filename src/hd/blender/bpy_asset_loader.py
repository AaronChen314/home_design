"""Pure Blender (`bpy`/`mathutils`) cached `.blend` + `.glb` 3D furniture asset loader.

ONLY imports Python stdlib, `bpy`, and `mathutils`; NEVER imports `hd` or `.venv` packages.
"""

from __future__ import annotations

import math
from pathlib import Path

import bpy  # type: ignore[import-not-found]
from mathutils import Vector  # type: ignore[import-not-found]

_TEMPLATE_CACHE: dict[str, tuple[object, float, float, float]] = {}
_MAT_MESH_CACHE: dict[tuple[str, str], object] = {}
_PROJECT_ASSET_DIRS: list[Path] = []
_SHARED_LIB_DIR = Path(__file__).resolve().parents[3] / "assets_library"
_ORGANIC_TOKENS = (
    "sofa", "pillow", "cushion", "bed", "chair", "pouf", "bench", "plant",
    "olive", "floral", "vase", "sconce", "chandelier", "lamp", "bottle",
    "tray", "faucet", "toilet", "shower",
)


def reset_asset_cache(resolved_json: Path | None = None, state_path_str: str | None = None) -> None:
    """Clear cached mesh templates and locate `<project>/assets` roots at the start of `run_build`."""
    _TEMPLATE_CACHE.clear()
    _MAT_MESH_CACHE.clear()
    _PROJECT_ASSET_DIRS.clear()
    probes = ([Path(state_path_str).resolve()] if state_path_str else []) + (
        [resolved_json.resolve()] if resolved_json else []
    )
    seen: set[Path] = set()
    for base in probes:
        for parent in list(base.parents)[:5]:
            cand = (parent / "assets").resolve()
            if cand.is_dir() and cand not in seen:
                seen.add(cand)
                _PROJECT_ASSET_DIRS.append(cand)


def _resolve_asset_file(asset_id: str, explicit_path: str = "") -> Path | None:
    """Locate `<id>_norm.blend` (preferred) or `<id>_norm.glb` in `<project>/assets/` then `assets_library/`."""
    if explicit_path:
        ep = Path(explicit_path)
        eb = ep.with_suffix(".blend")
        if eb.is_file():
            return eb.resolve()
        if ep.is_file():
            return ep.resolve()
    aid = asset_id.strip()
    if not aid:
        return None
    for root in [*_PROJECT_ASSET_DIRS, _SHARED_LIB_DIR]:
        if not root.is_dir():
            continue
        cand_blend = root / aid / f"{aid}_norm.blend"
        if cand_blend.is_file():
            return cand_blend.resolve()
        cand_glb = root / aid / f"{aid}_norm.glb"
        if cand_glb.is_file():
            return cand_glb.resolve()
    return None


def _import_asset_meshes(p: Path) -> list[object]:
    if p.suffix.lower() == ".blend":
        with bpy.data.libraries.load(str(p), link=False) as (data_from, data_to):
            data_to.objects = list(data_from.objects)
        added = [o for o in data_to.objects if o is not None]
        for obj in added:
            if obj.name not in bpy.context.collection.objects:
                bpy.context.collection.objects.link(obj)
        bpy.context.view_layer.update()
        for obj in added:
            if obj.parent is not None:
                mw = obj.matrix_world.copy()
                obj.parent = None
                obj.matrix_world = mw
    else:
        before = set(bpy.data.objects)
        bpy.ops.import_scene.gltf(filepath=str(p))
        added = list(set(bpy.data.objects) - before)

    meshes = [
        o for o in added
        if o.type == "MESH"
        and not o.hide_render
        and len(o.data.vertices) >= 3
        and not o.name.startswith(("_Front", "_Right", "_Tpl_"))
    ]
    for non_mesh in added:
        if non_mesh not in meshes:
            bpy.data.objects.remove(non_mesh, do_unlink=True)
    return meshes


def _load_template(asset_path: str) -> tuple[object, float, float, float] | None:
    p = Path(asset_path)
    if not p.is_file():
        return None
    cache_key = str(p.resolve())
    if cache_key in _TEMPLATE_CACHE:
        return _TEMPLATE_CACHE[cache_key]

    meshes = _import_asset_meshes(p.resolve())
    if not meshes:
        return None

    bpy.ops.object.select_all(action="DESELECT")
    for m in meshes:
        m.select_set(True)
    bpy.context.view_layer.objects.active = meshes[0]
    bpy.ops.object.make_single_user(object=True, obdata=True)
    if len(meshes) > 1:
        bpy.ops.object.join()
    tmpl = bpy.context.view_layer.objects.active
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)

    stem_low = p.stem.lower()
    if len(tmpl.data.vertices) >= 400 or any(tok in stem_low for tok in _ORGANIC_TOKENS):
        if hasattr(bpy.ops.object, "shade_smooth_by_angle") and not tmpl.data.has_custom_normals:
            bpy.ops.object.shade_smooth_by_angle(angle=math.radians(46.0), keep_sharp_edges=True)
        else:
            for poly in tmpl.data.polygons:
                poly.use_smooth = True

    bb = [Vector(c) for c in tmpl.bound_box]
    tw = max(1e-4, max(v.x for v in bb) - min(v.x for v in bb))
    td = max(1e-4, max(v.y for v in bb) - min(v.y for v in bb))
    th = max(1e-4, max(v.z for v in bb) - min(v.z for v in bb))
    cx = (min(v.x for v in bb) + max(v.x for v in bb)) / 2.0
    cy = (min(v.y for v in bb) + max(v.y for v in bb)) / 2.0
    mz = min(v.z for v in bb)
    if abs(cx) > 1e-4 or abs(cy) > 1e-4 or abs(mz) > 1e-4:
        tmpl.location = (-cx, -cy, -mz)
        bpy.ops.object.select_all(action="DESELECT")
        tmpl.select_set(True)
        bpy.context.view_layer.objects.active = tmpl
        bpy.ops.object.transform_apply(location=True, rotation=False, scale=False)

    tmpl.name = f"_Tpl_{p.stem}"
    for col in list(tmpl.users_collection):
        col.objects.unlink(tmpl)
    entry = (tmpl, tw, td, th)
    _TEMPLATE_CACHE[cache_key] = entry
    return entry


def place_asset_glb(
    item: dict[str, object],
    px: float,
    py: float,
    pz: float,
    rz: float,
    w: float,
    d: float,
    h: float,
) -> bool:
    """Place a normalized `.blend` or `.glb` furniture mesh instance from `<project>/assets/` or `assets_library/`."""
    raw_path = str(item.get("asset_glb_path") or "").strip()
    aid = str(item.get("asset_id") or "").strip()
    resolved = _resolve_asset_file(aid, raw_path)
    if resolved is None:
        return False
    loaded = _load_template(str(resolved))
    if loaded is None:
        return False
    tmpl, tw, td, th = loaded
    iid = str(item["id"])
    inst = bpy.data.objects.new(f"Asset_{iid}", tmpl.data)  # type: ignore[attr-defined]
    bpy.context.collection.objects.link(inst)

    sx, sy, sz = w / tw, d / td, h / th
    if abs(min(sx, sy) - 1.0) < 0.04 and abs(sz - 1.0) < 0.04 and max(sx, sy) >= 1.0:
        inst.scale = (1.0, 1.0, 1.0)
    elif str(item.get("shape", "rect")) == "circle":
        s_xy = min(sx, sy)
        inst.scale = (s_xy, s_xy, sz)
    else:
        inst.scale = (sx, sy, sz)
    inst.location = (px, py, pz)
    inst.rotation_mode = "XYZ"
    inst.rotation_euler = (0.0, 0.0, rz)
    return True


def place_sub_asset(
    tag_name: str,
    asset_id: str,
    loc_bottom: tuple[float, float, float],
    rot_z: float,
    size_m: tuple[float, float, float],
    *,
    mat_override=None,
    keep_xy: bool = True,
) -> bool:
    """Instance a normalized sub-asset (`.blend` or `.glb`, `z` = bottom resting plane) from `assets/` or `assets_library/`."""
    cand = _resolve_asset_file(asset_id)
    if cand is None:
        return False
    loaded = _load_template(str(cand))
    if loaded is None:
        return False
    tmpl, tw, td, th = loaded
    mesh_data = tmpl.data  # type: ignore[attr-defined]
    if mat_override is not None:
        mkey = (str(cand), mat_override.name)
        if mkey not in _MAT_MESH_CACHE:
            mc = mesh_data.copy()
            mc.materials.clear()
            mc.materials.append(mat_override)
            _MAT_MESH_CACHE[mkey] = mc
        mesh_data = _MAT_MESH_CACHE[mkey]

    inst = bpy.data.objects.new(f"Asset_{tag_name}", mesh_data)
    bpy.context.collection.objects.link(inst)
    sx, sy, sz = size_m[0] / tw, size_m[1] / td, size_m[2] / th
    if keep_xy:
        s_xy = min(sx, sy)
        inst.scale = (s_xy, s_xy, sz)
    else:
        inst.scale = (sx, sy, sz)
    inst.location = loc_bottom
    inst.rotation_mode = "XYZ"
    inst.rotation_euler = (0.0, 0.0, rot_z)
    return True
