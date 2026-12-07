"""SketchUp bridge exporter: full 3D Blender DAE+GLB (or pure-Python quad fallback) + Ruby pages."""

from __future__ import annotations

import math
import os
import shutil
import subprocess
import sys
from html import escape
from pathlib import Path

from hd.assets.normalizer import find_blender_binary
from hd.blender.auto_render import compute_camera_pose
from hd.blender.build_floor import build_floor_via_blender
from hd.spatial.geom import item_polygon, wall_polygon
from hd.spatial.solver import ResolvedScene

BPY_SKP_PATH = Path(__file__).resolve().parent.parent / "blender" / "bpy_skp.py"
QUAD_FACE_INDEX_SETS = [(0, 3, 2, 1), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)]
DESIGNER_SKP_LAYERS = (
    "01_吊顶系统_Ceilings", "02_墙体门窗_Walls_Openings", "03_地面铺装_Floors_Rugs",
    "04_定制木作_Custom_Millwork", "05_活动家具_Loose_Furniture", "06_灯具五金软装_Fixtures_Decor",
)
_MILLWORK_SYMS = {
    "feature_wall", "sill", "sink_cabinet", "cooktop_cabinet", "fireplace", "screen",
    "tatami", "open_shelf", "wall_cabinet", "hood_wall_cab", "study_wall_cab",
    "tatami_wardrobe", "integrated_study_desk",
}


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


def _export_fallback_dae(scene: ResolvedScene, dae_path: Path) -> int:
    geoms, nodes = [], []
    for wall in scene.active_walls:
        coords = list(wall_polygon(wall).exterior.coords)[:-1]
        if len(coords) >= 4:
            gid = f"Wall_{wall.id}"
            geoms.append(_quad_prism_geom_xml(gid, coords, 0.0, wall.height_mm))
            nodes.append(f'      <node id="{escape(gid)}" name="{escape(gid)}"><instance_geometry url="#{escape(gid)}"/></node>')
    for item in scene.items:
        coords = list(item_polygon(item).exterior.coords)[:-1]
        if len(coords) >= 4:
            gid = f"Item_{item.id}"
            z0 = item.computed_transform.z_mm if item.computed_transform else 0.0
            geoms.append(_quad_prism_geom_xml(gid, coords, z0, z0 + item.size_mm[2]))
            nodes.append(f'      <node id="{escape(gid)}" name="{escape(gid)}"><instance_geometry url="#{escape(gid)}"/></node>')
    dae_xml = "\n".join([
        '<?xml version="1.0" encoding="utf-8"?>',
        '<COLLADA xmlns="http://www.collada.org/2005/11/COLLADASchema" version="1.4.1">',
        '  <asset><unit name="millimeter" meter="0.001"/><up_axis>Z_UP</up_axis></asset>',
        "  <library_geometries>", *geoms, "  </library_geometries>",
        '  <library_visual_scenes><visual_scene id="Scene" name="Scene">', *nodes, "  </visual_scene></library_visual_scenes>",
        '  <scene><instance_visual_scene url="#Scene"/></scene>\n</COLLADA>',
    ])
    dae_path.write_text(dae_xml, encoding="utf-8")
    return len(nodes)


def _camera_pages_ruby(scene: ResolvedScene) -> tuple[list[str], int]:
    views = [("00_全屋鸟瞰", "birdseye")] + [(r.name, r.id) for r in scene.rooms]
    lines: list[str] = []
    for label, view_id in views:
        pose = compute_camera_pose(scene, view_id)
        ex, ey, ez = (round(float(v) * 1000.0, 1) for v in pose["eye_m"])  # type: ignore[attr-defined]
        tx, ty, tz = (round(float(v) * 1000.0, 1) for v in pose["target_m"])  # type: ignore[attr-defined]
        if math.hypot(tx - ex, ty - ey, tz - ez) < 100.0:
            if view_id != "birdseye":
                continue
            ez += 5000.0
        idx = len(lines)
        up_vec = "Geom::Vector3d.new(0, 1, 0)" if math.hypot(tx - ex, ty - ey) < 1.0 else "Geom::Vector3d.new(0, 0, 1)"
        fov = round(2.0 * math.degrees(math.atan(12.0 / float(pose["focal_mm"]))), 1)
        safe_lbl = label.replace('"', "")
        ceil_vis = "false" if view_id == "birdseye" else "true"
        lines.append(
            f"ceil_layer.visible = {ceil_vis} if ceil_layer\n"
            f'cam_{idx} = Sketchup::Camera.new(Geom::Point3d.new({ex}.mm, {ey}.mm, {ez}.mm), '
            f'Geom::Point3d.new({tx}.mm, {ty}.mm, {tz}.mm), {up_vec})\n'
            f'cam_{idx}.fov = {fov}\n'
            f'model.active_view.camera = cam_{idx}\n'
            f'pg_{idx} = model.pages["{safe_lbl}"] || model.pages.add("{safe_lbl}")\n'
            f'pg_{idx}.transition_time = 0.8\n'
            f"pg_{idx}.use_hidden_layers = true\n"
            f"pg_{idx}.update(33)"
        )
    return lines, len(lines)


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
    """Export full 3D .dae/.glb via Blender (or quad fallback) + multi-page SketchUp Ruby bridge."""
    out_dir.mkdir(parents=True, exist_ok=True)
    dae_path = out_dir / f"{scene.variant.variant_id}_model.dae"
    glb_path = out_dir / f"{scene.variant.variant_id}_model.glb"
    skp_path = out_dir / f"{scene.variant.variant_id}_model.skp"
    rb_path = out_dir / "import_to_skp.rb"

    blender_bin = find_blender_binary() if prefer_blender else None
    full_3d = False
    if blender_bin is not None:
        blend_path = out_dir / "scene.blend"
        if not blend_path.exists() or blend_path.stat().st_mtime < scene.state_path.stat().st_mtime:
            build_floor_via_blender(scene.state_path, blend_path)
        item_ids = ",".join(it.id for it in scene.items)
        proc = subprocess.run(
            [blender_bin, "-b", "--python-exit-code", "1", str(blend_path), "-P", str(BPY_SKP_PATH), "--", str(dae_path), str(glb_path), item_ids],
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
        comp_count = _export_fallback_dae(scene, dae_path)

    millwork_tags = [f"Item_{it.id}" for it in scene.items if it.category in {"wardrobe", "cabinet"} or it.lod200 is not None or it.symbol in _MILLWORK_SYMS]
    decor_tags = [f"Item_{it.id}" for it in scene.items if it.symbol in {"curtain", "sheer"}]
    mw_rb = "[" + ", ".join(f'"{t}"' for t in millwork_tags) + "]"
    dc_rb = "[" + ", ".join(f'"{t}"' for t in decor_tags) + "]"
    lay_rb = "[" + ", ".join(f'"{ln}"' for ln in DESIGNER_SKP_LAYERS) + "]"

    cam_blocks, cam_cnt = _camera_pages_ruby(scene)
    body_lines = [
        "  model = Sketchup.active_model\n  ents_before = model.entities.to_a\n  defs_before = model.definitions.to_a",
        f'  dae_file = "{dae_path.resolve()}"',
        "  begin\n    model.import(dae_file, { :merge_coplanar_faces => true, :show_summary => false })\n  rescue TypeError\n    model.import(dae_file, false)\n  end",
        "  if (model.entities.to_a - ents_before).empty?\n    new_defs = (model.definitions.to_a - defs_before).reject { |d| d.group? || d.image? }\n    root_def = new_defs.find { |d| d.instances.empty? } || new_defs.last\n    model.entities.add_instance(root_def, Geom::Transformation.new) if root_def\n  end",
        '  Sketchup.send_action("selectSelectionTool:")\n  canon_mats = {}\n  strip_re = /(?:\\.\\d{3}|#\\d+)$/',
        "  model.materials.to_a.sort_by { |m| m.name.length }.each do |m|\n    base = m.name.sub(strip_re, '')\n    m.name = base if m.name != base && model.materials[base].nil?\n    canon_mats[base] ||= m\n  end",
        "  remap_ents = lambda do |ents|\n    ents.each do |e|\n      e.material = canon_mats[e.material.name.sub(strip_re, '')] if e.respond_to?(:material) && e.material\n      e.back_material = canon_mats[e.back_material.name.sub(strip_re, '')] if e.is_a?(Sketchup::Face) && e.back_material\n    end\n  end",
        "  remap_ents.call(model.entities)\n  model.definitions.each { |d| remap_ents.call(d.entities) }\n  model.materials.purge_unused if model.materials.respond_to?(:purge_unused)",
        f"  sys_layers = {lay_rb}.each_with_object({{}}) {{ |nm, h| h[nm] = model.layers[nm] || model.layers.add(nm) }}",
        '  ceil_layer = sys_layers["01_吊顶系统_Ceilings"]',
        f"  mw_tags, dc_tags = {mw_rb}, {dc_rb}",
        "  route_ci = lambda do |ci|",
        '    tag = "#{ci.definition.name}|#{ci.name}"',
        '    if tag =~ /(?:^|\\|)(?:Ceilings|Ceiling_)/',
        '      ci.layer = sys_layers["01_吊顶系统_Ceilings"]',
        '    elsif dc_tags.any? { |t| tag.include?(t) } || tag =~ /(?:Obs_Sc|Obs_Gal|GalleryCanvas_|Chand_|DeskLamp_|SbLamp_|Obs_FullSheer|Obs_SideDrape|CurtainWave_|Obs_Switch|DinTray_|DinVase_|CofTray_|CofBooks_|TeaVase_)/',
        '      ci.layer = sys_layers["06_灯具五金软装_Fixtures_Decor"]',
        '    elsif tag =~ /(?:^|\\|)(?:Floors|Floor_)|(?:Obs_Rug|Obs_Threshold|Obs_Skirt|Obs_BathTile)/',
        '      ci.layer = sys_layers["03_地面铺装_Floors_Rugs"]',
        '    elsif tag =~ /(?:^|\\|)(?:Walls|Wall_|WallShell|WindowGlass)|(?:Obs_Door|Obs_DrRos|Obs_DrLev|Obs_Win|Obs_Head_|Obs_Jamb|Obs_PartGlass|Obs_Grid)/',
        '      ci.layer = sys_layers["02_墙体门窗_Walls_Openings"]',
        "    elsif mw_tags.any? { |t| tag.include?(t) }",
        '      ci.layer = sys_layers["04_定制木作_Custom_Millwork"]',
        '    elsif tag.include?("Item_")',
        '      ci.layer = sys_layers["05_活动家具_Loose_Furniture"]',
        '    elsif tag.include?("Obs_")',
        '      ci.layer = sys_layers["02_墙体门窗_Walls_Openings"]',
        "    end",
        "  end",
        "  model.definitions.each { |d| d.entities.grep(Sketchup::ComponentInstance).each(&route_ci) }",
        "  model.entities.grep(Sketchup::ComponentInstance).each(&route_ci)",
        *(f"  {ln}" for blk in cam_blocks for ln in blk.splitlines()),
        "  ceil_layer.visible = false",
        "  model.pages.selected_page = model.pages[0] if model.pages.count > 0",
        f'  model.save("{skp_path.resolve()}")',
    ]
    rb_lines = [
        "# Run via SketchUp -RubyStartup OR Ruby Console: load '<path>/import_to_skp.rb'",
        "hd_run_import = lambda do",
        *body_lines,
        "end",
        "if Sketchup.active_model",
        "  hd_run_import.call",
        "else",
        "  hd_tries = 0",
        "  hd_tid = UI.start_timer(0.5, true) do",
        "    hd_tries += 1",
        "    if Sketchup.active_model",
        "      UI.stop_timer(hd_tid)",
        "      hd_run_import.call",
        "    elsif hd_tries > 120",
        "      UI.stop_timer(hd_tid)",
        "    end",
        "  end",
        "end",
    ]
    rb_path.write_text("\n".join(rb_lines) + "\n", encoding="utf-8")

    skp_bin = find_sketchup_binary()
    launch_mode = launch_sketchup(skp_bin, rb_path, skp_path, scene.state_path) if (open_skp and skp_bin) else None
    return {
        "dae_path": str(dae_path),
        "glb_path": str(glb_path) if (full_3d and glb_path.exists()) else None,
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
