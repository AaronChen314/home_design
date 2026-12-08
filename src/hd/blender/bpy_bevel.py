"""Pure Blender (`bpy`) angle-limited craft micro-bevel & weighted-normal helper.

ONLY imports Python stdlib (`__future__`, `math`) and `bpy`; NEVER imports `hd` or `.venv` packages.
"""

from __future__ import annotations

import math

try:
    import bpy  # type: ignore[import-not-found]
except ModuleNotFoundError:
    bpy = None  # type: ignore[assignment]


def bevel_mesh_object(
    obj,
    width_m: float = 0.002,
    segments: int = 2,
    angle_deg: float = 32.0,
) -> None:
    """Add an angle-limited rounded `BEVEL` + `WEIGHTED_NORMAL` stack on a valid `"MESH"` object.

    Keeps flat architectural wall, ceiling, tile, and cabinet slab faces 100% crisp without
    pillow shading while 1.5mm-3.0mm 2-segment rounded edges catch physical specular highlights.
    """
    if bpy is None or obj is None or getattr(obj, "type", None) != "MESH":
        return
    mesh = getattr(obj, "data", None)
    polys = getattr(mesh, "polygons", None)
    mods = getattr(obj, "modifiers", None)
    if mesh is None or not polys or mods is None:
        return
    if mods.get("CraftBevel") is not None:
        return

    n_polys = len(polys)
    if hasattr(polys, "foreach_set"):
        polys.foreach_set("use_smooth", [True] * n_polys)
    else:
        for poly in polys:
            poly.use_smooth = True

    mod = mods.new("CraftBevel", "BEVEL")
    if mod is None:
        return
    mod.width = max(0.0005, float(width_m))
    mod.segments = max(1, int(segments))
    mod.profile = 0.5
    mod.limit_method = "ANGLE"
    mod.angle_limit = math.radians(float(angle_deg))
    mod.use_clamp_overlap = True
    if hasattr(mod, "harden_normals"):
        mod.harden_normals = True
    if hasattr(mod, "miter_outer"):
        mod.miter_outer = "MITER_ARC"

    wn = mods.new("CraftWeightedNormal", "WEIGHTED_NORMAL")
    if wn is not None:
        if hasattr(wn, "keep_sharp"):
            wn.keep_sharp = True
        if hasattr(wn, "weight"):
            wn.weight = 100
