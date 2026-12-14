"""SketchUp bridge exporter: 4-level grouped Blender DAE+GLB (or pure-Python quad fallback) + Ruby hierarchy."""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
from html import escape
from pathlib import Path

from shapely.geometry import Polygon

from hd.assets.normalizer import find_blender_binary
from hd.blender.build_floor import build_floor_via_blender
from hd.exporters.skp_ruby import DESIGNER_SKP_LAYERS, write_skp_ruby_bridge
from hd.spatial.geom import item_polygon, wall_polygon
from hd.spatial.solver import ResolvedScene

BPY_SKP_PATH = Path(__file__).resolve().parent.parent / "blender" / "bpy_skp.py"
QUAD_FACE_INDEX_SETS = [(0, 3, 2, 1), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)]
_MILLWORK_SYMS = {
    "feature_wall", "sill", "sink_cabinet", "cooktop_cabinet", "fireplace", "screen",
    "tatami", "open_shelf", "wall_cabinet", "hood_wall_cab", "study_wall_cab",
    "tatami_wardrobe", "integrated_study_desk",
}


def _clean(raw: str) -> str:
    return re.sub(r"[\s/\\:|]+", "_", raw.strip()).strip("_") or "Unassigned"


def _quad_prism_geom_xml(geom_id: str, corners_xy: list[tuple[float, float]], z0: float, z1: float) -> str:
    """Emit a pure-quad 6-face Collada <geometry> block in millimeter coordinates."""
    pts = [(x, y, z0) for x, y in corners_xy[:4]] + [(x, y, z1) for x, y in corners_xy[:4]]
    pos_str = " ".join(f"{x:.2f} {y:.2f} {z:.2f}" for x, y, z in pts)
    p_indices = " ".join(str(idx) for quad in QUAD_FACE_INDEX_SETS for idx in quad)
    return (
        f'    <geometry id="{escape(geom_id)}" name="{escape(geom_id)}"><mesh>\n'
        f'      <source id="{escape(geom_id)}-pos"><float_array id="{escape(geom_id)}-pos-arr" count="24">{pos_str}</float_array>'
        f'<technique_common><accessor source="#{escape(geom_id)}-pos-arr" count="8" stride="3">'
        f'<param name="X" type="float"/><param name="Y" type="float"/><param name="Z" type="float"/></accessor></technique_common></source>\n'
        f'      <vertices id="{escape(geom_id)}-vtx"><input semantic="POSITION" source="#{escape(geom_id)}-pos"/></vertices>\n'
        f'      <polylist count="6"><input semantic="VERTEX" source="#{escape(geom_id)}-vtx" offset="0"/>'
        f"<vcount>4 4 4 4 4 4</vcount><p>{p_indices}</p></polylist>\n"
        f"    </mesh></geometry>"
    )


def _export_fallback_dae(
    scene: ResolvedScene, dae_path: Path, hier_path: Path, mw_set: set[str], dc_set: set[str],
) -> int:
    geoms, nodes = [], []
    leaves: dict[str, dict[str, object]] = {}
    ob = scene.base_shell.outer_boundary
    outer_ring = Polygon(ob).exterior if len(ob) >= 3 else None
    rooms = {r.id: f"Room_{r.id}_{_clean(r.name or r.id)}" for r in scene.rooms}
    seq = 0

    for wall in scene.active_walls:
        coords = list(wall_polygon(wall).exterior.coords)[:-1]
        if len(coords) >= 4:
            seq += 1
            is_ext = bool(wall.load_bearing) if outer_ring is None else (float(wall_polygon(wall).centroid.distance(outer_ring)) <= wall.thickness_mm + 160.0)
            leaf_id = f"HDLEAF_{seq:04d}"
            gid = f"{leaf_id}__Wall_{wall.id}"
            geoms.append(_quad_prism_geom_xml(gid, coords, 0.0, wall.height_mm))
            nodes.append(f'      <node id="{escape(gid)}" name="{escape(gid)}"><instance_geometry url="#{escape(gid)}"/></node>')
            sub = "01_外围承重墙_Exterior_Walls" if is_ext else "02_室内隔墙_Interior_Walls"
            tag = "02a_外围承重墙_Exterior_Walls" if is_ext else "02b_室内隔墙_Interior_Walls"
            leaves[leaf_id] = {"leaf_key": gid, "display_name": f"Wall_{wall.id}", "group_path": ["02_墙体门窗_Walls_Openings", sub, f"Wall_{wall.id}"], "skp_tag": tag}

    for item in scene.items:
        coords = list(item_polygon(item).exterior.coords)[:-1]
        if len(coords) >= 4:
            seq += 1
            leaf_id = f"HDLEAF_{seq:04d}"
            gid = f"{leaf_id}__Item_{item.id}"
            z0 = item.computed_transform.z_mm if item.computed_transform else 0.0
            geoms.append(_quad_prism_geom_xml(gid, coords, z0, z0 + item.size_mm[2]))
            nodes.append(f'      <node id="{escape(gid)}" name="{escape(gid)}"><instance_geometry url="#{escape(gid)}"/></node>')
            rlbl = rooms.get(item.room_id or "", f"Room_{item.room_id or 'global'}")
            ulbl = f"Item_{item.id}_{_clean(item.name or item.id)}"
            cat = "06_灯具五金软装_Fixtures_Decor" if item.id in dc_set else ("04_定制木作_Custom_Millwork" if item.id in mw_set else "05_活动家具_Loose_Furniture")
            tag = "06a_窗帘布艺_Curtains" if item.id in dc_set else ("04a_木作柜体骨架_Carcass" if item.id in mw_set else cat)
            leaves[leaf_id] = {"leaf_key": gid, "display_name": f"Item_{item.id}", "group_path": [cat, rlbl, ulbl], "skp_tag": tag}

    dae_xml = "\n".join([
        '<?xml version="1.0" encoding="utf-8"?>',
        '<COLLADA xmlns="http://www.collada.org/2005/11/COLLADASchema" version="1.4.1">',
        '  <asset><unit name="millimeter" meter="0.001"/><up_axis>Z_UP</up_axis></asset>',
        "  <library_geometries>", *geoms, "  </library_geometries>",
        '  <library_visual_scenes><visual_scene id="Scene" name="Scene">', *nodes, "  </visual_scene></library_visual_scenes>",
        '  <scene><instance_visual_scene url="#Scene"/></scene>\n</COLLADA>',
    ])
    dae_path.write_text(dae_xml, encoding="utf-8")
    hier_path.write_text(json.dumps({"schema": "hd_skp_hierarchy_v1", "leaf_count": seq, "leaves": leaves}, ensure_ascii=False, indent=2), encoding="utf-8")
    return len(nodes)


def find_sketchup_binary() -> str | None:
    """Locate SketchUp Desktop binary across env override, PATH, macOS, and Windows."""
    env_bin = os.environ.get("HD_SKETCHUP_BIN")
    if env_bin and Path(env_bin).exists():
        return str(Path(env_bin).resolve())
    for name in ("SketchUp", "sketchup"):
        found = shutil.which(name)
        if found:
            return found
    if sys.platform == "darwin":
        for root in (Path("/Applications"), Path.home() / "Applications"):
            if not root.exists():
                continue
            for app_bin in sorted(root.glob("SketchUp*/SketchUp.app/Contents/MacOS/SketchUp"), reverse=True):
                if app_bin.exists():
                    return str(app_bin)
            direct = root / "SketchUp.app/Contents/MacOS/SketchUp"
            if direct.exists():
                return str(direct)
    elif sys.platform == "win32":
        for env_key in ("ProgramFiles", "ProgramFiles(x86)"):
            base = os.environ.get(env_key)
            if base and (Path(base) / "SketchUp").exists():
                for exe in sorted((Path(base) / "SketchUp").glob("SketchUp */SketchUp.exe"), reverse=True):
                    if exe.exists():
                        return str(exe)
    return None


def launch_sketchup(skp_bin: str, rb_path: Path, skp_path: Path, state_path: Path) -> str:
    """Launch SketchUp Desktop opening fresh .skp or auto-running import_to_skp.rb via -RubyStartup."""
    fresh_skp = skp_path.exists() and skp_path.stat().st_mtime >= state_path.stat().st_mtime
    mode = "open_skp" if fresh_skp else "ruby_startup"
    if sys.platform == "darwin" and ".app/Contents/MacOS/" in skp_bin:
        app_bundle = skp_bin.split(".app/Contents/MacOS/")[0] + ".app"
        cmd = ["open", "-a", app_bundle, str(skp_path.resolve())] if fresh_skp else ["open", "-a", app_bundle, "--args", "-RubyStartup", str(rb_path.resolve())]
    else:
        cmd = [skp_bin, str(skp_path.resolve())] if fresh_skp else [skp_bin, "-RubyStartup", str(rb_path.resolve())]
    subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
    return mode


def export_skp_bridge(scene: ResolvedScene, out_dir: Path, *, prefer_blender: bool = True, open_skp: bool = False) -> dict[str, object]:
    """Export 4-level grouped .dae/.glb + `skp_hierarchy.json` + native SketchUp Group Ruby bridge."""
    out_dir.mkdir(parents=True, exist_ok=True)
    vid = scene.variant.variant_id
    dae_path = out_dir / f"{vid}_model.dae"
    glb_path = out_dir / f"{vid}_model.glb"
    hier_path = out_dir / f"{vid}_hierarchy.json"
    skp_path = out_dir / f"{vid}_model.skp"
    rb_path = out_dir / "import_to_skp.rb"

    millwork_ids = [it.id for it in scene.items if it.category in {"wardrobe", "cabinet"} or it.lod200 is not None or it.symbol in _MILLWORK_SYMS]
    decor_ids = [it.id for it in scene.items if it.symbol in {"curtain", "sheer"}]

    blender_bin = find_blender_binary() if prefer_blender else None
    full_3d = False
    if blender_bin is not None:
        blend_path = out_dir / "scene.blend"
        if not blend_path.exists() or blend_path.stat().st_mtime < scene.state_path.stat().st_mtime:
            build_floor_via_blender(scene.state_path, blend_path)
        item_ids = ",".join(it.id for it in scene.items)
        mw_csv, dc_csv = ",".join(millwork_ids), ",".join(decor_ids)
        proc = subprocess.run(
            [blender_bin, "-b", "--python-exit-code", "1", str(blend_path), "-P", str(BPY_SKP_PATH), "--", str(dae_path), str(glb_path), item_ids, mw_csv, dc_csv, str(hier_path)],
            capture_output=True, text=True, encoding="utf-8", errors="replace",
        )
        log_dir = out_dir / ".hd_logs"
        log_dir.mkdir(parents=True, exist_ok=True)
        (log_dir / "blender_skp.log").write_text(f"rc={proc.returncode}\nSTDOUT:\n{proc.stdout}\nSTDERR:\n{proc.stderr}\n", encoding="utf-8")
        if proc.returncode != 0:
            raise RuntimeError(f"Blender SKP export failed (rc={proc.returncode}); see {log_dir / 'blender_skp.log'}")
        full_3d = True
        comp_count = dae_path.read_text(encoding="utf-8").count("<instance_geometry ")
    else:
        comp_count = _export_fallback_dae(scene, dae_path, hier_path, set(millwork_ids), set(decor_ids))

    cam_cnt = write_skp_ruby_bridge(scene, dae_path, hier_path, skp_path, rb_path, millwork_ids, decor_ids)
    skp_bin = find_sketchup_binary()
    launch_mode = launch_sketchup(skp_bin, rb_path, skp_path, scene.state_path) if (open_skp and skp_bin) else None
    return {
        "dae_path": str(dae_path),
        "glb_path": str(glb_path) if (full_3d and glb_path.exists()) else None,
        "hierarchy_json": str(hier_path),
        "skp_ruby_bridge": str(rb_path),
        "target_skp_path": str(skp_path),
        "full_3d_exported": full_3d,
        "camera_page_count": cam_cnt,
        "quad_component_count": comp_count,
        "sketchup_bin": skp_bin,
        "sketchup_launched": launch_mode is not None,
        "sketchup_launch_mode": launch_mode,
        "designer_layers": list(DESIGNER_SKP_LAYERS),
    }
