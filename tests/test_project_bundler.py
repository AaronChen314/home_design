"""Unit tests for standalone millwork CNC default gate, generic project bundler, and broken-link verifier."""

from __future__ import annotations

import json
import os
from pathlib import Path

import pytest

from hd.exporters.to_bundle import export_project_bundle, verify_bundle_integrity
from hd.millwork.pipeline import run_millwork_studio

_TINY_PNG = (
    b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01"
    b"\x08\x02\x00\x00\x00\x90wS\xde\x00\x00\x00\x0cIDATx\x9cc\xf8\xcf\xc0"
    b"\x00\x00\x03\x01\x01\x00\xc9\xfe\x92\xef\x00\x00\x00\x00IEND\xaeB`\x82"
)


def _create_synthetic_multi_room_project(root: Path) -> Path:
    base_dir = root / "base"
    var_dir = root / "variants" / "v1_demo"
    base_dir.mkdir(parents=True)
    var_dir.mkdir(parents=True)

    base_shell = {
        "schema_version": "1.0",
        "unit": "mm",
        "project_name": "synthetic_haven",
        "ceiling_height_mm": 2800.0,
        "outer_boundary": [[0, 0], [9000, 0], [9000, 4500], [0, 4500]],
        "walls": [
            {"id": "w_s", "start": [0, 0], "end": [9000, 0], "thickness_mm": 200, "load_bearing": True, "room_ids": ["r_living", "r_kitchen"]},
            {"id": "w_e", "start": [9000, 0], "end": [9000, 4500], "thickness_mm": 200, "load_bearing": True, "room_ids": ["r_kitchen"]},
            {"id": "w_n", "start": [9000, 4500], "end": [0, 4500], "thickness_mm": 200, "load_bearing": True, "room_ids": ["r_living", "r_kitchen"]},
            {"id": "w_w", "start": [0, 4500], "end": [0, 0], "thickness_mm": 200, "load_bearing": True, "room_ids": ["r_living"]},
            {"id": "w_mid", "start": [5000, 0], "end": [5000, 4500], "thickness_mm": 120, "load_bearing": False, "room_ids": ["r_living", "r_kitchen"]},
        ],
        "openings": [
            {"id": "win_liv", "kind": "window", "wall_id": "w_n", "offset_mm": 5200, "width_mm": 2200, "height_mm": 1500, "sill_mm": 600},
            {"id": "door_mid", "kind": "door", "wall_id": "w_mid", "offset_mm": 1800, "width_mm": 900, "height_mm": 2200, "sill_mm": 0, "swing": "in_left"},
        ],
        "fixed_obstacles": [],
        "rooms": [
            {"id": "r_living", "name": "客厅", "polygon": [[100, 100], [4940, 100], [4940, 4400], [100, 4400]]},
            {"id": "r_kitchen", "name": "西厨餐厅", "polygon": [[5060, 100], [8900, 100], [8900, 4400], [5060, 4400]]},
        ],
    }
    (base_dir / "base_shell.json").write_text(json.dumps(base_shell, ensure_ascii=False, indent=2), encoding="utf-8")
    (base_dir / "elevation_markers.svg").write_text('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 100"><rect width="100" height="100" fill="#fff"/></svg>', encoding="utf-8")

    state = {
        "schema_version": "1.0",
        "variant_id": "v1_demo",
        "base_shell_path": "../../base/base_shell.json",
        "style": {"palette_name": "old_money_emerald"},
        "items": [
            {
                "id": "cab_bookcase",
                "name": "客厅圆弧书柜",
                "category": "cabinet",
                "room_id": "r_living",
                "size_mm": [2200, 400, 2600],
                "placement": {"mode": "against_wall", "wall_id": "w_w", "align": "center"},
                "lod200": {"door_count": 4, "front_style": "curio_grid", "align_top": "soffit"},
            },
            {
                "id": "sofa_main",
                "name": "亚麻三人沙发",
                "category": "sofa",
                "room_id": "r_living",
                "size_mm": [2400, 950, 820],
                "placement": {"mode": "center"},
            },
            {
                "id": "cab_pantry",
                "name": "西厨水吧高柜",
                "category": "cabinet",
                "room_id": "r_kitchen",
                "size_mm": [1800, 600, 2600],
                "placement": {"mode": "against_wall", "wall_id": "w_e", "align": "center"},
                "lod200": {
                    "door_count": 3,
                    "align_top": "soffit",
                    "bays": [
                        {"kind": "base_doors", "height_mm": 860},
                        {"kind": "open_niche", "height_mm": 560, "backlit": True},
                        {"kind": "upper_doors", "depth_mm": 350},
                    ],
                },
            },
        ],
    }
    state_path = var_dir / "state.json"
    state_path.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")
    return state_path


def test_millwork_studio_default_gate_vs_experimental_cnc_panels(tmp_path: Path) -> None:
    default_dir = tmp_path / "mw_default"
    res_def = run_millwork_studio(default_dir, unit_filter="01_", script_only=True)
    assert res_def["ok"] is True
    assert res_def["experimental_cnc_panels"] is False
    assert res_def["panel_summary"] == []

    uid = str(res_def["units"][0])  # type: ignore[index]
    unit_def_dir = default_dir / uid
    assert (unit_def_dir / "unit_spec.json").is_file()
    assert (unit_def_dir / f"{uid}_板件开料与五金拆单表.csv").is_file()
    assert (unit_def_dir / f"{uid}_四合一木作深化施工图.svg").is_file()
    assert (unit_def_dir / f"{uid}_四合一木作深化施工图.dxf").is_file()
    assert (unit_def_dir / "import_cabinet_skp.rb").is_file()

    assert list(unit_def_dir.glob("*_01_分件加工*")) == []
    assert list(unit_def_dir.glob("*_02_标准大板*")) == []
    assert not (unit_def_dir / f"{uid}_panel_package.json").exists()
    assert not (unit_def_dir / f"{uid}_板件加工与排版套料CNC.dxf").exists()

    html_def = (default_dir / "客厅木作独立深化工作台.html").read_text(encoding="utf-8")
    assert "04｜四合一整柜深化总装大样图" in html_def
    assert "_01_分件加工" not in html_def
    assert "_02_标准大板" not in html_def

    exp_dir = tmp_path / "mw_cnc"
    res_exp = run_millwork_studio(exp_dir, unit_filter="01_", script_only=True, experimental_cnc_panels=True)
    assert res_exp["ok"] is True
    assert res_exp["experimental_cnc_panels"] is True
    assert len(res_exp["panel_summary"]) == 1  # type: ignore[arg-type]

    unit_exp_dir = exp_dir / uid
    assert len(list(unit_exp_dir.glob("*_01_分件加工孔槽大样图.svg"))) == 1
    assert len(list(unit_exp_dir.glob("*_02_标准大板开料套料排版图.svg"))) == 1
    assert (unit_exp_dir / f"{uid}_panel_package.json").is_file()
    assert (unit_exp_dir / f"{uid}_板件加工与排版套料CNC.dxf").is_file()

    html_exp = (exp_dir / "客厅木作独立深化工作台.html").read_text(encoding="utf-8")
    assert "_01_分件加工孔槽大样图.png" in html_exp
    assert "_02_标准大板开料套料排版图.png" in html_exp


def test_export_project_bundle_and_link_verifier(tmp_path: Path) -> None:
    state_path = _create_synthetic_multi_room_project(tmp_path)
    var_dir = state_path.parent

    # Populate mock renders across renders_pbr, renders_clay, renders_cutaway, and overlay/
    pbr_dir = var_dir / "renders_pbr"
    clay_dir = var_dir / "renders_clay_eyelevel"
    cut_dir = var_dir / "renders_cutaway"
    ovl_dir = var_dir / "overlay"
    for d in (pbr_dir, clay_dir, cut_dir, ovl_dir):
        d.mkdir(parents=True)

    (pbr_dir / "pbr_00_birdseye.png").write_bytes(_TINY_PNG)
    (pbr_dir / "pbr_01_r_living.png").write_bytes(_TINY_PNG)
    (pbr_dir / "pbr_02_西厨餐厅.png").write_bytes(_TINY_PNG)
    (clay_dir / "clay_01_r_living.png").write_bytes(_TINY_PNG)
    (cut_dir / "cutaway_iso_01.png").write_bytes(_TINY_PNG)
    (ovl_dir / "base_overlay.png").write_bytes(_TINY_PNG)

    # Populate mock 3D exports + textures + non-portable absolute Ruby script
    exp_dir = var_dir / "exports"
    tex_dir = exp_dir / "textures"
    tex_dir.mkdir(parents=True)
    (exp_dir / "v1_demo_model.dae").write_text("<COLLADA/>", encoding="utf-8")
    (exp_dir / "v1_demo_model.glb").write_bytes(b"glTFMockBinary")
    (exp_dir / "scene.blend").write_bytes(b"BLENDER-v400")
    (tex_dir / "smoked_walnut.png").write_bytes(_TINY_PNG)
    (exp_dir / "import_to_skp.rb").write_text(
        'hd_run_import = lambda do\n'
        '  model = Sketchup.active_model\n'
        '  dae_file = "/Users/hardcoded/abs/path/v1_demo_model.dae"\n'
        '  model.import(dae_file, false)\n'
        '  model.save("/Users/hardcoded/abs/path/v1_demo_model.skp")\n'
        'end\n',
        encoding="utf-8",
    )

    res = export_project_bundle(state_path)
    assert res["ok"] is True
    assert res["project_name"] == "synthetic_haven"
    assert res["variant_id"] == "v1_demo"
    assert res["room_count"] == 2
    assert res["render_count"] == 5

    bundle_dir = Path(str(res["bundle_dir"]))
    assert bundle_dir == (var_dir / "bundle").resolve()

    # Organized deliverable directories & auto-generated CAD/elevations/BOM
    assert (bundle_dir / "01_空间渲染与白模" / "renders_pbr" / "pbr_01_r_living.png").is_file()
    assert (bundle_dir / "01_空间渲染与白模" / "renders_clay_eyelevel" / "clay_01_r_living.png").is_file()
    assert (bundle_dir / "01_空间渲染与白模" / "renders_cutaway" / "cutaway_iso_01.png").is_file()
    assert (bundle_dir / "02_CAD平面与叠图校验" / "01_全屋2D平面布置图.svg").is_file()
    assert (bundle_dir / "02_CAD平面与叠图校验" / "base_overlay.png").is_file()
    assert (bundle_dir / "02_CAD平面与叠图校验" / "v1_demo_plan.dxf").is_file()
    assert (bundle_dir / "02_CAD平面与叠图校验" / "v1_demo_5sheets.dxf").is_file()
    assert (bundle_dir / "03_全屋定制立面展开图" / "all_millwork_elevations.svg").is_file()
    assert (bundle_dir / "03_全屋定制立面展开图" / "r_living_elevations.svg").is_file()
    assert (bundle_dir / "03_全屋定制立面展开图" / "r_kitchen_elevations.svg").is_file()
    assert (bundle_dir / "04_3D模型与SketchUp导入" / "v1_demo_model.dae").is_file()
    assert (bundle_dir / "04_3D模型与SketchUp导入" / "v1_demo_model.glb").is_file()
    assert (bundle_dir / "04_3D模型与SketchUp导入" / "scene.blend").is_file()
    assert (bundle_dir / "04_3D模型与SketchUp导入" / "textures" / "smoked_walnut.png").is_file()
    assert (bundle_dir / "05_面积与报价清单BOM" / "bom.csv").is_file()
    assert (bundle_dir / "05_面积与报价清单BOM" / "bom.json").is_file()
    assert (bundle_dir / "05_面积与报价清单BOM" / "bom_quotation.csv").is_file()

    # Portable Ruby bridge & executable macOS SketchUp launcher
    rb_bundle = bundle_dir / "04_3D模型与SketchUp导入" / "import_to_skp.rb"
    rb_text = rb_bundle.read_text(encoding="utf-8")
    assert 'File.expand_path("v1_demo_model.dae", __dir__)' in rb_text
    assert 'File.expand_path("v1_demo_model.skp", __dir__)' in rb_text
    assert "/Users/hardcoded/abs/path" not in rb_text

    cmd_bundle = bundle_dir / "04_3D模型与SketchUp导入" / "一键用SketchUp打开.command"
    assert cmd_bundle.is_file()
    assert cmd_bundle.read_text(encoding="utf-8").startswith("#!/bin/zsh")
    assert os.access(cmd_bundle, os.X_OK)

    # Portfolio HTML & Markdown overview + 0 broken links
    html_file = bundle_dir / "全屋成果交互画册.html"
    md_file = bundle_dir / "交付成果总览.md"
    assert html_file.is_file()
    assert md_file.is_file()
    html_txt = html_file.read_text(encoding="utf-8")
    md_txt = md_file.read_text(encoding="utf-8")
    assert "客厅" in html_txt and "西厨餐厅" in html_txt
    assert "客厅" in md_txt and "西厨餐厅" in md_txt

    check = verify_bundle_integrity(bundle_dir)
    assert check["ok"] is True
    assert check["broken_links"] == []
    assert int(check["checked_refs"]) >= 15  # type: ignore[arg-type]

    # Inject broken & 0-byte links (plus ignorable external/hash links) and verify detection
    empty_asset = bundle_dir / "05_面积与报价清单BOM" / "zero_bytes.csv"
    empty_asset.write_bytes(b"")
    md_file.write_text(
        md_txt
        + "\n- [External](https://example.com/spec.pdf) | [Anchor](#top)\n"
        + "- ![Missing](./01_空间渲染与白模/ghost_missing.png)\n"
        + "- [EmptyFile](./05_面积与报价清单BOM/zero_bytes.csv)\n",
        encoding="utf-8",
    )

    broken_res = verify_bundle_integrity(bundle_dir, strict=False)
    assert broken_res["ok"] is False
    reasons = {b["ref"]: b["reason"] for b in broken_res["broken_links"]}  # type: ignore[union-attr]
    assert reasons["./01_空间渲染与白模/ghost_missing.png"] == "missing"
    assert reasons["./05_面积与报价清单BOM/zero_bytes.csv"] == "empty_file"

    with pytest.raises(RuntimeError, match="Bundle integrity check failed"):
        verify_bundle_integrity(bundle_dir, strict=True)


def test_export_project_bundle_fresh_unexported_variant_custom_out_dir(tmp_path: Path) -> None:
    state_path = _create_synthetic_multi_room_project(tmp_path)
    custom_bundle = tmp_path / "交付汇总包"

    res = export_project_bundle(state_path, bundle_dir=custom_bundle)
    assert res["ok"] is True
    assert Path(str(res["bundle_dir"])) == custom_bundle.resolve()
    assert res["render_count"] == 0
    assert (custom_bundle / "全屋成果交互画册.html").is_file()
    assert (custom_bundle / "交付成果总览.md").is_file()
    assert (custom_bundle / "04_3D模型与SketchUp导入" / "v1_demo_model.dae").is_file()

    rb_txt = (custom_bundle / "04_3D模型与SketchUp导入" / "import_to_skp.rb").read_text(encoding="utf-8")
    assert 'File.expand_path("v1_demo_model.dae", __dir__)' in rb_txt
    assert 'File.expand_path("v1_demo_model.skp", __dir__)' in rb_txt

    integrity = verify_bundle_integrity(custom_bundle, strict=True)
    assert integrity["ok"] is True
    assert integrity["broken_links"] == []
