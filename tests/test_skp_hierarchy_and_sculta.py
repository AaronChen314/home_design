"""Tests for 4-level SketchUp Group/TagFolder hierarchy, wall segmentation, and Sculta cabinet breakdown."""

from __future__ import annotations

import json
import shutil
import subprocess
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

from hd.assets.normalizer import find_blender_binary
from hd.blender.render_suite import run_render_suite
from hd.cli import main as cli_main
from hd.exporters.to_skp import export_skp_bridge
from hd.millwork.compiler import compile_millwork_unit
from hd.millwork.presets_living import build_living_millwork_presets
from hd.millwork.sculta_studio import compile_sculta_cabinet_scripts, compute_panel_explosion_offset_mm
from hd.millwork.studio_runner import build_standalone_cabinet_studio
from hd.spatial.solver import load_scene, solve_scene


def _make_two_room_hierarchy_project(tmp_path: Path, multipart_glb: Path | None = None) -> Path:
    base_dir = tmp_path / "base"
    var_dir = tmp_path / "variants" / "v_grp"
    base_dir.mkdir(parents=True, exist_ok=True)
    var_dir.mkdir(parents=True, exist_ok=True)

    if multipart_glb is not None:
        adir = tmp_path / "assets" / "sculta_island"
        adir.mkdir(parents=True, exist_ok=True)
        shutil.copy2(multipart_glb, adir / "sculta_island_norm.glb")

    base = {
        "schema_version": "1.0",
        "unit": "mm",
        "outer_boundary": [[0.0, 0.0], [8200.0, 0.0], [8200.0, 5200.0], [0.0, 5200.0]],
        "walls": [
            {"id": "w_s", "start": [100.0, 100.0], "end": [8100.0, 100.0], "thickness_mm": 200.0, "load_bearing": True},
            {"id": "w_e", "start": [8100.0, 100.0], "end": [8100.0, 5100.0], "thickness_mm": 200.0, "load_bearing": True},
            {"id": "w_n", "start": [8100.0, 5100.0], "end": [100.0, 5100.0], "thickness_mm": 200.0, "load_bearing": True},
            {"id": "w_w", "start": [100.0, 5100.0], "end": [100.0, 100.0], "thickness_mm": 200.0, "load_bearing": True},
            {"id": "w_part", "start": [4800.0, 100.0], "end": [4800.0, 5100.0], "thickness_mm": 120.0, "load_bearing": False},
        ],
        "openings": [
            {"id": "d_study", "kind": "door", "wall_id": "w_part", "offset_mm": 900.0, "width_mm": 850.0, "height_mm": 2200.0, "sill_mm": 0.0},
            {"id": "win_liv", "kind": "window", "wall_id": "w_n", "offset_mm": 4200.0, "width_mm": 2200.0, "height_mm": 1500.0, "sill_mm": 600.0},
        ],
        "rooms": [
            {"id": "r_liv", "name": "客厅", "polygon": [[200.0, 200.0], [4740.0, 200.0], [4740.0, 5000.0], [200.0, 5000.0]]},
            {"id": "r_std", "name": "书房", "polygon": [[4860.0, 200.0], [8000.0, 200.0], [8000.0, 5000.0], [4860.0, 5000.0]]},
        ],
    }
    (base_dir / "base_shell.json").write_text(json.dumps(base, ensure_ascii=False), encoding="utf-8")

    items: list[dict[str, object]] = [
        {
            "id": "sofa_main",
            "name": "主沙发",
            "category": "sofa",
            "room_id": "r_liv",
            "size_mm": [2200.0, 920.0, 800.0],
            "placement": {"mode": "against_wall", "wall_id": "w_w", "align": "center"},
        },
        {
            "id": "cab_study",
            "name": "书房满墙书柜",
            "category": "cabinet",
            "room_id": "r_std",
            "size_mm": [2400.0, 400.0, 2400.0],
            "placement": {"mode": "against_wall", "wall_id": "w_e", "align": "center"},
            "lod200": {"door_count": 4, "front_style": "middle_open", "toe_kick_mm": 85.0},
        },
    ]
    if multipart_glb is not None:
        items.append({
            "id": "isl_01",
            "name": "非标西厨岛台",
            "category": "cabinet",
            "asset_id": "sculta_island",
            "room_id": "r_liv",
            "size_mm": [1600.0, 800.0, 900.0],
            "placement": {"mode": "absolute", "position_mm": [2800.0, 2200.0, 0.0]},
        })

    state = {
        "schema_version": "1.0",
        "variant_id": "v_grp",
        "base_shell_path": "../../base/base_shell.json",
        "items": items,
    }
    state_path = var_dir / "state.json"
    state_path.write_text(json.dumps(state, ensure_ascii=False), encoding="utf-8")
    return state_path


def test_sculta_cabinet_scripts_explosion_and_engine_mode(tmp_path: Path, monkeypatch) -> None:
    compiled = compile_millwork_unit(build_living_millwork_presets(None)[0])
    out_dir = tmp_path / "sculta_cab"
    art = compile_sculta_cabinet_scripts(compiled, out_dir)

    asm_txt = Path(str(art["assembled_sculta"])).read_text(encoding="utf-8")
    exp_txt = Path(str(art["exploded_sculta"])).read_text(encoding="utf-8")
    hier_doc = json.loads(Path(str(art["hierarchy_json"])).read_text(encoding="utf-8"))

    assert asm_txt.startswith("# Auto-generated")
    assert "axis=" not in asm_txt
    assert 'units("mm")' in asm_txt
    assert "| cut(box(" in asm_txt, "Wood shelves with LED channels must emit Sculta boolean groove cuts"
    assert "fronts_" in asm_txt and "carcass_" in asm_txt
    assert asm_txt != exp_txt

    door_part = next(p for p in compiled.parts if p.role == "door_front")
    back_part = next(p for p in compiled.parts if p.role == "back_panel")
    assert compute_panel_explosion_offset_mm(door_part, compiled.spec.overall_mm)[1] > 250.0
    assert compute_panel_explosion_offset_mm(back_part, compiled.spec.overall_mm)[1] < -180.0
    assert hier_doc["leaf_count"] == len(compiled.parts)

    # Pure Sculta engine mode with mock sculta binary (verifies zero Blender invocation + Fail-Loud check)
    fake_sculta = tmp_path / "fake_sculta.sh"
    fake_sculta.write_text(
        '#!/usr/bin/env bash\n'
        'while [[ $# -gt 0 ]]; do\n'
        '  if [[ "$1" == "--out" ]]; then echo -n "glTF_MOCK" > "$2"; shift 2;\n'
        '  elif [[ "$1" == "--render" ]]; then printf "\\x89PNG\\r\\n\\x1a\\nMOCK" > "$2"; shift 2;\n'
        '  else shift; fi\n'
        'done\n',
        encoding="utf-8",
    )
    fake_sculta.chmod(0o755)
    monkeypatch.setenv("HD_SCULTA_BIN", str(fake_sculta))

    res = build_standalone_cabinet_studio(compiled, tmp_path / "sculta_exec", engine="sculta")
    assert res["ok"] is True
    assert res["engine"] == "sculta"
    assert res["sculta_executed"] is True
    assert res["blender_executed"] is False
    assert Path(str(res["glb_path"])).read_bytes().startswith(b"glTF")
    assert Path(str(res["sculta"]["exploded_clay_png"])).read_bytes().startswith(b"\x89PNG")  # type: ignore[index]

    ruby_bin = shutil.which("ruby")
    if ruby_bin:
        chk = subprocess.run([ruby_bin, "-c", str(res["skp_ruby_bridge"])], capture_output=True, text=True)
        assert chk.returncode == 0, f"Invalid Ruby syntax in import_cabinet_skp.rb: {chk.stderr}"


def test_segmented_walls_4level_hierarchy_and_multipart_sculta_glb(tmp_path: Path) -> None:
    blender_bin = find_blender_binary()
    if blender_bin is None:
        pytest.skip("Blender binary not installed")

    # 1. Create a synthetic multi-part Sculta-style GLB (`carcass_box`, `door_front`, `pull_brass`)
    mp_glb = tmp_path / "raw_sculta_island.glb"
    gen_mp_expr = (
        "import bpy; bpy.ops.wm.read_factory_settings(use_empty=True); "
        "bpy.ops.mesh.primitive_cube_add(size=1.0, location=(0,0,0.45)); bpy.context.active_object.name='carcass_body'; "
        "bpy.ops.mesh.primitive_cube_add(size=0.4, location=(0,0.4,0.45)); bpy.context.active_object.name='door_panel'; "
        "bpy.ops.mesh.primitive_cube_add(size=0.05, location=(0,0.45,0.7)); bpy.context.active_object.name='pull_brass'; "
        f"bpy.ops.export_scene.gltf(filepath={str(mp_glb)!r}, export_format='GLB')"
    )
    proc_mp = subprocess.run([blender_bin, "-b", "--factory-startup", "--python-exit-code", "1", "--python-expr", gen_mp_expr], capture_output=True, text=True)
    assert proc_mp.returncode == 0, proc_mp.stderr

    state_path = _make_two_room_hierarchy_project(tmp_path, multipart_glb=mp_glb)
    scene = solve_scene(load_scene(state_path))
    exp_dir = tmp_path / "exports_live"
    skp_res = export_skp_bridge(scene, exp_dir)
    assert skp_res["full_3d_exported"] is True

    hier_path = Path(str(skp_res["hierarchy_json"]))
    assert hier_path.is_file()
    hier = json.loads(hier_path.read_text(encoding="utf-8"))
    leaves = list(hier["leaves"].values())

    # A. Exterior vs Interior walls MUST be individual objects (not a single WallShell!)
    wall_names = {lv["display_name"] for lv in leaves if lv["display_name"].startswith("Wall_")}
    assert {"Wall_Ext_w_s", "Wall_Ext_w_e", "Wall_Ext_w_n", "Wall_Ext_w_w", "Wall_Int_w_part"}.issubset(wall_names)
    assert "WallShell" not in {lv["display_name"] for lv in leaves}
    part_wall = next(lv for lv in leaves if lv["display_name"] == "Wall_Int_w_part")
    assert part_wall["group_path"] == ["02_墙体门窗_Walls_Openings", "02_室内隔墙_Interior_Walls", "Wall_w_part"]
    assert part_wall["skp_tag"] == "02b_室内隔墙_Interior_Walls"

    # B. Study cabinet MUST be split into Carcass, Fronts (Doors), Hardware, and Vignettes under one cabinet group
    cab_subroles = {
        lv["group_path"][3]
        for lv in leaves
        if len(lv["group_path"]) >= 4 and lv["group_path"][2].startswith("Item_cab_study")
    }
    assert "01_Carcass_柜体骨架与台面" in cab_subroles
    assert "02_Fronts_门板抽面" in cab_subroles
    assert "03_Hardware_五金灯带电器" in cab_subroles

    # C. Multi-part Sculta GLB asset (`isl_01`) MUST preserve Carcass, Door, and Hardware sub-parts!
    isl_subroles = {
        lv["group_path"][3]
        for lv in leaves
        if len(lv["group_path"]) >= 4 and lv["group_path"][2].startswith("Item_isl_01")
    }
    assert isl_subroles == {"01_Carcass_柜体骨架与台面", "02_Fronts_门板抽面", "03_Hardware_五金灯带电器"}

    # D. Door assembly (`d_study`) groups jambs, architrave, leaf & lever handles together
    door_leaves = [lv for lv in leaves if lv["group_path"][-1] == "Door_d_study"]
    assert len(door_leaves) >= 5

    # E. Ruby script passes `ruby -c` syntax check and includes bottom-up `add_group`, `add_folder` & X-ray pages
    rb_path = Path(str(skp_res["skp_ruby_bridge"]))
    rb_txt = rb_path.read_text(encoding="utf-8")
    assert "model.entities.add_group(kids)" in rb_txt
    assert "add_folder" in rb_txt
    assert "00b_木作内构审查_去柜门" in rb_txt
    ruby_bin = shutil.which("ruby")
    if ruby_bin:
        chk = subprocess.run([ruby_bin, "-c", str(rb_path)], capture_output=True, text=True)
        assert chk.returncode == 0, f"Invalid Ruby syntax in import_to_skp.rb: {chk.stderr}"


def test_blender_beam_clamped_to_ceiling_and_3level_collections(tmp_path: Path) -> None:
    from hd.blender.build_floor import build_floor_via_blender

    blender_bin = find_blender_binary()
    if blender_bin is None:
        pytest.skip("Blender binary not installed")

    state_path = _make_two_room_hierarchy_project(tmp_path)
    base_doc = json.loads((tmp_path / "base" / "base_shell.json").read_text(encoding="utf-8"))
    base_doc["ceiling_height_mm"] = 2900.0
    base_doc["fixed_obstacles"] = [
        {"id": "bm_main", "kind": "beam", "center": [2400.0, 2600.0], "width_mm": 4200.0, "depth_mm": 240.0, "height_mm": 2900.0, "soffit_z_mm": 2500.0, "room_id": "r_liv"}
    ]
    (tmp_path / "base" / "base_shell.json").write_text(json.dumps(base_doc, ensure_ascii=False), encoding="utf-8")

    state_doc = json.loads(state_path.read_text(encoding="utf-8"))
    state_doc["items"].append({
        "id": "tub_01", "name": "主卫浴缸", "category": "sanitary", "room_id": "r_liv",
        "size_mm": [1700.0, 760.0, 580.0], "placement": {"mode": "absolute", "position_mm": [1400.0, 1200.0, 0.0]},
    })
    state_path.write_text(json.dumps(state_doc, ensure_ascii=False), encoding="utf-8")

    blend_out = tmp_path / "beam_and_cols.blend"
    res = build_floor_via_blender(state_path, blend_out, script_only=False)
    assert res["ok"] is True

    probe = """
import json, bpy
from mathutils import Vector
bm = bpy.data.objects["Ceiling_Beam_bm_main"]
zs = [(bm.matrix_world @ Vector(c)).z for c in bm.bound_box]
tub = bpy.data.objects.get("TubRim_tub_01")
mir_on_tub = bpy.data.objects.get("MirCabBack_tub_01")
sofa_col = bpy.data.objects["SofaBase_sofa_main"].users_collection[0].name
print("PROBE_BEAM=" + json.dumps({"z_min": round(min(zs), 3), "z_max": round(max(zs), 3), "has_tub": tub is not None, "mir_on_tub": mir_on_tub is not None, "sofa_col": sofa_col}))
"""
    proc = subprocess.run([blender_bin, "-b", "--python-exit-code", "1", str(blend_out), "--python-expr", probe], capture_output=True, text=True)
    assert proc.returncode == 0, proc.stderr
    info = json.loads(next(ln.split("=", 1)[1] for ln in proc.stdout.splitlines() if ln.startswith("PROBE_BEAM=")))
    assert 2.49 <= info["z_min"] <= 2.52 and info["z_max"] <= 2.905, f"Beam pierced roof: {info}"
    assert info["has_tub"] is True and info["mir_on_tub"] is False
    assert "Item_sofa_main" in info["sofa_col"]


def test_early_floorplan_sculta_clay_from_base_shell_and_variant(tmp_path: Path, monkeypatch, capsys) -> None:
    state_path = _make_two_room_hierarchy_project(tmp_path)
    base_path = tmp_path / "base" / "base_shell.json"

    # Mock sculta CLI binary to verify headless execution of birdseye + per-room cutaway white-models
    fake_sculta = tmp_path / "fake_sculta_floor.sh"
    fake_sculta.write_text(
        '#!/usr/bin/env bash\n'
        'while [[ $# -gt 0 ]]; do\n'
        '  if [[ "$1" == "--out" ]]; then echo -n "glTF_FLOOR" > "$2"; shift 2;\n'
        '  elif [[ "$1" == "--render" ]]; then printf "\\x89PNG\\r\\n\\x1a\\nCLAY" > "$2"; shift 2;\n'
        '  else shift; fi\n'
        'done\n',
        encoding="utf-8",
    )
    fake_sculta.chmod(0o755)
    monkeypatch.setenv("HD_SCULTA_BIN", str(fake_sculta))

    # 1. Stage 0: Build 3D white-model directly from raw `base_shell.json` via `hd clay-build` CLI!
    base_clay_dir = tmp_path / "base_clay_out"
    rc = cli_main(["clay-build", str(base_path), "-o", str(base_clay_dir)])
    assert rc == 0
    cli_out = capsys.readouterr().out.strip()
    assert len(cli_out.splitlines()) < 25
    base_res = json.loads(cli_out)
    assert base_res["ok"] is True
    assert base_res["sculta_executed"] is True

    base_sc_txt = Path(str(base_res["floor_sculta"])).read_text(encoding="utf-8")
    assert base_sc_txt.startswith("# Auto-generated")
    assert "axis=" not in base_sc_txt
    assert 'units("mm")' in base_sc_txt
    assert "Wall_Ext_w_n" in base_sc_txt and "Wall_Int_w_part" in base_sc_txt
    assert "| cut(box(" in base_sc_txt, "Walls with doors/windows must emit Sculta boolean cutouts"
    assert "door_leaf_d_study" in base_sc_txt, "Ajar door leaf must be emitted to check door swing collisions"
    ET.fromstring(Path(str(base_res["dae_path"])).read_text(encoding="utf-8"))

    # 2. Stage 1: Variant layout white-model via `hd render-suite --stage clay --engine sculta` (zero Blender!)
    rs_dir = tmp_path / "suite_sculta_clay"
    rs_res = run_render_suite(state_path, rs_dir, stage="clay", engine="sculta")
    assert rs_res["ok"] is True
    assert rs_res["blender_executed"] is False
    assert rs_res["sculta_executed"] is True
    var_sc_txt = Path(str(rs_res["floor_sculta"])).read_text(encoding="utf-8")
    # Orientation-aware sofa massing (Seat + Back + ArmL/R) & split Carcass/Doors cabinet!
    assert "Sofa_Seat_sofa_main" in var_sc_txt and "Sofa_Back_sofa_main" in var_sc_txt
    assert "Carcass_Body_cab_study" in var_sc_txt and "Door_Low_0_cab_study" in var_sc_txt
    assert set(rs_res["room_sculta_scripts"].keys()) == {"r_liv", "r_std"}  # type: ignore[union-attr]

    # Enforces boundary: PBR stage rejects `--engine sculta` loudly
    with pytest.raises(ValueError, match="white-model stages"):
        run_render_suite(state_path, tmp_path / "bad_pbr", stage="pbr", engine="sculta")

    # 3. Fast SKP white-model export via `export_skp_bridge(..., engine="sculta")` (zero Blender!)
    scene = solve_scene(load_scene(state_path))
    skp_fast = export_skp_bridge(scene, tmp_path / "skp_sculta_fast", engine="sculta")
    assert skp_fast["engine_used"] == "sculta"
    assert skp_fast["full_3d_exported"] is False
    assert Path(str(skp_fast["glb_path"])).read_bytes().startswith(b"glTF")
    hier_fast = json.loads(Path(str(skp_fast["hierarchy_json"])).read_text(encoding="utf-8"))
    fast_subroles = {
        lv["group_path"][3]
        for lv in hier_fast["leaves"].values()
        if len(lv["group_path"]) >= 4 and lv["group_path"][2].startswith("Item_cab_study")
    }
    assert fast_subroles == {"01_Carcass_柜体骨架与台面", "02_Fronts_门板抽面"}


def test_sculta_lroom_notch_beam_hide_appliances_shelves_and_concave_dae(tmp_path: Path) -> None:
    from hd.blender.sculta_floor import compile_floor_clay_parts, emit_floor_sculta_script, filter_room_cutaway_parts
    from hd.exporters.sculta_dae import export_clay_dae_and_hierarchy

    base_dir, var_dir = tmp_path / "base", tmp_path / "variants" / "v_opt"
    base_dir.mkdir(parents=True)
    var_dir.mkdir(parents=True)
    # Concave L-shaped room + overhead beam
    l_poly = [[200.0, 200.0], [4800.0, 200.0], [4800.0, 2200.0], [2600.0, 2200.0], [2600.0, 4400.0], [200.0, 4400.0]]
    base = {
        "schema_version": "1.0", "unit": "mm", "ceiling_height_mm": 2800.0,
        "outer_boundary": [[0.0, 0.0], [5000.0, 0.0], [5000.0, 4600.0], [0.0, 4600.0]],
        "walls": [
            {"id": "w_s", "start": [100.0, 100.0], "end": [4900.0, 100.0], "thickness_mm": 200.0, "load_bearing": True},
            {"id": "w_w", "start": [100.0, 4500.0], "end": [100.0, 100.0], "thickness_mm": 200.0, "load_bearing": True},
        ],
        "fixed_obstacles": [
            {"id": "b_hall", "kind": "beam", "center": [2500.0, 1200.0], "width_mm": 4600.0, "depth_mm": 240.0, "soffit_z_mm": 2450.0, "room_id": "r_l"}
        ],
        "rooms": [{"id": "r_l", "name": "L型客厅", "polygon": l_poly}],
    }
    (base_dir / "base_shell.json").write_text(json.dumps(base, ensure_ascii=False), encoding="utf-8")
    sp = var_dir / "state.json"
    sp.write_text(json.dumps({
        "schema_version": "1.0", "variant_id": "v_opt", "base_shell_path": "../../base/base_shell.json",
        "items": [
            {"id": "bk_open", "name": "开放书架", "category": "cabinet", "symbol": "open_shelf", "room_id": "r_l", "size_mm": [1400.0, 360.0, 2200.0], "lod200": {"front_style": "open_shelf"}, "placement": {"mode": "against_wall", "wall_id": "w_w", "align": "start", "offset_mm": 400.0}},
            {"id": "fr_01", "name": "双开门冰箱", "category": "appliance", "room_id": "r_l", "size_mm": [900.0, 650.0, 1900.0], "placement": {"mode": "against_wall", "wall_id": "w_s", "align": "start", "offset_mm": 400.0}},
            {"id": "wd_01", "name": "洗烘塔", "category": "appliance", "room_id": "r_l", "size_mm": [600.0, 620.0, 1700.0], "placement": {"mode": "against_wall", "wall_id": "w_s", "align": "start", "offset_mm": 1600.0}},
        ],
    }, ensure_ascii=False), encoding="utf-8")

    scene = solve_scene(load_scene(sp))
    parts = compile_floor_clay_parts(scene, include_ceilings=True)

    # 1. Beam becomes Ceiling_Beam_* inset 24mm & tagged under Ceilings, hidden in room cutaway
    beam_p = next(p for p in parts if p.display_name == "Ceiling_Beam_b_hall")
    assert beam_p.size_mm[0] == 4576.0 and beam_p.skp_tag == "01_吊顶系统_Ceilings"
    cut_parts = filter_room_cutaway_parts(scene, parts, "r_l")
    assert not any(p.display_name.startswith("Ceiling_") for p in cut_parts)

    # 2. L-shaped floor emits boolean notch cut in Sculta script
    sc_txt = emit_floor_sculta_script(cut_parts, "L-room test")
    floor_line = next(ln for ln in sc_txt.splitlines() if ln.startswith("floor_r_l = "))
    assert "| cut(box(" in floor_line

    # 3. Open-shelf emits horizontal shelves; fridge emits split L/R doors; washer-dryer emits 2 drums
    names = {p.display_name for p in parts}
    assert "Carcass_Shelf_1_bk_open" in names
    assert {"App_DoorL_fr_01", "App_DoorR_fr_01"}.issubset(names)
    assert {"App_Drum_0_wd_01", "App_Drum_1_wd_01"}.issubset(names)

    # 4. Concave L-room DAE floor cap is triangulated (no 6-gon in vcount)
    dae_p, hier_p = tmp_path / "l.dae", tmp_path / "l_hier.json"
    export_clay_dae_and_hierarchy(scene, dae_p, hier_p, parts=parts, include_ceilings=True)
    root = ET.fromstring(dae_p.read_text(encoding="utf-8"))
    ns = {"c": "http://www.collada.org/2005/11/COLLADASchema"}
    floor_geom = next(g for g in root.findall(".//c:geometry", ns) if "Floor_r_l" in g.attrib["id"])
    vcounts = [int(x) for x in (floor_geom.find(".//c:vcount", ns).text or "").split()]  # type: ignore[union-attr]
    assert max(vcounts) <= 4 and vcounts.count(3) == 8  # 4 top + 4 bottom triangles for 6-vertex L-polygon

    # 5. Multi-notch U/C-shaped room (2 notches on same bbox) MUST NOT cut holes inside the room interior
    from shapely.geometry import Polygon, box as shp_box
    from hd.blender.sculta_floor import _polygon_notch_cuts
    u_poly = [(0.0, 0.0), (4000.0, 0.0), (4000.0, 5000.0), (3000.0, 5000.0), (3000.0, 3500.0), (1500.0, 3500.0), (1500.0, 6000.0), (0.0, 6000.0)]
    u_shape = Polygon(u_poly)
    u_cuts = _polygon_notch_cuts(u_poly, -10.0, 20.0)
    assert len(u_cuts) >= 2
    for (cx, cy, _), (sx, sy, _), _ in u_cuts:
        cut_rect = shp_box(cx - sx / 2.0 + 3.0, cy - sy / 2.0 + 3.0, cx + sx / 2.0 - 3.0, cy + sy / 2.0 - 3.0)
        assert cut_rect.intersection(u_shape).area < 200.0, f"Notch cut intrudes into room interior: {(cx, cy, sx, sy)}"

    # 6. Live Sculta kernel smoke test when real `sculta` / `sculta-3d` binary is installed
    from hd.millwork.sculta_studio import find_sculta_binary
    real_sculta = find_sculta_binary()
    if real_sculta:
        sc_fp = tmp_path / "live_smoke.sculta"
        sc_fp.write_text(sc_txt, encoding="utf-8")
        proc = subprocess.run([real_sculta, "eval", "--strict", "--scene", str(sc_fp)], capture_output=True, text=True)
        assert proc.returncode == 0, f"Live sculta syntax/manifold check failed:\n{proc.stderr}"


def test_workbench_diorama_and_section_stages(tmp_path: Path) -> None:
    state_path = _make_two_room_hierarchy_project(tmp_path)

    # 1. Diorama stage: 4 whole-house cross-sections + 2 isolated rooms * (2 frontal + 2 45-deg diagonal) = 12 views
    dio_res = run_render_suite(state_path, tmp_path / "dio_out", stage="diorama", script_only=True)
    assert dio_res["ok"] is True and dio_res["engine"] == "blender_workbench"
    assert dio_res["view_count"] == 12
    dio_html = Path(str(dio_res["gallery_html"]))
    assert dio_html.is_file() and "cross_01_south_to_north.png" in dio_html.read_text(encoding="utf-8")
    dio_job = json.loads(Path(str(dio_res["job_json"])).read_text(encoding="utf-8"))
    kinds = [v["kind"] for v in dio_job["views"]]
    assert kinds.count("cross") == 4 and kinds.count("box") == 4 and kinds.count("diag") == 4
    assert all(v["clip_start"] > 0.5 for v in dio_job["views"])
    assert all("room_bbox_xy" in v for v in dio_job["views"] if v["kind"] in {"box", "diag"})

    # 2. Section stage: 2 rooms * 4 orthographic N/S/E/W section elevations = 8 views
    sec_res = run_render_suite(state_path, tmp_path / "sec_out", stage="section", script_only=True)
    assert sec_res["ok"] is True and sec_res["view_count"] == 8
    assert Path(str(sec_res["gallery_html"])).is_file()
    sec_job = json.loads(Path(str(sec_res["job_json"])).read_text(encoding="utf-8"))
    assert all(v["cam_type"] == "ORTHO" and v["ortho_scale"] > 2.0 for v in sec_job["views"])

    # 3. In-room full-frame eye-level stage (2 natural human eye-level shots per room with raycast back-wall hiding)
    inr_res = run_render_suite(state_path, tmp_path / "inr_out", stage="inroom", script_only=True)
    assert inr_res["ok"] is True and inr_res["engine"] == "blender_workbench" and inr_res["view_count"] == 4
    inr_job = json.loads(Path(str(inr_res["job_json"])).read_text(encoding="utf-8"))
    assert all(v["kind"] == "inroom" and 18.0 <= v["lens_mm"] <= 24.0 and len(v["room_poly_m"]) >= 3 for v in inr_job["views"])

    # 4. Enforces Sculta vs Workbench boundary loudly
    with pytest.raises(ValueError, match="Blender Workbench"):
        run_render_suite(state_path, tmp_path / "bad_dio", stage="diorama", engine="sculta")
    with pytest.raises(ValueError, match="Blender Workbench"):
        run_render_suite(state_path, tmp_path / "bad_inr", stage="inroom", engine="sculta")




def test_sculta_cutaway_keeps_obstacles_clips_windows_dwarfs_se_and_cuts_polygon_island(tmp_path: Path) -> None:
    from hd.blender.sculta_floor import compile_floor_clay_parts, emit_floor_sculta_script, filter_room_cutaway_parts

    base_dir, var_dir = tmp_path / "base", tmp_path / "variants" / "v_fix"
    base_dir.mkdir(parents=True)
    var_dir.mkdir(parents=True)
    base = {
        "schema_version": "1.0", "unit": "mm", "ceiling_height_mm": 2700.0,
        "outer_boundary": [[0.0, 0.0], [4200.0, 0.0], [4200.0, 9200.0], [0.0, 9200.0]],
        "walls": [
            {"id": "w_s", "start": [100.0, 100.0], "end": [4100.0, 100.0], "thickness_mm": 200.0, "load_bearing": True},
            {"id": "w_e", "start": [4100.0, 100.0], "end": [4100.0, 9100.0], "thickness_mm": 200.0, "load_bearing": True},
            {"id": "w_n", "start": [4100.0, 3100.0], "end": [100.0, 3100.0], "thickness_mm": 200.0, "load_bearing": True},
            {"id": "w_w", "start": [100.0, 3100.0], "end": [100.0, 100.0], "thickness_mm": 200.0, "load_bearing": True},
        ],
        "openings": [
            {"id": "win_n", "kind": "window", "wall_id": "w_n", "offset_mm": 400.0, "width_mm": 3000.0, "height_mm": 1500.0, "sill_mm": 600.0},
            {"id": "win_s", "kind": "window", "wall_id": "w_s", "offset_mm": 600.0, "width_mm": 2000.0, "height_mm": 1500.0, "sill_mm": 600.0},
        ],
        "fixed_obstacles": [
            {"id": "obs_col", "kind": "column", "center": [1500.0, 1500.0], "width_mm": 400.0, "depth_mm": 400.0, "height_mm": 2700.0},
        ],
        "rooms": [{"id": "r_din", "name": "餐厅", "polygon": [[200.0, 200.0], [4000.0, 200.0], [4000.0, 3000.0], [200.0, 3000.0]]}],
    }
    (base_dir / "base_shell.json").write_text(json.dumps(base, ensure_ascii=False), encoding="utf-8")
    # C-shaped island wrapping obs_col ([1300..1700, 1300..1700]) + 4-legged dining chair
    c_poly = [[1200.0, 1200.0], [2200.0, 1200.0], [2200.0, 1800.0], [1200.0, 1800.0], [1200.0, 1700.0], [1700.0, 1700.0], [1700.0, 1300.0], [1200.0, 1300.0]]
    sp = var_dir / "state.json"
    sp.write_text(json.dumps({
        "schema_version": "1.0", "variant_id": "v_fix", "base_shell_path": "../../base/base_shell.json",
        "items": [
            {"id": "isl_wrap", "name": "包柱岛台", "category": "cabinet", "room_id": "r_din", "size_mm": [1000.0, 600.0, 900.0], "polygon_mm": c_poly, "placement": {"mode": "absolute", "position_mm": [1700.0, 1500.0, 0.0]}},
            {"id": "ch_01", "name": "餐椅", "category": "chair", "room_id": "r_din", "size_mm": [460.0, 460.0, 820.0], "placement": {"mode": "absolute", "position_mm": [2800.0, 1500.0, 0.0]}},
        ],
    }, ensure_ascii=False), encoding="utf-8")

    scene = solve_scene(load_scene(sp))
    parts = compile_floor_clay_parts(scene)
    cut_parts = filter_room_cutaway_parts(scene, parts, "r_din")
    cut_names = {p.display_name for p in cut_parts}
    assert "Obs_obs_col" in cut_names, "Room cutaway must retain intersecting room_id=None structural obstacles"
    assert {"Chair_LegBL_ch_01", "Chair_LegFL_ch_01", "Chair_LegBR_ch_01", "Chair_LegFR_ch_01"}.issubset(cut_names)

    sc_txt = emit_floor_sculta_script(
        cut_parts, "Dining cutaway",
        clip_xy_bounds=(0.0, 0.0, 4200.0, 3200.0),
        cutaway_near_se=(200.0, 200.0, 4000.0, 3000.0),
    )
    assert "obs_obs_col = " in sc_txt
    # Near South/East walls dwarfed to 320mm curb & South window hidden; North window clipped via intersect(
    ws_line = next(ln for ln in sc_txt.splitlines() if ln.startswith("Wall_Ext_w_s = "))
    we_line = next(ln for ln in sc_txt.splitlines() if ln.startswith("Wall_Ext_w_e = "))
    assert "320.00)" in ws_line and "320.00)" in we_line
    assert "win_glass_win_s" not in sc_txt
    wn_line = next(ln for ln in sc_txt.splitlines() if ln.startswith("win_glass_win_n = "))
    assert "| intersect(box(" in wn_line
    # C-wrapped polygon island emits notch cutout so column is not buried
    isl_line = next(ln for ln in sc_txt.splitlines() if ln.startswith("Carcass_Poly_isl_wrap = "))
    assert "| cut(box(" in isl_line



