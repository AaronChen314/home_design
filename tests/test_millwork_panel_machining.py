"""Tests for deterministic 3D-adjacency CNC panel machining extraction and 1220x2440 master-sheet nesting."""

from __future__ import annotations

import pytest

from hd.millwork.compiler import compile_millwork_unit
from hd.millwork.panel_machining import compile_panel_package
from hd.millwork.presets_living import build_living_millwork_presets
from hd.millwork.spec import CabinetModuleSpec, LowerZoneSpec, MillworkUnitSpec, WrapFrameSpec


def _compile_unit_03_package():
    presets = build_living_millwork_presets()
    unit_03 = presets[2]
    assert unit_03.unit_id == "03_客厅北墙主书柜与双多宝柜_三联整组"
    return unit_03, compile_millwork_unit(unit_03)


def test_unit_03_deduplication_and_part_accounting() -> None:
    _, compiled = _compile_unit_03_package()
    pkg = compile_panel_package(compiled)

    expected_flat = [p for p in compiled.parts if p.include_in_cutlist and p.cyl_axis is None]
    assert pkg.total_cut_parts == len(expected_flat) == 80
    assert pkg.unique_board_types < pkg.total_cut_parts
    assert pkg.unique_board_types <= 50

    all_codes = [code for bt in pkg.board_types for code in bt.part_codes]
    assert len(all_codes) == pkg.total_cut_parts
    assert set(all_codes) == {p.code for p in expected_flat}
    assert sum(bt.quantity for bt in pkg.board_types) == pkg.total_cut_parts
    assert [bt.board_type_id for bt in pkg.board_types] == [f"B{i:02d}" for i in range(1, pkg.unique_board_types + 1)]

    # Symmetric left/right curio side panels (M1_WEST & M3_EAST SID-L/R) merge into x4
    curio_sides = [bt for bt in pkg.board_types if "M1_WEST-SID-L" in bt.part_codes]
    assert len(curio_sides) == 1
    assert curio_sides[0].quantity == 4
    assert set(curio_sides[0].part_codes) == {"M1_WEST-SID-L", "M1_WEST-SID-R", "M3_EAST-SID-L", "M3_EAST-SID-R"}

    # Center bookcase side panels merge into x2, curio dividers merge into x12, adjustable shelves merge into x2
    hero_sides = next(bt for bt in pkg.board_types if "M2_HERO-SID-L" in bt.part_codes)
    assert hero_sides.quantity == 2
    dividers = next(bt for bt in pkg.board_types if bt.role == "divider")
    assert dividers.quantity == 12
    curio_lsh = next(bt for bt in pkg.board_types if "M1_WEST-LSH1_1" in bt.part_codes)
    assert curio_lsh.quantity == 2


def test_unit_03_cnc_grooves_holes_and_edge_banding_from_3d_adjacency() -> None:
    _, compiled = _compile_unit_03_package()
    pkg = compile_panel_package(compiled)

    # Every groove and hole coordinate must lie within [0, length_mm] x [0, width_mm]
    for bt in pkg.board_types:
        for g in bt.grooves:
            assert -1e-6 <= g.x0_mm <= bt.length_mm + 1e-6
            assert -1e-6 <= g.x1_mm <= bt.length_mm + 1e-6
            assert -1e-6 <= g.y0_mm <= bt.width_mm + 1e-6
            assert -1e-6 <= g.y1_mm <= bt.width_mm + 1e-6
        for h in bt.holes:
            assert -1e-6 <= h.x_mm <= bt.length_mm + 1e-6
            assert -1e-6 <= h.y_mm <= bt.width_mm + 1e-6

    # 1. Upper curio shelves: LED aluminum slot + staggered divider cam/dowel joint holes + front 1.0mm PUR band
    ush_types = [bt for bt in pkg.board_types if any(c.startswith("M1_WEST-USH") for c in bt.part_codes)]
    assert len(ush_types) == 4
    for ush in ush_types:
        assert ush.edges.top_mm == 1.0
        led_grooves = [g for g in ush.grooves if g.kind == "led_slot"]
        assert len(led_grooves) == 1
        assert led_grooves[0].face == "back_bottom"
        assert led_grooves[0].groove_width_mm == 12.0
        assert led_grooves[0].groove_depth_mm == 8.0
        assert pytest.approx(ush.width_mm - led_grooves[0].y0_mm, abs=0.2) == 45.0
        div_holes = [h for h in ush.holes if h.kind == "cam_dowel" and "立隔板连接孔" in h.label]
        assert len(div_holes) >= 4

    # Vertical curio dividers: end-drilling dowel markers at x=0 and x=length_mm
    div_bt = next(bt for bt in pkg.board_types if bt.role == "divider")
    edge_holes = [h for h in div_bt.holes if h.face == "edge" and h.kind == "cam_dowel"]
    assert len(edge_holes) == 4
    assert {h.x_mm for h in edge_holes} == {0.0, div_bt.length_mm}

    # 2. Carcass vertical side panels: 9mm back_rabbet groove, cam_dowel shelf joints, System-32 shelf_pin_5, hinge_base
    curio_side = next(bt for bt in pkg.board_types if "M1_WEST-SID-L" in bt.part_codes)
    assert curio_side.length_mm == 2382.0 and curio_side.width_mm == 410.0
    assert curio_side.edges.top_mm == 1.0
    rabbets = [g for g in curio_side.grooves if g.kind == "back_rabbet"]
    assert len(rabbets) == 1
    assert rabbets[0].face == "front_top"
    assert rabbets[0].groove_width_mm == 9.5 and rabbets[0].groove_depth_mm == 8.0
    assert rabbets[0].y0_mm == pytest.approx(4.5, abs=0.2)

    cam_holes = [h for h in curio_side.holes if h.kind == "cam_dowel"]
    pin_holes = [h for h in curio_side.holes if h.kind == "shelf_pin_5"]
    hinge_bases = [h for h in curio_side.holes if h.kind == "hinge_base"]
    assert len(cam_holes) >= 12  # BOT, BTOP, LDG, USH1..4, TOP (front & rear)
    assert {round(h.y_mm, 1) for h in cam_holes} == {60.0, 360.0}
    assert len(pin_holes) == 6  # 3 vertical 32mm-pitch holes x front & back
    pin_xs = sorted({h.x_mm for h in pin_holes})
    assert len(pin_xs) == 3 and pytest.approx(pin_xs[1] - pin_xs[0], abs=0.2) == 32.0 and pytest.approx(pin_xs[2] - pin_xs[1], abs=0.2) == 32.0
    assert len(hinge_bases) == 2
    assert all(pytest.approx(curio_side.width_mm - h.y_mm, abs=0.2) == 37.0 for h in hinge_bases)

    # 3. Doors: 4-edge 1.0mm PUR banding, front flute_array CNC milling, rear 35mm concealed hinge cup bores
    door_bts = [bt for bt in pkg.board_types if bt.role == "door_front"]
    assert len(door_bts) >= 4
    for dr in door_bts:
        assert (dr.edges.top_mm, dr.edges.bottom_mm, dr.edges.left_mm, dr.edges.right_mm) == (1.0, 1.0, 1.0, 1.0)
        assert dr.edges.code == "四边1.0mm同色PUR精封边"
        flutes = [g for g in dr.grooves if g.kind == "flute_array"]
        assert len(flutes) == 1
        assert flutes[0].face == "front_top" and flutes[0].groove_width_mm == 22.0 and flutes[0].groove_depth_mm == 7.0
        cups = [h for h in dr.holes if h.kind == "hinge_cup_35"]
        assert len(cups) == 2
        assert all(c.face == "back_bottom" and c.diam_mm == 35.0 and c.depth_mm == 13.0 for c in cups)
        assert all(min(c.y_mm, dr.width_mm - c.y_mm) == pytest.approx(22.5, abs=0.2) for c in cups)


def test_master_sheet_nesting_zero_overlap_kerf_and_walnut_grain() -> None:
    for spec in build_living_millwork_presets():
        compiled = compile_millwork_unit(spec)
        pkg = compile_panel_package(compiled)

        non_glass_codes = [c for bt in pkg.board_types if bt.material != "glass" for c in bt.part_codes]
        placed_codes = [p.part_code for s in pkg.nested_sheets for p in s.placements]
        assert len(placed_codes) == len(non_glass_codes)
        assert set(placed_codes) == set(non_glass_codes)
        assert all(s.material != "glass" for s in pkg.nested_sheets)

        bt_by_id = {bt.board_type_id: bt for bt in pkg.board_types}
        for sheet in pkg.nested_sheets:
            assert sheet.placements
            # All walnut sheets (including 2382mm tall carcass side panels <= 2430mm usable) fit standard 1220x2440mm!
            if sheet.material == "walnut":
                assert sheet.sheet_length_mm == 2440.0
                assert sheet.sheet_width_mm == 1220.0

            x_min, x_max = sheet.trim_mm, sheet.sheet_length_mm - sheet.trim_mm
            y_min, y_max = sheet.trim_mm, sheet.sheet_width_mm - sheet.trim_mm

            for rect in sheet.placements:
                bt = bt_by_id[rect.board_type_id]
                assert rect.x_mm >= x_min - 1e-6 and rect.y_mm >= y_min - 1e-6
                assert rect.x_mm + rect.w_mm <= x_max + 1e-6
                assert rect.y_mm + rect.h_mm <= y_max + 1e-6
                exp_w, exp_h = (bt.width_mm, bt.length_mm) if rect.rotated_90 else (bt.length_mm, bt.width_mm)
                assert (rect.w_mm, rect.h_mm) == (exp_w, exp_h)
                if sheet.material == "walnut":
                    assert rect.rotated_90 is False
                    assert rect.grain_along_x is True

            # Pairwise zero overlap including 4.0mm saw kerf gap
            rects = sheet.placements
            for i in range(len(rects)):
                a = rects[i]
                for j in range(i + 1, len(rects)):
                    b = rects[j]
                    sep_x = (a.x_mm + a.w_mm + sheet.kerf_mm <= b.x_mm + 1e-6) or (b.x_mm + b.w_mm + sheet.kerf_mm <= a.x_mm + 1e-6)
                    sep_y = (a.y_mm + a.h_mm + sheet.kerf_mm <= b.y_mm + 1e-6) or (b.y_mm + b.h_mm + sheet.kerf_mm <= a.y_mm + 1e-6)
                    assert sep_x or sep_y, f"Overlap/kerf violation on {sheet.sheet_id}: {a.part_code} vs {b.part_code}"

            expected_util = round((sum(r.w_mm * r.h_mm for r in rects) / (sheet.sheet_length_mm * sheet.sheet_width_mm)) * 100.0, 1)
            assert sheet.utilization_pct == expected_util

        if spec.unit_id.startswith("03_"):
            assert pkg.overall_utilization_pct >= 45.0
            walnut_18 = [s for s in pkg.nested_sheets if s.material == "walnut" and s.thick_mm == 18.0]
            assert max(s.utilization_pct for s in walnut_18) >= 85.0


def test_shaker_door_omits_flute_array_and_flush_cabinet_fits_2440_all_sheets() -> None:
    spec = MillworkUnitSpec(
        unit_id="test_shaker_flush",
        title="平板门内嵌单柜测试",
        overall_mm=(900.0, 400.0, 2400.0),
        wrap=WrapFrameSpec(style="flush", wall_scribe_mm=10.0, top_scribe_mm=18.0),
        modules=[
            CabinetModuleSpec(
                id="M1",
                name="测试单柜",
                carcass_finish="walnut",
                lower=LowerZoneSpec(height_mm=600.0, door_style="shaker", door_count=2, internal_shelves=1),
            )
        ],
    )
    pkg = compile_panel_package(compile_millwork_unit(spec))
    doors = [bt for bt in pkg.board_types if bt.role == "door_front"]
    assert doors
    assert all(not any(g.kind == "flute_array" for g in d.grooves) for d in doors)
    assert all(len([h for h in d.holes if h.kind == "hinge_cup_35"]) == 2 for d in doors)
    assert all(s.sheet_length_mm == 2440.0 and s.sheet_width_mm == 1220.0 for s in pkg.nested_sheets)
