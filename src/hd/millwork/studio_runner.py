"""Headless standalone cabinet studio launcher (Sculta white-model/breakdown + Blender PBR + SketchUp Group bridge)."""

from __future__ import annotations

import json
import re
import subprocess
import sys
from pathlib import Path

from hd.assets.normalizer import find_blender_binary
from hd.millwork.sculta_studio import run_sculta_cabinet_build
from hd.millwork.spec import CompiledMillwork

BPY_CABINET_STUDIO_PATH = Path(__file__).resolve().parent / "bpy_cabinet_studio.py"
SKP_LAYER_CARCASS = "01_木作柜体内构板件_Carcass"
SKP_LAYER_DOORS = "02_木作门板格栅_Doors"
SKP_PAGE_CLOSED = "01_闭门完整外观"
SKP_PAGE_OPEN = "02_去门内部板件审查"


def _safe_unit_id(raw: str) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9_.-]+", "_", raw.strip()).strip("_")
    if not cleaned:
        raise ValueError(f"Invalid empty MillworkUnitSpec.unit_id: {raw!r}")
    return cleaned


def find_project_textures_dir(start_path: Path) -> Path | None:
    """Walk up parent directories from `start_path` looking for `assets/textures`."""
    resolved = start_path.resolve()
    base = resolved if resolved.is_dir() else resolved.parent
    if base.name == "textures" and base.parent.name == "assets" and base.is_dir():
        return base
    for directory in (base, *base.parents):
        cand = directory / "assets" / "textures"
        if cand.is_dir():
            return cand
    return None


def write_cabinet_skp_ruby(dae_path: Path, skp_path: Path, rb_path: Path, hier_path: Path | None = None) -> None:
    """Write `import_cabinet_skp.rb` building native nested `Sketchup::Group`s + 2 tags + 2 scene pages."""
    rb_path.parent.mkdir(parents=True, exist_ok=True)
    dae_abs = str(dae_path.resolve()).replace("\\", "/")
    skp_abs = str(skp_path.resolve()).replace("\\", "/")
    hier_abs = str((hier_path or dae_path.with_name(f"{dae_path.stem}_hierarchy.json")).resolve()).replace("\\", "/")

    rb_lines = [
        "# Run via SketchUp -RubyStartup OR Ruby Console: load '<path>/import_cabinet_skp.rb'",
        "hd_import_cabinet = lambda do",
        '  require "json"',
        "  model = Sketchup.active_model",
        '  model.start_operation("HD Import Cabinet Groups", true)',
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
        f'  carcass_layer = model.layers["{SKP_LAYER_CARCASS}"] || model.layers.add("{SKP_LAYER_CARCASS}")',
        f'  doors_layer = model.layers["{SKP_LAYER_DOORS}"] || model.layers.add("{SKP_LAYER_DOORS}")',
        f'  sys_layers = {{ "{SKP_LAYER_CARCASS}" => carcass_layer, "{SKP_LAYER_DOORS}" => doors_layer }}',
        "  is_wrapper = lambda do |e|",
        "    next false unless e.valid? && (e.is_a?(Sketchup::ComponentInstance) || e.is_a?(Sketchup::Group))",
        "    de = e.definition.entities",
        "    !de.any? { |x| x.is_a?(Sketchup::Face) } && de.any? { |x| x.is_a?(Sketchup::ComponentInstance) || x.is_a?(Sketchup::Group) }",
        "  end",
        "  8.times do",
        "    wraps = (model.entities.to_a - ents_before).select(&is_wrapper)",
        "    break if wraps.empty?",
        "    wraps.each { |w| w.explode if w.valid? }",
        "  end",
        '  hier_doc = File.exist?(hier_file) ? JSON.parse(File.read(hier_file, :encoding => "UTF-8")) : {}',
        "  by_key = {}",
        '  (hier_doc["leaves"] || {}).each_value { |v| by_key[v["leaf_key"]] = v if v["leaf_key"] }',
        "  buckets = Hash.new { |h, k| h[k] = [] }",
        "  (model.entities.to_a - ents_before).each do |ent|",
        "    next unless ent.valid? && (ent.is_a?(Sketchup::ComponentInstance) || ent.is_a?(Sketchup::Group))",
        "    k_cand = ent.name.empty? ? ent.definition.name.sub(strip_re, '') : ent.name.sub(strip_re, '')",
        "    meta = by_key[k_cand] || by_key.values.find { |v| k_cand.include?(v['leaf_key']) }",
        f'    is_dr = (k_cand =~ /^(?:Doors_|Front_)/i) || (meta && meta["skp_tag"] == "{SKP_LAYER_DOORS}")',
        f'    gpath = (meta && meta["group_path"]) || [is_dr ? "{SKP_LAYER_DOORS}" : "{SKP_LAYER_CARCASS}"]',
        "    ent.layer = is_dr ? doors_layer : carcass_layer",
        '    ent.name = (meta && meta["display_name"]) || k_cand',
        "    buckets[gpath] << ent",
        "  end",
        "  max_d = buckets.keys.map(&:length).max || 0",
        "  max_d.downto(1) do |d|",
        "    buckets.keys.select { |k| k.length == d }.sort.each do |path|",
        "      kids = buckets[path].select { |c| c.valid? && c.parent == model }",
        "      next if kids.empty?",
        "      grp = model.entities.add_group(kids)",
        "      grp.name = path.last",
        "      grp.layer = sys_layers[path[0]] || carcass_layer",
        "      buckets[path[0...-1]] << grp if d > 1",
        "    end",
        "  end",
        "  bb = model.bounds",
        "  span = [bb.width, bb.height, bb.depth, 1000.mm].max",
        "  cam = Sketchup::Camera.new(Geom::Point3d.new(bb.center.x + span * 0.44, bb.max.y + span * 1.48, bb.center.z), bb.center, Geom::Vector3d.new(0, 0, 1))",
        "  cam.fov = 38.0",
        "  model.active_view.camera = cam",
        "  model.active_view.zoom_extents",
        "  carcass_layer.visible, doors_layer.visible = true, true",
        f'  pg1 = model.pages["{SKP_PAGE_CLOSED}"] || model.pages.add("{SKP_PAGE_CLOSED}")',
        "  pg1.transition_time, pg1.use_hidden_layers = 0.6, true",
        "  pg1.update(33)",
        "  doors_layer.visible = false",
        f'  pg2 = model.pages["{SKP_PAGE_OPEN}"] || model.pages.add("{SKP_PAGE_OPEN}")',
        "  pg2.transition_time, pg2.use_hidden_layers = 0.6, true",
        "  pg2.update(33)",
        "  doors_layer.visible = true",
        "  model.pages.selected_page = pg1",
        "  model.commit_operation",
        f'  model.save("{skp_abs}")',
        "end",
        "if Sketchup.active_model",
        "  hd_import_cabinet.call",
        "else",
        "  hd_tries = 0",
        "  hd_tid = UI.start_timer(0.5, true) do",
        "    hd_tries += 1",
        "    if Sketchup.active_model",
        "      UI.stop_timer(hd_tid); hd_import_cabinet.call",
        "    elsif hd_tries > 120",
        "      UI.stop_timer(hd_tid)",
        "    end",
        "  end",
        "end",
    ]
    rb_path.write_text("\n".join(rb_lines) + "\n", encoding="utf-8")

    if sys.platform == "darwin":
        cmd_path = rb_path.parent / "一键用SketchUp打开单柜.command"
        cmd_lines = [
            "#!/usr/bin/env bash",
            "set -euo pipefail",
            'DIR="$(cd "$(dirname "$0")" && pwd)"',
            f'SKP_FILE="$DIR/{skp_path.name}"; DAE_FILE="$DIR/{dae_path.name}"; RB_FILE="$DIR/{rb_path.name}"; SKP_APP=""',
            'for cand in /Applications/SketchUp*/SketchUp.app /Applications/SketchUp.app "$HOME"/Applications/SketchUp*/SketchUp.app; do',
            '  if [ -d "$cand" ]; then SKP_APP="$cand"; break; fi',
            "done",
            'if [ -z "$SKP_APP" ]; then echo "SketchUp.app not found in /Applications" >&2; exit 1; fi',
            'if [ -f "$SKP_FILE" ] && [ "$SKP_FILE" -nt "$DAE_FILE" ]; then open -a "$SKP_APP" "$SKP_FILE"; else open -a "$SKP_APP" --args -RubyStartup "$RB_FILE"; fi',
        ]
        cmd_path.write_text("\n".join(cmd_lines) + "\n", encoding="utf-8")
        cmd_path.chmod(0o755)


def build_standalone_cabinet_studio(
    compiled: CompiledMillwork,
    out_dir: Path,
    *,
    textures_dir: Path | None = None,
    render_views: bool = True,
    samples: int = 28,
    script_only: bool = False,
    engine: str = "auto",
) -> dict[str, object]:
    """Build standalone cabinet via Sculta (fast white-model/exploded breakdown) and/or Blender (PBR studio)."""
    if not compiled.parts:
        raise ValueError(f"CompiledMillwork '{compiled.spec.unit_id}' contains zero PanelPart entries")
    if engine not in {"auto", "sculta", "blender"}:
        raise ValueError(f"Unsupported cabinet studio engine '{engine}'; expected 'auto', 'sculta', or 'blender'")

    unit_id = _safe_unit_id(compiled.spec.unit_id)
    out_dir = out_dir.resolve()
    out_dir.mkdir(parents=True, exist_ok=True)

    sculta_res = run_sculta_cabinet_build(compiled, out_dir, script_only=(script_only or engine == "blender"))
    hier_path = Path(str(sculta_res["hierarchy_json"]))

    out_blend, out_glb = out_dir / f"{unit_id}.blend", out_dir / f"{unit_id}.glb"
    out_dae, out_skp = out_dir / f"{unit_id}.dae", out_dir / f"{unit_id}.skp"
    out_rb, job_json = out_dir / "import_cabinet_skp.rb", out_dir / f"{unit_id}_studio_job.json"

    shared_tex = Path(__file__).resolve().parents[3] / "textures_library" / "textures"
    resolved_tex = (
        textures_dir
        or find_project_textures_dir(out_dir)
        or find_project_textures_dir(Path.cwd())
        or (shared_tex if shared_tex.is_dir() else None)
    )
    renders = (
        {
            "closed_pbr": str((out_dir / "01_闭门外观棚拍_PBR.jpg").resolve()),
            "open_carcass_pbr": str((out_dir / "02_去门内构五金_PBR.jpg").resolve()),
            "exploded_clay": str((out_dir / "03_板件微爆炸拆解_白模.png").resolve()),
        }
        if render_views
        else {}
    )
    job_payload: dict[str, object] = {
        "compiled": compiled.model_dump(mode="json"),
        "textures_dir": str(resolved_tex.resolve()) if resolved_tex is not None else None,
        "out_blend": str(out_blend),
        "out_glb": str(out_glb),
        "out_dae": str(out_dae),
        "render_views": bool(render_views),
        "samples": max(4, int(samples)),
        "renders": renders,
    }
    job_json.write_text(json.dumps(job_payload, ensure_ascii=False, indent=2), encoding="utf-8")
    write_cabinet_skp_ruby(out_dae, out_skp, out_rb, hier_path)

    blender_bin = find_blender_binary()
    summary: dict[str, object] = {
        "ok": True,
        "unit_id": unit_id,
        "engine": engine,
        "blender_executed": False,
        "sculta_executed": bool(sculta_res["sculta_executed"]),
        "sculta": sculta_res,
        "hierarchy_json": str(hier_path),
        "part_count": len(compiled.parts),
        "carcass_part_count": sum(1 for p in compiled.parts if p.layer_group == "carcass"),
        "front_part_count": sum(1 for p in compiled.parts if p.layer_group == "fronts"),
        "job_json": str(job_json),
        "blend_path": str(out_blend),
        "glb_path": str(sculta_res["assembled_glb"] if (engine == "sculta" and sculta_res["sculta_executed"]) else out_glb),
        "dae_path": str(out_dae),
        "skp_ruby_bridge": str(out_rb),
        "target_skp_path": str(out_skp),
        "renders": renders,
    }
    if engine == "sculta" or script_only or blender_bin is None:
        summary["blender_binary"] = blender_bin
        summary["command"] = f"blender -b --python-exit-code 1 -P {BPY_CABINET_STUDIO_PATH} -- {job_json}"
        return summary

    log_dir = out_dir / ".hd_logs"
    log_dir.mkdir(parents=True, exist_ok=True)
    log_file = log_dir / "cabinet_studio.log"
    proc = subprocess.run(
        [blender_bin, "-b", "--python-exit-code", "1", "-P", str(BPY_CABINET_STUDIO_PATH), "--", str(job_json)],
        capture_output=True, text=True, encoding="utf-8", errors="replace",
    )
    log_file.write_text(f"rc={proc.returncode}\nSTDOUT:\n{proc.stdout}\nSTDERR:\n{proc.stderr}\n", encoding="utf-8")
    if proc.returncode != 0:
        raise RuntimeError(f"Standalone cabinet Blender studio failed (rc={proc.returncode}); see {log_file}")
    summary["blender_executed"] = True
    summary["log_path"] = str(log_file)
    return summary
