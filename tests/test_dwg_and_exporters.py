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

    skp_res = export_skp_bridge(scene, exp_dir)
    dae_text = Path(skp_res["dae_path"]).read_text(encoding="utf-8")
    assert "<vcount>4 4 4 4 4 4</vcount>" in dae_text
    assert Path(skp_res["skp_ruby_bridge"]).exists()
