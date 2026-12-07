"""Tests for 5-sheet CAD construction package, 6-layer SketchUp bridge, quotation BOM, and CAD beam/elevation hints."""

from __future__ import annotations

import csv
import json
from pathlib import Path

import ezdxf

from hd.dwg.beam_elev_hints import extract_elevation_and_beam_hints
from hd.dwg.parser import parse_dwg_sheet
from hd.exporters.dwg_sheets import SHEET_TITLES
from hd.exporters.to_bom import export_bom
from hd.exporters.to_dwg import STANDARD_LAYERS, export_layered_dxf
from hd.exporters.to_skp import DESIGNER_SKP_LAYERS, export_skp_bridge
from hd.spatial.solver import load_scene, solve_scene


def _build_rich_variant_state(tmp_path: Path) -> Path:
    base_dir = tmp_path / "base"
    var_dir = tmp_path / "variants" / "v_full"
    base_dir.mkdir(parents=True)
    var_dir.mkdir(parents=True)

    base = {
        "schema_version": "1.0",
        "unit": "mm",
        "project_name": "DesignerPkgDemo",
        "ceiling_height_mm": 2800.0,
        "outer_boundary": [[0.0, 0.0], [12000.0, 0.0], [12000.0, 9000.0], [0.0, 9000.0]],
        "walls": [
            {"id": "w_s", "start": [100.0, 100.0], "end": [11900.0, 100.0], "thickness_mm": 200.0, "load_bearing": True},
            {"id": "w_e", "start": [11900.0, 100.0], "end": [11900.0, 8900.0], "thickness_mm": 200.0, "load_bearing": True},
            {"id": "w_n", "start": [11900.0, 8900.0], "end": [100.0, 8900.0], "thickness_mm": 200.0, "load_bearing": True},
            {"id": "w_w", "start": [100.0, 8900.0], "end": [100.0, 100.0], "thickness_mm": 200.0, "load_bearing": True},
            {"id": "w_mid", "start": [6500.0, 200.0], "end": [6500.0, 8800.0], "thickness_mm": 160.0, "load_bearing": True},
            {"id": "w_wet_h", "start": [6580.0, 4800.0], "end": [11800.0, 4800.0], "thickness_mm": 120.0, "load_bearing": False},
            {"id": "w_demo_old", "start": [3200.0, 200.0], "end": [3200.0, 3200.0], "thickness_mm": 120.0, "load_bearing": False},
        ],
        "openings": [
            {"id": "win_s", "kind": "window", "wall_id": "w_s", "offset_mm": 1200.0, "width_mm": 2800.0, "height_mm": 2100.0, "sill_mm": 300.0},
            {"id": "d_bed", "kind": "door", "wall_id": "w_mid", "offset_mm": 1200.0, "width_mm": 900.0, "height_mm": 2200.0, "sill_mm": 0.0, "swing": "in_left"},
            {"id": "sd_kit", "kind": "sliding_door", "wall_id": "w_mid", "offset_mm": 5600.0, "width_mm": 1600.0, "height_mm": 2200.0, "sill_mm": 0.0},
            {"id": "d_bath", "kind": "door", "wall_id": "w_wet_h", "offset_mm": 3600.0, "width_mm": 800.0, "height_mm": 2150.0, "sill_mm": 0.0, "swing": "in_right"},
        ],
        "fixed_obstacles": [
            {"id": "col_01", "kind": "column", "center": [6500.0, 8600.0], "width_mm": 400.0, "depth_mm": 400.0, "height_mm": 2800.0},
            {"id": "pipe_01", "kind": "pipe", "center": [11600.0, 8600.0], "width_mm": 300.0, "depth_mm": 300.0, "height_mm": 2800.0},
            {"id": "beam_01", "kind": "beam", "center": [3300.0, 4500.0], "width_mm": 6200.0, "depth_mm": 240.0, "height_mm": 2800.0, "soffit_z_mm": 2420.0},
        ],
        "rooms": [
            {"id": "r_living", "name": "客餐厅", "polygon": [[200.0, 200.0], [6420.0, 200.0], [6420.0, 8800.0], [200.0, 8800.0]]},
            {"id": "r_master", "name": "主卧", "polygon": [[6580.0, 200.0], [11800.0, 200.0], [11800.0, 4740.0], [6580.0, 4740.0]]},
            {"id": "r_kit", "name": "厨房", "polygon": [[6580.0, 4860.0], [9500.0, 4860.0], [9500.0, 8800.0], [6580.0, 8800.0]]},
            {"id": "r_bath", "name": "主卫", "polygon": [[9620.0, 4860.0], [11800.0, 4860.0], [11800.0, 8800.0], [9620.0, 8800.0]]},
        ],
    }
    (base_dir / "base_shell.json").write_text(json.dumps(base), encoding="utf-8")

    state = {
        "schema_version": "1.0",
        "variant_id": "v_full",
        "base_shell_path": "../../base/base_shell.json",
        "demolished_wall_ids": ["w_demo_old"],
        "new_walls": [
            {"id": "w_new_wet", "start": [9560.0, 4860.0], "end": [9560.0, 8800.0], "thickness_mm": 120.0, "load_bearing": False},
        ],
        "items": [
            {"id": "sofa_main", "name": "三人主沙发", "category": "sofa", "room_id": "r_living", "size_mm": [2800.0, 980.0, 820.0], "placement": {"mode": "against_wall", "wall_id": "w_w", "align": "center"}},
            {"id": "desk_living", "name": "客厅茶几", "category": "table", "room_id": "r_living", "size_mm": [1300.0, 700.0, 380.0], "placement": {"mode": "center"}},
            {"id": "sideboard_01", "name": "岩板餐边柜", "category": "cabinet", "room_id": "r_living", "size_mm": [2000.0, 450.0, 950.0], "placement": {"mode": "against_wall", "wall_id": "w_n", "align": "center"}, "lod200": {"door_count": 4, "finish": "ChampagneLacquer"}},
            {"id": "book_shallow", "name": "薄款展示柜", "category": "cabinet", "room_id": "r_living", "size_mm": [1500.0, 350.0, 2400.0], "placement": {"mode": "against_wall", "wall_id": "w_w", "align": "end", "offset_mm": -300.0}},
            {"id": "ward_master", "name": "主卧到顶衣柜", "category": "wardrobe", "room_id": "r_master", "size_mm": [2400.0, 600.0, 2480.0], "placement": {"mode": "against_wall", "wall_id": "w_e", "align": "center"}, "lod200": {"door_count": 5, "finish": "ChampagneLacquer"}},
            {"id": "bed_master", "name": "主卧双人床", "category": "bed", "room_id": "r_master", "size_mm": [1800.0, 2100.0, 1050.0], "placement": {"mode": "against_wall", "wall_id": "w_s", "align": "center"}},
            {"id": "sink_cab", "name": "水槽地柜", "category": "cabinet", "symbol": "sink_cabinet", "room_id": "r_kit", "size_mm": [1600.0, 600.0, 850.0], "placement": {"mode": "against_wall", "wall_id": "w_n", "align": "start", "offset_mm": 200.0}},
            {"id": "cook_cab", "name": "灶台地柜", "category": "cabinet", "symbol": "cooktop_cabinet", "room_id": "r_kit", "size_mm": [1200.0, 600.0, 850.0], "placement": {"mode": "against_wall", "wall_id": "w_w", "align": "end", "offset_mm": -200.0}},
            {"id": "vanity_01", "name": "主卫双盆浴室柜", "category": "sanitary", "room_id": "r_bath", "size_mm": [1200.0, 520.0, 820.0], "placement": {"mode": "against_wall", "wall_id": "w_e", "align": "start", "offset_mm": 300.0}},
            {"id": "toilet_01", "name": "智能马桶", "category": "sanitary", "room_id": "r_bath", "size_mm": [400.0, 680.0, 740.0], "placement": {"mode": "against_wall", "wall_id": "w_e", "align": "end", "offset_mm": -500.0}},
        ],
    }
    state_path = var_dir / "state.json"
    state_path.write_text(json.dumps(state), encoding="utf-8")
    return state_path


def test_five_sheet_construction_dxf_package(tmp_path: Path) -> None:
    scene = solve_scene(load_scene(_build_rich_variant_state(tmp_path)))
    out_dir = tmp_path / "exports"
    res = export_layered_dxf(scene, out_dir)

    assert Path(str(res["dxf_path"])).name == "v_full_plan.dxf"
    assert set(STANDARD_LAYERS.keys()) == set(res["layers"])  # type: ignore[arg-type]
    assert res["sheet_titles"] == SHEET_TITLES

    five_path = Path(str(res["five_sheet_dxf_path"]))
    assert five_path.exists() and five_path.name == "v_full_5sheets.dxf"

    doc = ezdxf.readfile(str(five_path))
    layers = {lay.dxf.name for lay in doc.layers}
    expected_layers = {"A-CEIL-SOFFIT", "A-CEIL-COVE", "E-LITE-DOWN", "E-AC-SLOT", "A-FLOR-THRS", "A-FLOR-TILE", "A-FLOR-WOOD"}
    assert expected_layers.issubset(layers)

    msp = doc.modelspace()
    texts = [(e.dxf.text, float(e.dxf.insert.x)) for e in msp if e.dxftype() == "TEXT"]
    title_xs: list[float] = []
    for title in SHEET_TITLES:
        matches = [x for txt, x in texts if txt == title]
        assert len(matches) == 1, f"Missing sheet title {title}"
        title_xs.append(matches[0])
    assert title_xs == sorted(title_xs) and (title_xs[1] - title_xs[0]) >= 16000.0

    assert any(e.dxf.layer == "A-CEIL-SOFFIT" for e in msp)
    assert any(e.dxf.layer == "A-CEIL-COVE" for e in msp)
    assert any(e.dxftype() == "CIRCLE" and e.dxf.layer == "E-LITE-DOWN" and abs(e.dxf.radius - 45.0) < 0.1 for e in msp)
    assert any(e.dxf.layer == "E-AC-SLOT" for e in msp)
    assert any(e.dxf.layer == "A-FLOR-TILE" for e in msp)
    assert any(e.dxf.layer == "A-FLOR-THRS" for e in msp)
    assert any(e.dxf.layer == "A-FLOR-WOOD" for e in msp)
    assert any("+" in txt and "吊顶" in txt for txt, _ in texts)


def test_skp_six_designer_layers_and_material_dedup(tmp_path: Path) -> None:
    scene = solve_scene(load_scene(_build_rich_variant_state(tmp_path)))
    out_dir = tmp_path / "skp_out"
    res = export_skp_bridge(scene, out_dir, prefer_blender=False)

    assert res["designer_layers"] == list(DESIGNER_SKP_LAYERS)
    rb_text = Path(str(res["skp_ruby_bridge"])).read_text(encoding="utf-8")
    for layer_name in DESIGNER_SKP_LAYERS:
        assert layer_name in rb_text
    assert '"Item_ward_master"' in rb_text and '"Item_sideboard_01"' in rb_text
    assert '"Item_sofa_main"' not in rb_text  # Loose furniture routes via fallback Item_ -> 05_活动家具_Loose_Furniture
    assert "canon_mats" in rb_text and "purge_unused" in rb_text
    assert 'model.pages.add("00_全屋鸟瞰")' in rb_text


def test_quotation_grade_bom_quantities(tmp_path: Path) -> None:
    scene = solve_scene(load_scene(_build_rich_variant_state(tmp_path)))
    out_dir = tmp_path / "bom_out"
    res = export_bom(scene, out_dir)

    with Path(str(res["bom_csv"])).open("r", encoding="utf-8-sig") as fh:
        base_rows = list(csv.reader(fh))
    assert len(base_rows) == 1 + len(scene.rooms) + len(scene.items)

    quot_csv = Path(str(res["bom_quotation_csv"]))
    assert quot_csv.exists()
    with quot_csv.open("r", encoding="utf-8-sig") as qfh:
        q_rows = list(csv.reader(qfh))
    assert len(q_rows) == 11 and q_rows[0] == ["Item", "Key", "Quantity", "Unit", "Notes"]

    bom_json = json.loads(Path(str(res["bom_json"])).read_text(encoding="utf-8"))
    qs = bom_json["quotation_summary"]
    assert qs == res["quotation_summary"]

    # Wardrobe (2.4*2.48=5.952 * 2.85) + shallow (1.5*2.4=3.6 * 1.95) + std cabs ((2.0*0.95 + 1.6*0.85 + 1.2*0.85)=4.28 * 2.45)
    expected_proj = round(5.952 + 3.6 + 1.9 + 1.36 + 1.02, 2)
    expected_unfolded = round(5.952 * 2.85 + 3.6 * 1.95 + 4.28 * 2.45, 2)
    assert qs["millwork_projection_m2"] == expected_proj
    assert qs["millwork_unfolded_est_m2"] == expected_unfolded
    # sideboard (2.0m) + sink_cab (1.6m) + cook_cab (1.2m) + vanity_01 (1.2m) = 6.0m (toilet excluded!)
    assert qs["stone_countertop_linear_m"] == 6.0
    assert qs["dry_wood_floor_with_waste_m2"] > 80.0
    assert qs["wet_tile_floor_with_waste_m2"] > 20.0
    assert qs["ceiling_soffit_m2"] > 30.0
    assert qs["cove_led_strip_linear_m"] > 8.0
    assert qs["downlight_count"] >= 8
    assert qs["skirting_linear_m"] > 20.0
    assert qs["interior_door_count"] == 3


def test_extract_elevation_and_beam_hints_and_parser_hook(tmp_path: Path) -> None:
    doc = ezdxf.new("R2018")
    doc.units = ezdxf.units.MM
    for lname in ("A-WALL", "BEAM", "S-顶梁", "AXIS-轴线", "A-ANNO"):
        doc.layers.add(lname)
    msp = doc.modelspace()

    ox, oy = 5000.0, 3000.0
    msp.add_lwpolyline([(ox, oy), (ox + 8000, oy), (ox + 8000, oy + 6000), (ox, oy + 6000)], close=True, dxfattribs={"layer": "A-WALL"})
    msp.add_text("层高2850", height=180, dxfattribs={"layer": "A-ANNO", "insert": (ox + 1200, oy + 2000)})
    msp.add_mtext("梁下2420", dxfattribs={"layer": "A-ANNO", "insert": (ox + 3000, oy + 4000)})
    msp.add_text("CT=450", height=150, dxfattribs={"layer": "A-ANNO", "insert": (ox + 2000, oy + 100)})
    msp.add_text("CH=2.60", height=150, dxfattribs={"layer": "A-ANNO", "insert": (ox + 4500, oy + 3200)})
    # Out-of-range beam depth note (400mm) must NOT pollute beam_soffits_mm (2000..3800)
    msp.add_text("梁高400", height=150, dxfattribs={"layer": "A-ANNO", "insert": (ox + 3100, oy + 4200)})

    # Candidate beam segments on BEAM & S-顶梁 layers + excluded AXIS-轴线 layer
    msp.add_line((ox + 200, oy + 3000), (ox + 7800, oy + 3000), dxfattribs={"layer": "BEAM"})
    msp.add_line((ox + 200, oy + 3240), (ox + 7800, oy + 3240), dxfattribs={"layer": "BEAM"})
    msp.add_lwpolyline([(ox + 4000, oy + 200), (ox + 4240, oy + 200), (ox + 4240, oy + 5800), (ox + 4000, oy + 5800)], close=True, dxfattribs={"layer": "S-顶梁"})
    msp.add_line((ox - 500, oy + 1000), (ox + 8500, oy + 1000), dxfattribs={"layer": "AXIS-轴线"})

    hints = extract_elevation_and_beam_hints(list(msp), (ox, oy), 1.0)
    assert hints["inferred_ceiling_mm"] == 2850.0
    assert hints["ceiling_heights_mm"] == [2600.0, 2850.0]
    assert hints["beam_soffits_mm"] == [2420.0]
    assert hints["window_sills_mm"] == [450.0]
    assert hints["beam_layers"] == ["BEAM", "S-顶梁"]
    assert hints["beam_segment_count"] == 6  # 2 lines + 4 closed rect edges; AXIS-轴线 excluded

    dxf_path = tmp_path / "elev_beam_sample.dxf"
    doc.saveas(str(dxf_path))
    parsed = parse_dwg_sheet(dxf_path, "sheet_01", tmp_path / "parsed_out")
    assert parsed["elevation_hints"]["inferred_ceiling_mm"] == 2850.0  # type: ignore[index]
    cand = json.loads(Path(str(parsed["candidates_json"])).read_text(encoding="utf-8"))
    assert cand["elevation_hints"]["beam_soffits_mm"] == [2420.0]
    assert cand["elevation_hints"]["window_sills_mm"] == [450.0]
    assert cand["elevation_hints"]["beam_segment_count"] == 6
