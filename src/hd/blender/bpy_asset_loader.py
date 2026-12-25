"""Pure Blender (`bpy`/`mathutils`) cached `.blend` + `.glb` 3D furniture & multi-part Sculta asset loader.

ONLY imports Python stdlib, `bpy`, and `mathutils`; NEVER imports `hd` or `.venv` packages.
"""

from __future__ import annotations

import math
from pathlib import Path

from bpy import context as _bctx  # type: ignore[import-not-found]
import bpy  # type: ignore[import-not-found]

_TEMPLATE_CACHE: dict[str, tuple[object, float, float, float]] = {}
_MULTIPART_CACHE: dict[str, tuple[list[tuple[str, object]], float, float, float]] = {}
_MAT_MESH_CACHE: dict[tuple[str, str], object] = {}
_PROJECT_ASSET_DIRS: list[Path] = []
_SHARED_LIB_DIR = Path(__file__).resolve().parents[3] / "assets_library"
_ORGANIC_TOKENS = (
    "sofa", "pillow", "cushion", "bed", "chair", "pouf", "bench", "plant",
    "olive", "floral", "vase", "sconce", "chandelier", "lamp", "bottle",
    "tray", "faucet", "toilet", "shower",
)
_SEMANTIC_PART_PREFIXES = (
    "carcass_", "fronts_", "front_", "door_", "pull_", "hardware_",
    "led_", "counter_", "vignette_", "shelf_", "part_", "sculta_",
)


def reset_asset_cache(resolved_json: Path | None = None, state_path_str: str | None = None) -> None:
    """Clear cached mesh templates and locate `<project>/assets` roots at the start of `run_build`."""
    _TEMPLATE_CACHE.clear()
    _MULTIPART_CACHE.clear()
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
        for cand in (
            root / aid / f"{aid}_norm.blend",
            root / aid / f"{aid}_norm.glb",
            root / "online_cache" / f"{aid}.blend",
            root / "online_cache" / f"{aid}.glb",
            root / "online_cache" / aid / f"{aid}.glb",
        ):
            if cand.is_file():
                return cand.resolve()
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
        bpy.context.view_layer.update()
        for obj in added:
            if obj.type == "MESH" and obj.parent is not None:
                mw = obj.matrix_world.copy()
                obj.parent = None
                obj.matrix_world = mw

    meshes = [
        o for o in added
        if o.type == "MESH"
        and not o.hide_render
        and len(o.data.vertices) >= 3
        and not o.name.startswith(("_Front", "_Right", "_Tpl_"))
    ]
    keep_set = set(meshes)
    for non_mesh in [o for o in added if o not in keep_set]:
        bpy.data.objects.remove(non_mesh, do_unlink=True)
    return meshes


def _vertices_bounds(meshes: list[object]) -> tuple[float, float, float, float, float, float]:
    """Compute `(tw, td, th, cx, cy, min_z)` directly from `mesh.vertices` (immune to stale headless `bound_box`)."""
    xs = [float(v.co.x) for m in meshes for v in m.data.vertices]  # type: ignore[attr-defined]
    ys = [float(v.co.y) for m in meshes for v in m.data.vertices]  # type: ignore[attr-defined]
    zs = [float(v.co.z) for m in meshes for v in m.data.vertices]  # type: ignore[attr-defined]
    x0, x1, y0, y1, z0, z1 = min(xs), max(xs), min(ys), max(ys), min(zs), max(zs)
    return max(1e-4, x1 - x0), max(1e-4, y1 - y0), max(1e-4, z1 - z0), (x0 + x1) / 2.0, (y0 + y1) / 2.0, z0


def _is_semantic_multipart(meshes: list[object], stem_low: str) -> bool:
    if len(meshes) <= 1 or any(tok in stem_low for tok in _ORGANIC_TOKENS):
        return False
    return any(str(m.name).lower().startswith(_SEMANTIC_PART_PREFIXES) for m in meshes)  # type: ignore[attr-defined]


def _normalize_part_tag(raw_name: str) -> str:
    low = raw_name.lower()
    if low.startswith(("fronts_", "front_", "door_")):
        return f"Door_{raw_name}"
    if low.startswith(("pull_", "hardware_", "led_")):
        return f"Pull_{raw_name}"
    if low.startswith("vignette_"):
        return f"Bk_{raw_name}"
    return f"Carcass_{raw_name}"


def _cache_multipart(cache_key: str, meshes: list[object], stem: str) -> tuple[list[tuple[str, object]], float, float, float]:
    bpy.ops.object.select_all(action="DESELECT")
    for m in meshes:
        m.select_set(True)
    bpy.context.view_layer.objects.active = meshes[0]
    bpy.ops.object.make_single_user(object=True, obdata=True)
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)

    tw, td, th, cx, cy, mz = _vertices_bounds(meshes)

    parts: list[tuple[str, object]] = []
    for idx, m in enumerate(meshes):
        raw_nm = str(m.name).split(".")[0]  # type: ignore[attr-defined]
        ptag = _normalize_part_tag(raw_nm)
        if abs(cx) > 1e-4 or abs(cy) > 1e-4 or abs(mz) > 1e-4:
            m.location = (-cx, -cy, -mz)  # type: ignore[attr-defined]
            bpy.ops.object.select_all(action="DESELECT")
            m.select_set(True)  # type: ignore[attr-defined]
            bpy.context.view_layer.objects.active = m
            bpy.ops.object.transform_apply(location=True, rotation=False, scale=False)
        m.name = f"_Tpl_{stem}_{idx}_{raw_nm}"  # type: ignore[attr-defined]
        for col in list(m.users_collection):  # type: ignore[attr-defined]
            col.objects.unlink(m)
        parts.append((ptag, m))

    entry = (parts, tw, td, th)
    _MULTIPART_CACHE[cache_key] = entry
    return entry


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
    stem_low = p.stem.lower()
    if _is_semantic_multipart(meshes, stem_low):
        _cache_multipart(cache_key, meshes, p.stem)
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

    if len(tmpl.data.vertices) >= 400 or any(tok in stem_low for tok in _ORGANIC_TOKENS):
        if hasattr(bpy.ops.object, "shade_smooth_by_angle") and not tmpl.data.has_custom_normals:
            bpy.ops.object.shade_smooth_by_angle(angle=math.radians(46.0), keep_sharp_edges=True)
        else:
            for poly in tmpl.data.polygons:
                poly.use_smooth = True

    tw, td, th, cx, cy, mz = _vertices_bounds([tmpl])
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


def _compute_inst_scale(shape: str, w: float, d: float, h: float, tw: float, td: float, th: float) -> tuple[float, float, float]:
    sx, sy, sz = w / tw, d / td, h / th
    if abs(min(sx, sy) - 1.0) < 0.04 and abs(sz - 1.0) < 0.04 and max(sx, sy) >= 1.0:
        return (1.0, 1.0, 1.0)
    if shape == "circle":
        s_xy = min(sx, sy)
        return (s_xy, s_xy, sz)
    return (sx, sy, sz)


def place_asset_glb(
    item: dict[str, object], px: float, py: float, pz: float, rz: float, w: float, d: float, h: float,
) -> bool:
    """Place a normalized `.blend`/`.glb` (preserving multi-part Sculta sub-components when present)."""
    raw_path = str(item.get("asset_glb_path") or "").strip()
    aid = str(item.get("asset_id") or "").strip()
    resolved = _resolve_asset_file(aid, raw_path)
    if resolved is None:
        return False
    ckey = str(resolved.resolve())
    loaded = _load_template(ckey) if ckey not in _MULTIPART_CACHE else None
    iid, shape = str(item["id"]), str(item.get("shape", "rect"))

    if ckey in _MULTIPART_CACHE:
        parts, tw, td, th = _MULTIPART_CACHE[ckey]
        sc = _compute_inst_scale(shape, w, d, h, tw, td, th)
        for ptag, p_tmpl in parts:
            inst = bpy.data.objects.new(f"{ptag}_{iid}", p_tmpl.data)  # type: ignore[attr-defined]
            bpy.context.collection.objects.link(inst)
            inst.scale, inst.location = sc, (px, py, pz)
            inst.rotation_mode, inst.rotation_euler = "XYZ", (0.0, 0.0, rz)
        return True

    if loaded is None:
        return False
    tmpl, tw, td, th = loaded
    inst = bpy.data.objects.new(f"Asset_{iid}", tmpl.data)  # type: ignore[attr-defined]
    bpy.context.collection.objects.link(inst)
    inst.scale = _compute_inst_scale(shape, w, d, h, tw, td, th)
    inst.location = (px, py, pz)
    inst.rotation_mode, inst.rotation_euler = "XYZ", (0.0, 0.0, rz)
    return True


def place_sub_asset(
    tag_name: str, asset_id: str, loc_bottom: tuple[float, float, float], rot_z: float, size_m: tuple[float, float, float],
    *, mat_override=None, keep_xy: bool = True,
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
    inst.scale = (min(sx, sy), min(sx, sy), sz) if keep_xy else (sx, sy, sz)
    inst.location = loc_bottom
    inst.rotation_mode, inst.rotation_euler = "XYZ", (0.0, 0.0, rot_z)
    return True
