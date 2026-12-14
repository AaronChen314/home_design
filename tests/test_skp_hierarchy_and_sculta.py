"""Tests for 4-level SketchUp Group/TagFolder hierarchy, wall segmentation, and Sculta cabinet breakdown."""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

import pytest

from hd.assets.normalizer import find_blender_binary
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
