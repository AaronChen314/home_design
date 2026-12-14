"""SketchUp Ruby (`import_to_skp.rb`) generator for native nested `Sketchup::Group` & `TagFolder` trees."""

from __future__ import annotations

import math
from pathlib import Path

from hd.blender.auto_render import compute_camera_pose
from hd.spatial.solver import ResolvedScene

DESIGNER_SKP_LAYERS = (
    "01_吊顶系统_Ceilings",
    "02_墙体门窗_Walls_Openings",
    "03_地面铺装_Floors_Rugs",
    "04_定制木作_Custom_Millwork",
    "05_活动家具_Loose_Furniture",
    "06_灯具五金软装_Fixtures_Decor",
)

SKP_TAG_FOLDERS: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("01_吊顶系统", ("01_吊顶系统_Ceilings", "01b_吊顶射灯灯带_Ceiling_Lights")),
    ("02_墙体门窗", ("02_墙体门窗_Walls_Openings", "02a_外围承重墙_Exterior_Walls", "02b_室内隔墙_Interior_Walls", "02c_门窗隔断_Openings")),
    ("03_地面铺装", ("03_地面铺装_Floors_Rugs", "03b_块毯软装_Area_Rugs")),
    ("04_定制木作", ("04_定制木作_Custom_Millwork", "04a_木作柜体骨架_Carcass", "04b_木作门板抽面_Doors", "04c_木作五金灯带_Hardware", "04d_木作柜内陈列_Vignettes")),
    ("05_活动家具", ("05_活动家具_Loose_Furniture",)),
    ("06_灯具软装洁具", ("06_灯具五金软装_Fixtures_Decor", "06a_窗帘布艺_Curtains", "06b_灯具开关_Lighting_Switches", "06c_挂画绿植软装_Art_Decor", "06d_卫浴洁具_Sanitary")),
)


def build_camera_pages_ruby(scene: ResolvedScene) -> tuple[list[str], int]:
    """Generate SketchUp camera scene tabs: standard birdseye, open-door millwork X-ray, shell-only, and per-room views."""
    views = [("00_全屋鸟瞰", "birdseye")] + [(r.name, r.id) for r in scene.rooms]
    lines: list[str] = []
    bird_cam_var: str | None = None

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
        if view_id == "birdseye":
            bird_cam_var = f"cam_{idx}"
        lines.append(
            "set_all_vis.call(true)\n"
            f"set_ceil_vis.call({ceil_vis})\n"
            f'cam_{idx} = Sketchup::Camera.new(Geom::Point3d.new({ex}.mm, {ey}.mm, {ez}.mm), '
            f'Geom::Point3d.new({tx}.mm, {ty}.mm, {tz}.mm), {up_vec})\n'
            f"cam_{idx}.fov = {fov}\n"
            f"model.active_view.camera = cam_{idx}\n"
            f'pg_{idx} = model.pages["{safe_lbl}"] || model.pages.add("{safe_lbl}")\n'
            f"pg_{idx}.transition_time = 0.8\n"
            f"pg_{idx}.use_hidden_layers = true\n"
            f"pg_{idx}.update(33)"
        )

    if bird_cam_var is not None:
        lines.append(
            f"model.active_view.camera = {bird_cam_var}\n"
            "set_all_vis.call(true)\n"
            "set_ceil_vis.call(false)\n"
            'sys_layers["04b_木作门板抽面_Doors"].visible = false if sys_layers["04b_木作门板抽面_Doors"]\n'
            'pg_mw = model.pages["00b_木作内构审查_去柜门"] || model.pages.add("00b_木作内构审查_去柜门")\n'
            "pg_mw.transition_time, pg_mw.use_hidden_layers = 0.6, true\n"
            "pg_mw.update(33)\n"
            "set_all_vis.call(true)\n"
            "set_ceil_vis.call(false)\n"
            '["05_活动家具_Loose_Furniture", "06_灯具五金软装_Fixtures_Decor", "06a_窗帘布艺_Curtains", "06b_灯具开关_Lighting_Switches", "06c_挂画绿植软装_Art_Decor", "03b_块毯软装_Area_Rugs"].each { |k| sys_layers[k].visible = false if sys_layers[k] }\n'
            'pg_sh = model.pages["00c_净硬装与定制底图"] || model.pages.add("00c_净硬装与定制底图")\n'
            "pg_sh.transition_time, pg_sh.use_hidden_layers = 0.6, true\n"
            "pg_sh.update(33)"
        )
        return lines, len(lines) + 1
    return lines, len(lines)


def write_skp_ruby_bridge(
    scene: ResolvedScene,
    dae_path: Path,
    hier_path: Path,
    skp_path: Path,
    rb_path: Path,
    millwork_ids: list[str] | None = None,
    decor_ids: list[str] | None = None,
) -> int:
    """Write `import_to_skp.rb` reconstructing 4-level native `Sketchup::Group`s + `TagFolder`s from `skp_hierarchy.json`."""
    dae_abs = str(dae_path.resolve()).replace("\\", "/")
    hier_abs = str(hier_path.resolve()).replace("\\", "/")
    skp_abs = str(skp_path.resolve()).replace("\\", "/")
    mw_rb = "[" + ", ".join(f'"Item_{i}"' for i in (millwork_ids or [])) + "]"
    dc_rb = "[" + ", ".join(f'"Item_{i}"' for i in (decor_ids or [])) + "]"

    folder_entries = ", ".join(
        f'"{fname}" => [' + ", ".join(f'"{t}"' for t in tags) + "]"
        for fname, tags in SKP_TAG_FOLDERS
    )
    cam_blocks, cam_cnt = build_camera_pages_ruby(scene)

    body_lines = [
        '  require "json"',
        "  model = Sketchup.active_model",
        '  model.start_operation("HD Import & Build Nested Groups", true)',
        "  ents_before, defs_before = model.entities.to_a, model.definitions.to_a",
        f'  dae_file = "{dae_abs}"',
        f'  hier_file = "{hier_abs}"',
        "  begin",
        "    model.import(dae_file, { :merge_coplanar_faces => true, :show_summary => false })",
        "  rescue TypeError",
        "    model.import(dae_file, false)",
        "  end",
        "  if (model.entities.to_a - ents_before).empty?",
        "    new_defs = (model.definitions.to_a - defs_before).reject { |d| d.group? || d.image? }",
        "    root_def = new_defs.find { |d| d.instances.empty? } || new_defs.last",
        "    model.entities.add_instance(root_def, Geom::Transformation.new) if root_def",
        "  end",
        "  new_top = model.entities.to_a - ents_before",
        "  if new_top.length == 1 && (new_top[0].is_a?(Sketchup::ComponentInstance) || new_top[0].is_a?(Sketchup::Group))",
        "    new_top[0].explode",
        "  end",
        '  Sketchup.send_action("selectSelectionTool:")',
        '  canon_mats, strip_re = {}, /(?:\\.\\d{3}|#\\d+)$/',
        "  model.materials.to_a.sort_by { |m| m.name.length }.each do |m|",
        "    base = m.name.sub(strip_re, '')",
        "    m.name = base if m.name != base && model.materials[base].nil?",
        "    canon_mats[base] ||= m",
        "  end",
        "  remap_ents = lambda do |ents|",
        "    ents.each do |e|",
        "      e.material = canon_mats[e.material.name.sub(strip_re, '')] if e.respond_to?(:material) && e.material",
        "      e.back_material = canon_mats[e.back_material.name.sub(strip_re, '')] if e.is_a?(Sketchup::Face) && e.back_material",
        "    end",
        "  end",
        "  remap_ents.call(model.entities)",
        "  model.definitions.each { |d| remap_ents.call(d.entities) }",
        "  model.materials.purge_unused if model.materials.respond_to?(:purge_unused)",
        f"  tag_folders = {{ {folder_entries} }}",
        "  sys_layers = {}",
        "  tag_folders.each do |fname, tnames|",
        "    folder = model.layers.respond_to?(:add_folder) ? (model.layers.folders.find { |f| f.name == fname } || model.layers.add_folder(fname)) : nil",
        "    tnames.each do |tn|",
        "      lay = model.layers[tn] || model.layers.add(tn)",
        "      lay.folder = folder if folder && lay.respond_to?(:folder=)",
        "      sys_layers[tn] = lay",
        "    end",
        "  end",
        "  is_wrapper = lambda do |e|",
        "    next false unless e.valid? && (e.is_a?(Sketchup::ComponentInstance) || e.is_a?(Sketchup::Group))",
        "    de = e.definition.entities",
        "    !de.any? { |x| x.is_a?(Sketchup::Face) } && de.any? { |x| x.is_a?(Sketchup::ComponentInstance) || x.is_a?(Sketchup::Group) }",
        "  end",
        "  12.times do",
        "    wraps = (model.entities.to_a - ents_before).select(&is_wrapper)",
        "    break if wraps.empty?",
        "    wraps.each { |w| w.explode if w.valid? }",
        "  end",
        '  hier_doc = File.exist?(hier_file) ? JSON.parse(File.read(hier_file, :encoding => "UTF-8")) : {}',
        '  leaves_map = hier_doc["leaves"] || {}',
        f"  mw_tags, dc_tags = {mw_rb}, {dc_rb}",
        "  by_name = {}",
        '  leaves_map.each_value { |v| by_name[v["display_name"]] = v if v["display_name"] }',
        "  fallback_path = lambda do |probe|",
        '    next ["01_吊顶系统_Ceilings", "Ceilings"] if probe =~ /Ceiling_/',
        '    next ["06_灯具五金软装_Fixtures_Decor", "Curtains"] if dc_tags.any? { |t| probe.include?(t) }',
        '    next ["03_地面铺装_Floors_Rugs", "Floors"] if probe =~ /Floor_|Obs_Rug|Obs_Skirt/',
        '    next ["04_定制木作_Custom_Millwork", probe] if mw_tags.any? { |t| probe.include?(t) }',
        '    next ["05_活动家具_Loose_Furniture", probe] if probe.include?("Item_")',
        '    ["02_墙体门窗_Walls_Openings", "Structure"]',
        "  end",
        "  buckets = Hash.new { |h, k| h[k] = [] }",
        "  (model.entities.to_a - ents_before).each do |ent|",
        "    next unless ent.valid? && (ent.is_a?(Sketchup::ComponentInstance) || ent.is_a?(Sketchup::Group))",
        '    probe = "#{ent.definition.name}|#{ent.name}"',
        "    m = probe.match(/HDLEAF_\\d{4}/)",
        "    meta = (m && leaves_map[m[0]]) || by_name[ent.name] || by_name[ent.definition.name.sub(strip_re, '')]",
        "    gpath = (meta && meta['group_path']) || fallback_path.call(probe)",
        "    tname = (meta && meta['skp_tag']) || gpath[0]",
        "    dname = (meta && meta['display_name']) || ent.definition.name",
        "    ent.name = dname",
        "    ent.definition.name = dname if ent.is_a?(Sketchup::ComponentInstance) && model.definitions[dname].nil?",
        "    ent.layer = sys_layers[tname] || sys_layers[gpath[0]] if (sys_layers[tname] || sys_layers[gpath[0]])",
        "    buckets[gpath] << ent",
        "  end",
        "  max_d = buckets.keys.map(&:length).max || 0",
        "  max_d.downto(1) do |d|",
        "    buckets.keys.select { |k| k.length == d }.sort.each do |path|",
        "      kids = buckets[path].select { |c| c.valid? && c.parent == model }",
        "      next if kids.empty?",
        "      grp = model.entities.add_group(kids)",
        "      grp.name = path.last",
        "      kid_layers = kids.map(&:layer).compact.uniq",
        "      grp.layer = (d > 1 && kid_layers.length == 1) ? kid_layers.first : (sys_layers[path[0]] || grp.layer)",
        "      buckets[path[0...-1]] << grp if d > 1",
        "    end",
        "  end",
        "  model.definitions.purge_unused if model.definitions.respond_to?(:purge_unused)",
        "  set_all_vis = lambda { |v| sys_layers.each_value { |l| l.visible = v } }",
        '  set_ceil_vis = lambda { |v| ["01_吊顶系统_Ceilings", "01b_吊顶射灯灯带_Ceiling_Lights"].each { |k| sys_layers[k].visible = v if sys_layers[k] } }',
        *(f"  {ln}" for blk in cam_blocks for ln in blk.splitlines()),
        "  set_all_vis.call(true)",
        "  set_ceil_vis.call(false)",
        "  model.pages.selected_page = model.pages[0] if model.pages.count > 0",
        "  model.commit_operation",
        f'  model.save("{skp_abs}")',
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
    return cam_cnt
