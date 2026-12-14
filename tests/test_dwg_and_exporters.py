"""Self-contained tests for CAD conversion, MIF decoding, 1:1 SVG/PNG, fidelity audit, and exporters."""

from __future__ import annotations

import csv
import json
import sys
from pathlib import Path

import ezdxf

from hd.dwg.cad_svg import decode_cad_text
from hd.dwg.converter import blender_install_hint, oda_install_hint
from hd.dwg.parser import parse_dwg_sheet
from hd.dwg.splitter import inspect_dwg
from hd.exporters.to_bom import export_bom
from hd.exporters.to_dwg import STANDARD_LAYERS, export_layered_dxf
from hd.exporters.to_skp import export_skp_bridge
from hd.spatial.solver import load_scene, solve_scene


def _create_multi_sheet_dxf(dxf_out: Path) -> Path:
    doc = ezdxf.new("R2018")
    doc.units = ezdxf.units.MM
    for lname, col in [("A-WALL-BEAR", 7), ("A-WALL-PART", 8), ("A-DOOR", 6), ("G-01", 4), ("A-TEXT", 2), ("A-TITLE", 3)]:
        if lname not in doc.layers:
            doc.layers.add(lname, color=col)
    msp = doc.modelspace()

    for ox, oy, title, with_part in [
        (10000.0, 5000.0, "01_原始户型结构图", True),
        (28000.0, 5000.0, "02_方案V1", True),
        (46000.0, 5000.0, "03_方案V2", False),
    ]:
        msp.add_lwpolyline([(ox, oy), (ox + 12000, oy), (ox + 12000, oy + 10000), (ox, oy + 10000)], close=True, dxfattribs={"layer": "A-WALL-BEAR"})
        msp.add_line((ox + 200, oy + 5400), (ox + 11800, oy + 5400), dxfattribs={"layer": "0"})
        if with_part:
            msp.add_line((ox + 8500, oy + 200), (ox + 8500, oy + 5400), dxfattribs={"layer": "A-WALL-PART"})
        msp.add_arc((ox + 3500, oy + 5460), radius=900, start_angle=0, end_angle=90, dxfattribs={"layer": "A-DOOR"})
        msp.add_lwpolyline([(ox + 600, oy + 9200), (ox + 3400, oy + 9200), (ox + 3400, oy + 9800), (ox + 600, oy + 9800)], close=True, dxfattribs={"layer": "G-01"})
        msp.add_text("客厅", height=240, dxfattribs={"layer": "A-TEXT", "insert": (ox + 2400, oy + 2800)})
        msp.add_text(title, height=380, dxfattribs={"layer": "A-TITLE", "insert": (ox + 400, oy - 900)})

    doc.saveas(str(dxf_out))
    return dxf_out


def _create_export_state(tmp_path: Path) -> Path:
    base_dir = tmp_path / "base"
    var_dir = tmp_path / "variants" / "v_export"
    base_dir.mkdir(parents=True)
    var_dir.mkdir(parents=True)

    base = {
        "schema_version": "1.0",
        "unit": "mm",
        "outer_boundary": [[0.0, 0.0], [11000.0, 0.0], [11000.0, 10000.0], [0.0, 10000.0]],
        "walls": [
            {"id": "w_s", "start": [100.0, 100.0], "end": [10900.0, 100.0], "thickness_mm": 200.0, "load_bearing": True},
            {"id": "w_e", "start": [10900.0, 100.0], "end": [10900.0, 9900.0], "thickness_mm": 200.0, "load_bearing": True},
            {"id": "w_n", "start": [10900.0, 9900.0], "end": [100.0, 9900.0], "thickness_mm": 200.0, "load_bearing": True},
            {"id": "w_w", "start": [100.0, 9900.0], "end": [100.0, 100.0], "thickness_mm": 200.0, "load_bearing": True},
            {"id": "w_demo", "start": [6000.0, 200.0], "end": [6000.0, 9800.0], "thickness_mm": 120.0, "load_bearing": False},
        ],
        "openings": [],
        "fixed_obstacles": [],
        "rooms": [
            {"id": "r1", "name": "客厅", "polygon": [[200.0, 200.0], [5940.0, 200.0], [5940.0, 9800.0], [200.0, 9800.0]]},
            {"id": "r2", "name": "书房", "polygon": [[6060.0, 200.0], [10800.0, 200.0], [10800.0, 9800.0], [6060.0, 9800.0]]},
        ],
    }
    (base_dir / "base_shell.json").write_text(json.dumps(base), encoding="utf-8")

    state = {
        "schema_version": "1.0",
        "variant_id": "v_export",
        "base_shell_path": "../../base/base_shell.json",
        "demolished_wall_ids": ["w_demo"],
        "items": [
            {"id": "sofa_01", "name": "主沙发", "category": "sofa", "room_id": "r1", "size_mm": [2600.0, 950.0, 820.0], "placement": {"mode": "against_wall", "wall_id": "w_w", "align": "center"}},
            {"id": "bookwall_01", "name": "整墙书柜", "category": "cabinet", "room_id": "r2", "size_mm": [3000.0, 400.0, 2400.0], "placement": {"mode": "against_wall", "wall_id": "w_e", "align": "center"}, "lod200": {"door_count": 6, "finish": "walnut"}},
        ],
    }
    state_path = var_dir / "state.json"
    state_path.write_text(json.dumps(state), encoding="utf-8")
    return state_path


def test_inspect_and_parse_multi_sheet_dxf(tmp_path: Path) -> None:
    dxf_path = _create_multi_sheet_dxf(tmp_path / "multi_sheets_sample.dxf")
    insp_res = inspect_dwg(dxf_path, tmp_path / "inspected")
    assert insp_res["ok"] is True
    assert insp_res["converter_used"] == "dxf_direct"
    assert insp_res["sheet_count"] == 3
    index_svg = Path(insp_res["sheets_index_svg"])
    assert index_svg.exists() and "sheet_01" in index_svg.read_text(encoding="utf-8")

    parse_res = parse_dwg_sheet(dxf_path, "sheet_01", tmp_path / "parsed_s1")
    assert parse_res["ok"] is True
    assert parse_res["anchor_raw_mm"] == [10000.0, 5000.0]

    stats_layers = {s["layer"] for s in parse_res["layer_stats"]}
    assert {"0", "A-WALL-BEAR", "A-WALL-PART", "A-DOOR", "G-01", "A-TEXT", "A-TITLE"}.issubset(stats_layers)

    cand = json.loads(Path(parse_res["candidates_json"]).read_text(encoding="utf-8"))
    assert cand["normalized_bounds_mm"][0] == 0.0
    assert any(p["layer"] == "G-01" and p["cabinet_range_300_700"] for p in cand["polylines"])
    assert any(a["door_radius_candidate"] for a in cand["arcs"])
    assert Path(parse_res["preview_1to1_svg"]).exists()
    assert 'data-layer="G-01"' in Path(parse_res["annotated_svg"]).read_text(encoding="utf-8")


def test_mif_decode_invisible_filter_bulge_and_scale_audit(tmp_path: Path) -> None:
    assert decode_cad_text(r"Y\M+5D4AD\M+5CABC\M+5C7BD\M+5CCE5\M+5BDE1\M+5B9B9") == "Y原始墙体结构"
    assert decode_cad_text(r"18\U+33A1") == "18㎡"

    def _build_dxf(out: Path, *, override_dim_text: str | None = None) -> Path:
        doc = ezdxf.new("R2018")
        doc.units = ezdxf.units.MM
        mif_layer = r"Y\M+5D4AD\M+5CABC\M+5C7BD\M+5CCE5"
        doc.layers.add(mif_layer, color=2)
        blk = doc.blocks.new("DYN_WARDROBE")
        blk.add_lwpolyline([(0, 0), (1800, 0), (1800, 600), (0, 600)], close=True)
        # Ghost invisible state extending far beyond visible wardrobe (must be filtered)
        blk.add_lwpolyline([(0, 0), (5000, 0), (5000, 3000), (0, 3000)], close=True, dxfattribs={"invisible": 1})

        msp = doc.modelspace()
        msp.add_lwpolyline([(0, 0), (3500, 0), (3500, 3000, 0, 0, 0.4), (0, 3000)], close=True, dxfattribs={"layer": mif_layer})
        msp.add_blockref("DYN_WARDROBE", (200, 200), dxfattribs={"layer": mif_layer})
        dim = msp.add_linear_dim(base=(0, -500), p1=(0, 0), p2=(3500, 0), text=override_dim_text or "<>")
        dim.render()
        doc.saveas(str(out))
        return out

    # Positive 1:1 case
    dxf_ok = _build_dxf(tmp_path / "ok.dxf")
    res_ok = parse_dwg_sheet(dxf_ok, "sheet_01", tmp_path / "out_ok")
    audit_ok = res_ok["fidelity_audit"]
    assert audit_ok["scale_audit"]["is_1to1_mm"] is True
    assert audit_ok["scale_audit"]["mismatch_count"] == 0
    assert audit_ok["completeness_audit"]["invisible_entities_filtered"] >= 1
    assert audit_ok["completeness_audit"]["fidelity_ok"] is True

    cand = json.loads(Path(res_ok["candidates_json"]).read_text(encoding="utf-8"))
    assert any(s["layer"] == "Y原始墙体" for s in cand["layer_stats"])
    assert any(p["has_bulge"] and len(p["points"]) > 8 for p in cand["polylines"])
    assert cand["inserts"][0]["size_mm"] == [1800.0, 600.0]

    # Negative tampered scale case (3500mm geometry labeled as 7000)
    dxf_bad = _build_dxf(tmp_path / "bad.dxf", override_dim_text="7000")
    res_bad = parse_dwg_sheet(dxf_bad, "sheet_01", tmp_path / "out_bad")
    assert res_bad["fidelity_audit"]["scale_audit"]["mismatch_count"] == 1
    assert res_bad["fidelity_audit"]["scale_audit"]["is_1to1_mm"] is False


def test_cross_platform_install_hints(monkeypatch) -> None:
    for plat, token in [("darwin", "dmg"), ("win32", "msi"), ("linux", "AppImage")]:
        monkeypatch.setattr(sys, "platform", plat)
        assert token in oda_install_hint()
        assert "Blender 4.2" in blender_install_hint()


def test_exporters_dxf_bom_skp(tmp_path: Path) -> None:
    state_path = _create_export_state(tmp_path)
    scene = solve_scene(load_scene(state_path))
    exp_dir = tmp_path / "exports"

    dwg_res = export_layered_dxf(scene, exp_dir)
    dxf_doc = ezdxf.readfile(dwg_res["dxf_path"])
    layer_names = {lay.dxf.name for lay in dxf_doc.layers}
    assert set(STANDARD_LAYERS.keys()).issubset(layer_names)
    demo_ents = [e for e in dxf_doc.modelspace() if e.dxf.layer == "A-WALL-DEMO"]
    assert len(demo_ents) == 1

    bom_res = export_bom(scene, exp_dir)
    bom_data = json.loads(Path(bom_res["bom_json"]).read_text(encoding="utf-8"))
    assert bom_data["total_room_floor_m2"] > 100.0
    with Path(bom_res["bom_csv"]).open("r", encoding="utf-8-sig") as fh:
        rows = list(csv.reader(fh))
    assert len(rows) == 5

    # Pure-Python quad fallback mode (blender-free machines)
    fb_res = export_skp_bridge(scene, tmp_path / "exp_fallback", prefer_blender=False)
    fb_dae = Path(fb_res["dae_path"]).read_text(encoding="utf-8")
    assert "<vcount>4 4 4 4 4 4</vcount>" in fb_dae
    assert fb_res["full_3d_exported"] is False

    # Full 3D Blender COLLADA + GLB + multi-page Ruby script (reusing Blender when available)
    skp_res = export_skp_bridge(scene, exp_dir)
    dae_text = Path(skp_res["dae_path"]).read_text(encoding="utf-8")
    assert "<vcount>4 4 4 4 4 4</vcount>" in dae_text
    assert Path(skp_res["skp_ruby_bridge"]).exists()
    rb_text = Path(skp_res["skp_ruby_bridge"]).read_text(encoding="utf-8")
    assert 'model.pages.add("00_全屋鸟瞰")' in rb_text and 'model.pages.add("客厅")' in rb_text
    if skp_res["full_3d_exported"]:
        import xml.etree.ElementTree as ET

        ET.fromstring(dae_text)
        assert Path(str(skp_res["glb_path"])).stat().st_size > 1000
        assert "<library_effects>" in dae_text and "<library_materials>" in dae_text
        assert 'name="Item_sofa_01"' in dae_text and 'name="Item_bookwall_01"' in dae_text
        assert 'name="Floors"' in dae_text and 'name="Structure"' in dae_text and 'name="Ceilings"' in dae_text
        assert 'name="01_吊顶系统_Ceilings"' in dae_text and 'name="04_定制木作_Custom_Millwork"' in dae_text
        assert 'name="05_活动家具_Loose_Furniture"' in dae_text
        assert "01_吊顶系统_Ceilings" in rb_text and "new_top[0].explode" in rb_text


def test_circle_extraction_and_furniture_hints_dedup_labels(tmp_path: Path) -> None:
    doc = ezdxf.new("R2018")
    doc.units = ezdxf.units.MM
    for lname in ("H活动家具", "G固定家具", "B标注", "Y原始墙体"):
        doc.layers.add(lname)
    msp = doc.modelspace()

    # Outer & inner double-line bookcase frame (2147x450 vs 2107x410 -> inner must be deduplicated)
    msp.add_lwpolyline([(0, 0), (2147, 0), (2147, 450), (0, 450)], close=True, dxfattribs={"layer": "G固定家具"})
    msp.add_lwpolyline([(20, 20), (2127, 20), (2127, 430), (20, 430)], close=True, dxfattribs={"layer": "G固定家具"})
    # Round tea table (diameter 1100mm)
    msp.add_circle((4000, 1500), radius=550.0, dxfattribs={"layer": "H活动家具"})
    # Wall rectangle on skipped wall layer (must NOT enter furniture_hints)
    msp.add_lwpolyline([(0, 3000), (5000, 3000), (5000, 3240), (0, 3240)], close=True, dxfattribs={"layer": "Y原始墙体"})
    # Nearby MTEXT labels
    msp.add_mtext("书柜", dxfattribs={"layer": "B标注", "insert": (1000, 220)})
    msp.add_mtext("茶桌", dxfattribs={"layer": "B标注", "insert": (4000, 1500)})

    dxf_path = tmp_path / "furn_hints.dxf"
    doc.saveas(str(dxf_path))
    res = parse_dwg_sheet(dxf_path, "sheet_01", tmp_path / "out")
    cand = json.loads(Path(res["candidates_json"]).read_text(encoding="utf-8"))

    assert len(cand["circles"]) == 1
    assert cand["circles"][0]["diameter_mm"] == 1100.0
    hints = cand["furniture_hints"]
    assert len(hints) == 2
    cab_hint = next(h for h in hints if h["layer"] == "G固定家具")
    assert cab_hint["size_mm"] == [2147.0, 450.0]
    assert "书柜" in cab_hint["nearby_labels"]
    circle_hint = next(h for h in hints if h["shape"] == "circle")
    assert circle_hint["size_mm"] == [1100.0, 1100.0]
    assert "茶桌" in circle_hint["nearby_labels"]


def test_open_polyline_curtain_and_small_insert_extraction(tmp_path: Path) -> None:
    from hd.dwg.furn_extract import extract_furniture_hints

    inserts = [
        {"id": "ins_curt", "layer": "F-窗帘", "bbox_mm": [100.0, 200.0, 158.0, 1012.0], "size_mm": [58.0, 812.0], "rot_deg": 0.0},
        {"id": "ins_head", "layer": "G-洁具", "bbox_mm": [1000.0, 500.0, 1376.0, 749.0], "size_mm": [376.0, 249.0], "rot_deg": 0.0},
        {"id": "ins_tiny", "layer": "G-洁具", "bbox_mm": [0.0, 0.0, 30.0, 30.0], "size_mm": [30.0, 30.0], "rot_deg": 0.0},
    ]
    polylines = [
        # Zero-height horizontal open polyline (length 2200mm) MUST survive dedup and get >=40mm min dimension
        {"id": "pl_open_h", "layer": "G固定家具", "closed": False, "points": [[2000.0, 4000.0], [4200.0, 4000.0]]},
        # Short open polyline < 450mm MUST be filtered out
        {"id": "pl_short", "layer": "G固定家具", "closed": False, "points": [[0.0, 0.0], [300.0, 0.0]]},
    ]
    lines = [
        {"id": "ln_feat", "layer": "G固定家具", "start": [22712.9, 18789.2], "end": [26672.9, 18789.2]},
        {"id": "ln_short", "layer": "G固定家具", "start": [0.0, 0.0], "end": [200.0, 0.0]},
    ]
    hints = extract_furniture_hints(inserts, polylines, [], [], lines=lines)
    by_ref = {h["source_ref"]: h for h in hints}
    assert "ins_curt" in by_ref and by_ref["ins_curt"]["size_mm"] == [58.0, 812.0]
    assert "ins_head" in by_ref
    assert "ins_tiny" not in by_ref
    assert "pl_open_h" in by_ref
    assert by_ref["pl_open_h"]["shape"] == "open_line"
    assert by_ref["pl_open_h"]["size_mm"] == [2200.0, 40.0]
    assert "pl_short" not in by_ref
    assert "ln_feat" in by_ref and by_ref["ln_feat"]["shape"] == "open_line"
    assert by_ref["ln_feat"]["size_mm"] == [3960.0, 40.0]
    assert "ln_short" not in by_ref

    doc = ezdxf.new("R2018")
    doc.units = ezdxf.units.MM
    doc.layers.add("G固定家具")
    doc.modelspace().add_line((500.0, 1000.0), (4460.0, 1000.0), dxfattribs={"layer": "G固定家具"})
    dxf_path = tmp_path / "open_line_dxf.dxf"
    doc.saveas(str(dxf_path))
    parsed = parse_dwg_sheet(dxf_path, "sheet_01", tmp_path / "out_ln")
    cand = json.loads(Path(parsed["candidates_json"]).read_text(encoding="utf-8"))
    assert any(h["shape"] == "open_line" and h["size_mm"] == [3960.0, 40.0] for h in cand["furniture_hints"])


def test_elevation_map_and_cli(tmp_path: Path, capsys) -> None:
    from hd.cli import main as cli_main
    from hd.dwg.elevation_svg import render_elevation_map

    base_path = tmp_path / "base_shell.json"
    base_path.write_text(json.dumps({
        "schema_version": "1.0", "unit": "mm", "project_name": "ElevationDemo", "ceiling_height_mm": 2850.0,
        "outer_boundary": [[0.0, 0.0], [6000.0, 0.0], [6000.0, 5000.0], [0.0, 5000.0]],
        "walls": [
            {"id": "w_s", "start": [100.0, 100.0], "end": [5900.0, 100.0], "thickness_mm": 200.0, "load_bearing": True},
            {"id": "w_e", "start": [5900.0, 100.0], "end": [5900.0, 4900.0], "thickness_mm": 200.0, "load_bearing": True},
            {"id": "w_n", "start": [5900.0, 4900.0], "end": [100.0, 4900.0], "thickness_mm": 200.0, "load_bearing": True},
            {"id": "w_w", "start": [100.0, 4900.0], "end": [100.0, 100.0], "thickness_mm": 200.0, "load_bearing": True},
        ],
        "openings": [
            # Connected L-corner windows sharing sill=500, height=1500 -> clustered into ONE W01
            {"id": "win_e", "kind": "window", "wall_id": "w_e", "offset_mm": 2800.0, "width_mm": 2000.0, "height_mm": 1500.0, "sill_mm": 500.0},
            {"id": "win_n", "kind": "window", "wall_id": "w_n", "offset_mm": 0.0, "width_mm": 2200.0, "height_mm": 1500.0, "sill_mm": 500.0},
            {"id": "sd_s", "kind": "sliding_door", "wall_id": "w_s", "offset_mm": 1000.0, "width_mm": 2400.0, "height_mm": 2150.0, "sill_mm": 0.0},
            {"id": "d_main", "kind": "door", "wall_id": "w_w", "offset_mm": 1000.0, "width_mm": 1200.0, "height_mm": 2200.0, "sill_mm": 0.0, "swing": "in_left"},
        ],
        "rooms": [{"id": "r1", "name": "客厅", "polygon": [[200.0, 200.0], [5800.0, 200.0], [5800.0, 4800.0], [200.0, 4800.0]]}],
    }), encoding="utf-8")

    res = render_elevation_map(base_path, tmp_path / "elev_direct")
    assert res["ceiling_height_mm"] == 2850
    assert res["window_group_count"] == 3
    ids = {g["id"] for g in res["window_groups"]}
    assert ids == {"W01", "SD01", "D01"}
    svg_txt = Path(str(res["svg_path"])).read_text(encoding="utf-8")
    assert "Ceiling = 2850 mm" in svg_txt and "W01: 离地 500 / 窗高 1500 / 顶 +2000mm" in svg_txt

    rc = cli_main(["elevation-map", str(base_path), "-o", str(tmp_path / "elev_cli")])
    assert rc == 0
    out_txt = capsys.readouterr().out.strip()
    assert len(out_txt.splitlines()) < 25
    assert json.loads(out_txt)["window_group_count"] == 3


def test_sketchup_detect_and_auto_launch(tmp_path: Path, monkeypatch) -> None:
    import hd.exporters.to_skp as skp_mod

    state_path = _create_export_state(tmp_path)
    scene = solve_scene(load_scene(state_path))
    exp_dir = tmp_path / "skp_launch"

    spawned_cmds: list[list[str]] = []
    orig_find = skp_mod.find_sketchup_binary
    monkeypatch.setattr(skp_mod.subprocess, "Popen", lambda cmd, **kw: spawned_cmds.append(list(cmd)))

    # 1) No SketchUp installed -> open_skp=True succeeds gracefully without launching
    monkeypatch.setattr(skp_mod, "find_sketchup_binary", lambda: None)
    res_none = export_skp_bridge(scene, exp_dir, prefer_blender=False, open_skp=True)
    assert res_none["sketchup_bin"] is None
    assert res_none["sketchup_launched"] is False
    assert spawned_cmds == []
    rb_text = Path(str(res_none["skp_ruby_bridge"])).read_text(encoding="utf-8")
    assert "UI.start_timer" in rb_text and "hd_run_import" in rb_text

    # 2) HD_SKETCHUP_BIN env detection + macOS .app bundle -RubyStartup vs open_skp launch modes
    monkeypatch.setattr(skp_mod, "find_sketchup_binary", orig_find)
    fake_app_bin = tmp_path / "SketchUp 2025" / "SketchUp.app" / "Contents" / "MacOS" / "SketchUp"
    fake_app_bin.parent.mkdir(parents=True, exist_ok=True)
    fake_app_bin.write_text("", encoding="utf-8")
    monkeypatch.setenv("HD_SKETCHUP_BIN", str(fake_app_bin))
    monkeypatch.setattr(skp_mod.sys, "platform", "darwin")

    res_rb = export_skp_bridge(scene, exp_dir, prefer_blender=False, open_skp=True)
    assert res_rb["sketchup_bin"] == str(fake_app_bin.resolve())
    assert res_rb["sketchup_launched"] is True
    assert res_rb["sketchup_launch_mode"] == "ruby_startup"
    assert "-RubyStartup" in spawned_cmds[-1] and spawned_cmds[-1][0] == "open"

    # Touch target .skp with newer mtime -> switches to direct open_skp mode
    Path(str(res_rb["target_skp_path"])).write_bytes(b"SKP_MOCK")
    res_direct = export_skp_bridge(scene, exp_dir, prefer_blender=False, open_skp=True)
    assert res_direct["sketchup_launch_mode"] == "open_skp"
    assert spawned_cmds[-1][-1].endswith("_model.skp") and "-RubyStartup" not in spawned_cmds[-1]
