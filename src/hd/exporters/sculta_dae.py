"""Zero-Blender architectural white-model DAE + 4-level SketchUp hierarchy exporter (powered by `sculta_floor`)."""

from __future__ import annotations

import json
import math
import re
from html import escape
from pathlib import Path

from hd.blender.build_floor import build_fused_wall_data
from hd.blender.sculta_floor import compile_floor_clay_parts, run_sculta_floor_clay
from hd.blender.sculta_items import CLAY_TONES, ClayBoxPart
from hd.exporters.skp_ruby import write_skp_ruby_bridge
from hd.spatial.solver import ResolvedScene

_QUAD_FACES = ((0, 3, 2, 1), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7))


def _safe_id(raw: str) -> str:
    return re.sub(r"[^A-Za-z0-9_.-]+", "_", raw) or "id"


def _box_corners_3d(part: ClayBoxPart) -> list[tuple[float, float, float]]:
    cx, cy, cz = part.center_mm
    hx, hy, hz = part.size_mm[0] / 2.0, part.size_mm[1] / 2.0, part.size_mm[2] / 2.0
    rad = math.radians(part.rot_deg)
    c, s = math.cos(rad), math.sin(rad)
    xy = [(-hx, -hy), (hx, -hy), (hx, hy), (-hx, hy)]
    bot = [(cx + lx * c - ly * s, cy + lx * s + ly * c, cz - hz) for lx, ly in xy]
    top = [(cx + lx * c - ly * s, cy + lx * s + ly * c, cz + hz) for lx, ly in xy]
    return bot + top


def _ear_clip_ccw(ring_xy: list[tuple[float, float]]) -> list[tuple[int, int, int]]:
    """Triangulate any simple 2D CCW polygon (including concave L/U rooms) via deterministic ear-clipping."""
    n = len(ring_xy)
    if n < 3:
        return []
    if n == 3:
        return [(0, 1, 2)]

    def _cross(a: tuple[float, float], b: tuple[float, float], c: tuple[float, float]) -> float:
        return (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])

    def _pt_in_tri(p: tuple[float, float], a: tuple[float, float], b: tuple[float, float], c: tuple[float, float]) -> bool:
        return _cross(a, b, p) >= -1e-6 and _cross(b, c, p) >= -1e-6 and _cross(c, a, p) >= -1e-6

    idxs, tris = list(range(n)), []
    guard = n * n
    while len(idxs) > 3 and guard > 0:
        guard -= 1
        clipped = False
        m = len(idxs)
        for k in range(m):
            ia, ib, ic = idxs[(k - 1) % m], idxs[k], idxs[(k + 1) % m]
            a, b, c = ring_xy[ia], ring_xy[ib], ring_xy[ic]
            if _cross(a, b, c) <= 1e-6:
                continue
            if any(_pt_in_tri(ring_xy[j], a, b, c) for j in idxs if j not in (ia, ib, ic)):
                continue
            tris.append((ia, ib, ic))
            idxs.pop(k)
            clipped = True
            break
        if not clipped:
            break
    if len(idxs) == 3:
        tris.append((idxs[0], idxs[1], idxs[2]))
    return tris or [(0, i, i + 1) for i in range(1, n - 1)]


def _prism_geom_xml(gid: str, ring_xy: list[tuple[float, float]], z0: float, z1: float, mat_sym: str) -> str:
    area2 = sum(ring_xy[i][0] * ring_xy[(i + 1) % len(ring_xy)][1] - ring_xy[(i + 1) % len(ring_xy)][0] * ring_xy[i][1] for i in range(len(ring_xy)))
    ccw = list(ring_xy) if area2 >= 0.0 else list(reversed(ring_xy))
    n = len(ccw)
    pts = [(x, y, z0) for x, y in ccw] + [(x, y, z1) for x, y in ccw]
    pos_s = " ".join(f"{x:.2f} {y:.2f} {z:.2f}" for x, y, z in pts)
    tris = _ear_clip_ccw(ccw)
    bot_fs = [[c, b, a] for a, b, c in tris]
    top_fs = [[n + a, n + b, n + c] for a, b, c in tris]
    sides = [[i, (i + 1) % n, n + ((i + 1) % n), n + i] for i in range(n)]
    all_faces = [*bot_fs, *top_fs, *sides]
    vc_s = " ".join(str(len(f)) for f in all_faces)
    p_s = " ".join(str(vi) for f in all_faces for vi in f)
    return (
        f'    <geometry id="{escape(gid)}" name="{escape(gid)}"><mesh>\n'
        f'      <source id="{escape(gid)}-pos"><float_array id="{escape(gid)}-pos-arr" count="{len(pts) * 3}">{pos_s}</float_array>'
        f'<technique_common><accessor source="#{escape(gid)}-pos-arr" count="{len(pts)}" stride="3">'
        f'<param name="X" type="float"/><param name="Y" type="float"/><param name="Z" type="float"/></accessor></technique_common></source>\n'
        f'      <vertices id="{escape(gid)}-vtx"><input semantic="POSITION" source="#{escape(gid)}-pos"/></vertices>\n'
        f'      <polylist material="{escape(mat_sym)}" count="{len(all_faces)}"><input semantic="VERTEX" source="#{escape(gid)}-vtx" offset="0"/>'
        f"<vcount>{vc_s}</vcount><p>{p_s}</p></polylist>\n"
        f"    </mesh></geometry>"
    )


def _box_geom_xml(gid: str, part: ClayBoxPart, mat_sym: str) -> str:
    if part.ring_xy_mm and len(part.ring_xy_mm) >= 3:
        z0 = part.center_mm[2] - part.size_mm[2] / 2.0
        return _prism_geom_xml(gid, part.ring_xy_mm, z0, z0 + part.size_mm[2], mat_sym)
    pts = _box_corners_3d(part)
    pos_s = " ".join(f"{x:.2f} {y:.2f} {z:.2f}" for x, y, z in pts)
    p_idx = " ".join(str(i) for q in _QUAD_FACES for i in q)
    return (
        f'    <geometry id="{escape(gid)}" name="{escape(gid)}"><mesh>\n'
        f'      <source id="{escape(gid)}-pos"><float_array id="{escape(gid)}-pos-arr" count="24">{pos_s}</float_array>'
        f'<technique_common><accessor source="#{escape(gid)}-pos-arr" count="8" stride="3">'
        f'<param name="X" type="float"/><param name="Y" type="float"/><param name="Z" type="float"/></accessor></technique_common></source>\n'
        f'      <vertices id="{escape(gid)}-vtx"><input semantic="POSITION" source="#{escape(gid)}-pos"/></vertices>\n'
        f'      <polylist material="{escape(mat_sym)}" count="6"><input semantic="VERTEX" source="#{escape(gid)}-vtx" offset="0"/>'
        f"<vcount>4 4 4 4 4 4</vcount><p>{p_idx}</p></polylist>\n"
        f"    </mesh></geometry>"
    )


def export_clay_dae_and_hierarchy(
    scene: ResolvedScene,
    dae_path: Path,
    hier_path: Path,
    *,
    parts: list[ClayBoxPart] | None = None,
    include_ceilings: bool = True,
) -> int:
    """Write hole-cut segmented-wall + orientation-aware clay `.dae` and 4-level `skp_hierarchy.json` without Blender."""
    dae_path.parent.mkdir(parents=True, exist_ok=True)
    clay_parts = parts if parts is not None else compile_floor_clay_parts(scene, include_ceilings=include_ceilings)

    effects_xml, mats_xml = [], []
    for tone, ((r, g, b), _) in CLAY_TONES.items():
        alpha = 0.28 if tone == "glass" else 1.0
        tr = f'<transparent opaque="A_ONE"><color>1 1 1 1</color></transparent><transparency><float>{alpha:.2f}</float></transparency>' if alpha < 0.98 else ""
        effects_xml.append(f'    <effect id="fx_{tone}"><profile_COMMON><technique sid="common"><lambert><diffuse><color>{r:.3f} {g:.3f} {b:.3f} 1</color></diffuse>{tr}</lambert></technique></profile_COMMON></effect>')
        mats_xml.append(f'    <material id="mat_{tone}" name="Clay_{tone}"><instance_effect url="#fx_{tone}"/></material>')

    geoms_xml, nodes_xml = [], []
    leaves: dict[str, dict[str, object]] = {}
    seq = 0

    def _emit_leaf(dname: str, geom_fn, tone: str, gpath: list[str], skp_tag: str) -> None:
        nonlocal seq
        seq += 1
        leaf_id = f"HDLEAF_{seq:04d}"
        gid = f"{leaf_id}__{_safe_id(dname)}"
        msym = f"msym_{tone}"
        geoms_xml.append(geom_fn(gid, msym))
        nodes_xml.append(
            f'      <node id="n_{escape(gid)}" name="{escape(gid)}">'
            f'<instance_geometry url="#{escape(gid)}"><bind_material><technique_common>'
            f'<instance_material symbol="{msym}" target="#mat_{tone}"/>'
            f"</technique_common></bind_material></instance_geometry></node>"
        )
        leaves[leaf_id] = {"leaf_key": gid, "display_name": dname, "group_path": gpath, "skp_tag": skp_tag}

    # 1. True Z-band opening-cut segmented walls via Shapely (exact door & window cutouts!)
    wall_shells, _ = build_fused_wall_data(scene)
    for idx_w, sh in enumerate(wall_shells):
        ring = [(float(pt[0]), float(pt[1])) for pt in sh["outer"]]  # type: ignore[index]
        if len(ring) < 3:
            continue
        wid = str(sh.get("wall_id") or "main")
        is_ext = bool(sh.get("is_exterior", True))
        z0, h_mm = float(sh.get("z_min_mm", 0.0)), float(sh["height_mm"])  # type: ignore[arg-type]
        sub = "01_外围承重墙_Exterior_Walls" if is_ext else "02_室内隔墙_Interior_Walls"
        tag = "02a_外围承重墙_Exterior_Walls" if is_ext else "02b_室内隔墙_Interior_Walls"
        tone = "wall_ext" if is_ext else "wall_int"
        dname = f"Wall_{'Ext' if is_ext else 'Int'}_{wid}_b{idx_w}"
        _emit_leaf(dname, lambda g, ms, r=ring, za=z0, zb=z0 + h_mm: _prism_geom_xml(g, r, za, zb, ms), tone, ["02_墙体门窗_Walls_Openings", sub, f"Wall_{wid}"], tag)

    # 2. Doors, Windows, Beams, Slabs, Orientation-Aware Furniture & Split Carcass/Doors Cabinets
    for p in clay_parts:
        if p.display_name.startswith(("Wall_Ext_", "Wall_Int_")):
            continue
        t = p.tone if p.tone in CLAY_TONES else "furniture"
        _emit_leaf(p.display_name, lambda g, ms, pt=p: _box_geom_xml(g, pt, ms), t, p.group_path, p.skp_tag)

    dae_doc = "\n".join([
        '<?xml version="1.0" encoding="utf-8"?>',
        '<COLLADA xmlns="http://www.collada.org/2005/11/COLLADASchema" version="1.4.1">',
        '  <asset><unit name="millimeter" meter="0.001"/><up_axis>Z_UP</up_axis></asset>',
        "  <library_effects>", *effects_xml, "  </library_effects>",
        "  <library_materials>", *mats_xml, "  </library_materials>",
        "  <library_geometries>", *geoms_xml, "  </library_geometries>",
        '  <library_visual_scenes><visual_scene id="Scene" name="Scene">', *nodes_xml, "  </visual_scene></library_visual_scenes>",
        '  <scene><instance_visual_scene url="#Scene"/></scene>',
        "</COLLADA>",
    ])
    dae_path.write_text(dae_doc, encoding="utf-8")
    hier_path.write_text(json.dumps({"schema": "hd_skp_hierarchy_v1", "leaf_count": seq, "leaves": leaves}, ensure_ascii=False, indent=2), encoding="utf-8")
    return seq


def build_floor_clay_workbench(
    input_path: Path,
    out_dir: Path,
    *,
    rooms: list[str] | None = None,
    include_ceilings: bool = True,
    open_skp: bool = False,
    script_only: bool = False,
) -> dict[str, object]:
    """One-stop early-stage floorplan white-model builder (`base_shell.json` or `state.json` -> Sculta + grouped SU)."""
    from hd.exporters.to_skp import find_sketchup_binary, launch_sketchup

    scene, all_parts, sc_info = run_sculta_floor_clay(
        input_path, out_dir, rooms=rooms, include_ceilings=include_ceilings, script_only=script_only,
    )
    vid = scene.variant.variant_id
    dae_path = out_dir / f"{vid}_clay_model.dae"
    hier_path = out_dir / f"{vid}_clay_hierarchy.json"
    skp_path = out_dir / f"{vid}_clay_model.skp"
    rb_path = out_dir / "import_to_skp.rb"

    leaf_cnt = export_clay_dae_and_hierarchy(scene, dae_path, hier_path, parts=all_parts, include_ceilings=include_ceilings)
    mw_ids = [it.id for it in scene.items if it.category in {"wardrobe", "cabinet"} or it.lod200 is not None]
    dc_ids = [it.id for it in scene.items if str(it.symbol or "") in {"curtain", "sheer"}]
    cam_cnt = write_skp_ruby_bridge(scene, dae_path, hier_path, skp_path, rb_path, mw_ids, dc_ids)

    skp_bin = find_sketchup_binary()
    launch_mode = launch_sketchup(skp_bin, rb_path, skp_path, input_path.resolve()) if (open_skp and skp_bin and not script_only) else None
    return {
        **sc_info,
        "dae_path": str(dae_path),
        "hierarchy_json": str(hier_path),
        "skp_ruby_bridge": str(rb_path),
        "target_skp_path": str(skp_path),
        "dae_leaf_count": leaf_cnt,
        "camera_page_count": cam_cnt,
        "sketchup_launched": launch_mode is not None,
        "sketchup_launch_mode": launch_mode,
    }
