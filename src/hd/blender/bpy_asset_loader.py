"""Pure Blender (`bpy`/`mathutils`) cached `.glb` 3D furniture asset loader.

ONLY imports Python stdlib, `bpy`, and `mathutils`; NEVER imports `hd` or `.venv` packages.
"""

from __future__ import annotations

from pathlib import Path

import bpy  # type: ignore[import-not-found]
from mathutils import Vector  # type: ignore[import-not-found]

_TEMPLATE_CACHE: dict[str, tuple[object, float, float, float]] = {}
_MAT_MESH_CACHE: dict[tuple[str, str], object] = {}
_SUB_ASSETS_DIR: Path | None = None


def reset_asset_cache(resolved_json: Path | None = None, state_path_str: str | None = None) -> None:
    """Clear cached mesh templates and locate `<project>/assets` at the start of `run_build`."""
    global _SUB_ASSETS_DIR
    _TEMPLATE_CACHE.clear()
    _MAT_MESH_CACHE.clear()
    _SUB_ASSETS_DIR = None
    probes = ([Path(state_path_str).resolve()] if state_path_str else []) + ([resolved_json.resolve()] if resolved_json else [])
    for base in probes:
        for parent in base.parents:
            cand = parent / "assets"
            if cand.is_dir():
                _SUB_ASSETS_DIR = cand
                return


def _load_template(glb_path: str) -> tuple[object, float, float, float] | None:
    if glb_path in _TEMPLATE_CACHE:
        return _TEMPLATE_CACHE[glb_path]
    p = Path(glb_path)
    if not p.exists():
        return None

    before = set(bpy.data.objects)
    bpy.ops.import_scene.gltf(filepath=str(p.resolve()))
    added = list(set(bpy.data.objects) - before)
    meshes = [o for o in added if o.type == "MESH" and len(o.data.vertices) >= 3]
    for non_mesh in added:
        if non_mesh not in meshes:
            bpy.data.objects.remove(non_mesh, do_unlink=True)
    if not meshes:
        return None

    bpy.ops.object.select_all(action="DESELECT")
    for m in meshes:
        m.select_set(True)
    bpy.context.view_layer.objects.active = meshes[0]
    if len(meshes) > 1:
        bpy.ops.object.join()
    tmpl = bpy.context.view_layer.objects.active
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)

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
    _TEMPLATE_CACHE[glb_path] = entry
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
    """Place a normalized `.glb` furniture mesh instance if `asset_glb_path` is present."""
    glb_path = str(item.get("asset_glb_path") or "")
    if not glb_path:
        return False
    loaded = _load_template(glb_path)
    if loaded is None:
        return False
    tmpl, tw, td, th = loaded
    iid = str(item["id"])
    inst = bpy.data.objects.new(f"Asset_{iid}", tmpl.data)  # type: ignore[attr-defined]
    bpy.context.collection.objects.link(inst)

    # Preserve aspect when asset was normalized with preserve_xy_aspect to fit inside (w, d)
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
    """Instance a normalized sub-asset `.glb` (`z` = bottom resting plane) when present in `assets/`."""
    if _SUB_ASSETS_DIR is None:
        return False
    cand = _SUB_ASSETS_DIR / asset_id / f"{asset_id}_norm.glb"
    if not cand.is_file():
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
