"""Unit tests for single-panel CNC machining cards, 1220x2440 master-sheet nesting SVG/PNG, and 1:1 DXF/DWG."""

from __future__ import annotations

from pathlib import Path
import shutil
import struct
import xml.etree.ElementTree as ET

import ezdxf

from hd.millwork.panel_sheets_dxf import CNC_LAYERS, export_panel_drawings_dxf
from hd.millwork.panel_sheets_svg import render_panel_drawings_svg
from hd.millwork.panel_spec import (
    BoardDrillHole,
    BoardGroove,
    CompiledPanelPackage,
    EdgeBandFlags,
    MachinedBoardType,
    NestedMasterSheet,
    PlacedNestRect,
)


def _build_synthetic_panel_package() -> CompiledPanelPackage:
    """Build an independent realistic CompiledPanelPackage covering all groove, drill, edge-band, and nesting cases."""
    board_types = [
        MachinedBoardType(
            board_type_id="B01",
            part_codes=["C-SL", "C-ML", "C-MR", "C-SR"],
            quantity=4,
            name="柜体立侧板/中立板",
            module_names=["左博古格单元", "右玻璃酒柜单元"],
            role="carcass",
            material="walnut",
            material_label="北美黑胡桃木生态板 18mm",
            length_mm=2420.0,
            width_mm=380.0,
            thick_mm=18.0,
            grain_along_length=True,
            unit_area_m2=0.92,
            total_area_m2=3.68,
            edges=EdgeBandFlags(top_mm=1.0, bottom_mm=1.0, left_mm=1.0, right_mm=0.0, code="3E-PUR"),
            grooves=[
                BoardGroove(
                    kind="back_rabbet",
                    face="front_top",
                    x0_mm=0.0,
                    y0_mm=353.0,
                    x1_mm=2420.0,
                    y1_mm=353.0,
                    groove_width_mm=10.0,
                    groove_depth_mm=9.0,
                    label="9mm背板拉槽(前移18mm)",
                ),
            ],
            holes=[
                BoardDrillHole(kind="cam_dowel", x_mm=18.0, y_mm=64.0, diam_mm=8.0, depth_mm=12.0, label="底板三合一"),
                BoardDrillHole(kind="cam_dowel", x_mm=18.0, y_mm=310.0, diam_mm=8.0, depth_mm=12.0, label="底板三合一"),
                BoardDrillHole(kind="hinge_base", x_mm=110.0, y_mm=37.0, diam_mm=5.0, depth_mm=11.0, label="铰链底座"),
                BoardDrillHole(kind="hinge_base", x_mm=466.0, y_mm=37.0, diam_mm=5.0, depth_mm=11.0, label="铰链底座"),
                BoardDrillHole(kind="shelf_pin_5", x_mm=260.0, y_mm=60.0, diam_mm=5.0, depth_mm=10.0, label="层板销孔"),
                BoardDrillHole(kind="shelf_pin_5", x_mm=292.0, y_mm=60.0, diam_mm=5.0, depth_mm=10.0, label="层板销孔"),
                BoardDrillHole(kind="shelf_pin_5", x_mm=260.0, y_mm=290.0, diam_mm=5.0, depth_mm=10.0, label="层板销孔"),
                BoardDrillHole(kind="shelf_pin_5", x_mm=292.0, y_mm=290.0, diam_mm=5.0, depth_mm=10.0, label="层板销孔"),
                BoardDrillHole(kind="cam_dowel", x_mm=930.0, y_mm=64.0, diam_mm=8.0, depth_mm=12.0, label="固定层板"),
                BoardDrillHole(kind="cam_dowel", x_mm=930.0, y_mm=310.0, diam_mm=8.0, depth_mm=12.0, label="固定层板"),
                BoardDrillHole(kind="cam_dowel", x_mm=1480.0, y_mm=64.0, diam_mm=8.0, depth_mm=12.0, label="固定层板"),
                BoardDrillHole(kind="cam_dowel", x_mm=1480.0, y_mm=310.0, diam_mm=8.0, depth_mm=12.0, label="固定层板"),
                BoardDrillHole(kind="cam_dowel", x_mm=2402.0, y_mm=64.0, diam_mm=8.0, depth_mm=12.0, label="顶板三合一"),
                BoardDrillHole(kind="cam_dowel", x_mm=2402.0, y_mm=310.0, diam_mm=8.0, depth_mm=12.0, label="顶板三合一"),
            ],
        ),
        MachinedBoardType(
            board_type_id="B02",
            part_codes=["SH-U1", "SH-U2", "SH-U3"],
            quantity=3,
            name="博古加厚带灯层板",
            module_names=["左博古格单元"],
            role="shelf",
            material="walnut",
            material_label="北美黑胡桃木厚板 25mm",
            length_mm=782.0,
            width_mm=368.0,
            thick_mm=25.0,
            grain_along_length=True,
            unit_area_m2=0.29,
            total_area_m2=0.86,
            edges=EdgeBandFlags(bottom_mm=1.0, code="1L-PUR"),
            grooves=[
                BoardGroove(
                    kind="led_slot",
                    face="back_bottom",
                    x0_mm=12.0,
                    y0_mm=45.0,
                    x1_mm=770.0,
                    y1_mm=45.0,
                    groove_width_mm=14.0,
                    groove_depth_mm=8.0,
                    label="3000K防眩LED铝槽(距前口45mm)",
                ),
                BoardGroove(
                    kind="back_rabbet",
                    face="back_bottom",
                    x0_mm=0.0,
                    y0_mm=350.0,
                    x1_mm=782.0,
                    y1_mm=350.0,
                    groove_width_mm=10.0,
                    groove_depth_mm=9.0,
                    label="背板避让槽",
                ),
            ],
            holes=[
                BoardDrillHole(kind="cam_dowel", x_mm=9.0, y_mm=64.0, diam_mm=15.0, depth_mm=13.0, label="偏心轮"),
                BoardDrillHole(kind="cam_dowel", x_mm=9.0, y_mm=304.0, diam_mm=15.0, depth_mm=13.0, label="偏心轮"),
                BoardDrillHole(kind="cam_dowel", x_mm=368.0, y_mm=70.0, diam_mm=8.0, depth_mm=12.0, label="立隔板连接"),
                BoardDrillHole(kind="cam_dowel", x_mm=368.0, y_mm=290.0, diam_mm=8.0, depth_mm=12.0, label="立隔板连接"),
                BoardDrillHole(kind="cam_dowel", x_mm=773.0, y_mm=64.0, diam_mm=15.0, depth_mm=13.0, label="偏心轮"),
                BoardDrillHole(kind="cam_dowel", x_mm=773.0, y_mm=304.0, diam_mm=15.0, depth_mm=13.0, label="偏心轮"),
            ],
        ),
        MachinedBoardType(
            board_type_id="B03",
            part_codes=["C-BOT-L", "C-TOP-L", "C-BOT-R", "C-TOP-R"],
            quantity=4,
            name="柜体顶底横板",
            module_names=["左博古格单元", "右玻璃酒柜单元"],
            role="carcass",
            material="walnut",
            material_label="北美黑胡桃木生态板 18mm",
            length_mm=782.0,
            width_mm=368.0,
            thick_mm=18.0,
            grain_along_length=True,
            unit_area_m2=0.29,
            total_area_m2=1.15,
            edges=EdgeBandFlags(bottom_mm=1.0, code="1L-PUR"),
            grooves=[
                BoardGroove(
                    kind="back_rabbet",
                    x0_mm=0.0,
                    y0_mm=348.0,
                    x1_mm=782.0,
                    y1_mm=348.0,
                    groove_width_mm=10.0,
                    groove_depth_mm=9.0,
                    label="9mm背板拉槽",
                ),
            ],
            holes=[
                BoardDrillHole(kind="cam_dowel", x_mm=9.0, y_mm=64.0, diam_mm=15.0, depth_mm=13.0),
                BoardDrillHole(kind="cam_dowel", x_mm=9.0, y_mm=304.0, diam_mm=15.0, depth_mm=13.0),
                BoardDrillHole(kind="cam_dowel", x_mm=773.0, y_mm=64.0, diam_mm=15.0, depth_mm=13.0),
                BoardDrillHole(kind="cam_dowel", x_mm=773.0, y_mm=304.0, diam_mm=15.0, depth_mm=13.0),
            ],
        ),
        MachinedBoardType(
            board_type_id="B04",
            part_codes=["DR-L1", "DR-L2", "DR-R1", "DR-R2"],
            quantity=4,
            name="香槟凹凸半圆格栅门板",
            module_names=["左博古格单元", "右玻璃酒柜单元"],
            role="door_front",
            material="door",
            material_label="香槟肤感烤漆格栅门板 20mm",
            length_mm=556.0,
            width_mm=388.0,
            thick_mm=20.0,
            grain_along_length=True,
            unit_area_m2=0.22,
            total_area_m2=0.86,
            edges=EdgeBandFlags(top_mm=1.0, bottom_mm=1.0, left_mm=1.0, right_mm=1.0, code="4E-PUR"),
            grooves=[
                BoardGroove(
                    kind="flute_array",
                    face="front_top",
                    x0_mm=12.0,
                    y0_mm=12.0,
                    x1_mm=544.0,
                    y1_mm=376.0,
                    groove_width_mm=12.0,
                    groove_depth_mm=5.0,
                    label="R6半圆凹凸铣型格栅",
                ),
            ],
            holes=[
                BoardDrillHole(kind="hinge_cup_35", face="back_bottom", x_mm=96.0, y_mm=22.5, diam_mm=35.0, depth_mm=13.0, label="Ø35铰杯孔"),
                BoardDrillHole(kind="hinge_cup_35", face="back_bottom", x_mm=460.0, y_mm=22.5, diam_mm=35.0, depth_mm=13.0, label="Ø35铰杯孔"),
            ],
        ),
        MachinedBoardType(
            board_type_id="B05",
            part_codes=["DV-U1", "DV-U2"],
            quantity=2,
            name="错位博古立隔板",
            module_names=["左博古格单元"],
            role="divider",
            material="walnut",
            material_label="北美黑胡桃木生态板 18mm",
            length_mm=410.0,
            width_mm=355.0,
            thick_mm=18.0,
            grain_along_length=False,
            unit_area_m2=0.15,
            total_area_m2=0.29,
            edges=EdgeBandFlags(left_mm=1.0, right_mm=1.0, code="2W-PUR"),
            grooves=[],
            holes=[
                BoardDrillHole(kind="cam_dowel", x_mm=9.0, y_mm=70.0, diam_mm=8.0, depth_mm=12.0),
                BoardDrillHole(kind="cam_dowel", x_mm=9.0, y_mm=285.0, diam_mm=8.0, depth_mm=12.0),
                BoardDrillHole(kind="cam_dowel", x_mm=401.0, y_mm=70.0, diam_mm=8.0, depth_mm=12.0),
                BoardDrillHole(kind="cam_dowel", x_mm=401.0, y_mm=285.0, diam_mm=8.0, depth_mm=12.0),
            ],
        ),
        MachinedBoardType(
            board_type_id="B06",
            part_codes=["WT-SCR-L", "WT-SCR-R"],
            quantity=2,
            name="靠墙/顶同色收口长条",
            module_names=["外框收口"],
            role="wrap_trim",
            material="champagne",
            material_label="香槟肤感收口板 18mm",
            length_mm=2382.0,
            width_mm=80.0,
            thick_mm=18.0,
            grain_along_length=True,
            unit_area_m2=0.19,
            total_area_m2=0.38,
            edges=EdgeBandFlags(top_mm=1.0, bottom_mm=1.0, left_mm=1.0, right_mm=1.0, code="4E-PUR"),
            grooves=[
                BoardGroove(
                    kind="led_slot",
                    x0_mm=40.0,
                    y0_mm=40.0,
                    x1_mm=2342.0,
                    y1_mm=40.0,
                    groove_width_mm=12.0,
                    groove_depth_mm=6.0,
                    label="洗墙灯带槽",
                ),
            ],
            holes=[],
        ),
        MachinedBoardType(
            board_type_id="B07",
            part_codes=["BP-L", "BP-R"],
            quantity=2,
            name="防潮拉槽背板",
            module_names=["左博古格单元", "右玻璃酒柜单元"],
            role="back_panel",
            material="pearl_mosaic",
            material_label="贝母质感饰面背板 9mm",
            length_mm=2410.0,
            width_mm=790.0,
            thick_mm=9.0,
            grain_along_length=True,
            unit_area_m2=1.90,
            total_area_m2=3.81,
            edges=EdgeBandFlags(),
            grooves=[],
            holes=[],
        ),
        MachinedBoardType(
            board_type_id="B08",
            part_codes=["GS-R1", "GS-R2"],
            quantity=2,
            name="超白钢化玻璃层板",
            module_names=["右玻璃酒柜单元"],
            role="glass_shelf",
            material="glass",
            material_label="超白钢化玻璃(四边精磨) 10mm",
            length_mm=780.0,
            width_mm=355.0,
            thick_mm=10.0,
            grain_along_length=True,
            unit_area_m2=0.28,
            total_area_m2=0.55,
            edges=EdgeBandFlags(),
            grooves=[],
            holes=[],
        ),
    ]

    nested_sheets = [
        NestedMasterSheet(
            sheet_id="S01",
            material="walnut",
            material_label="北美黑胡桃木生态板",
            thick_mm=18.0,
            sheet_length_mm=2440.0,
            sheet_width_mm=1220.0,
            trim_mm=5.0,
            kerf_mm=4.0,
            utilization_pct=86.4,
            used_area_m2=2.57,
            placements=[
                PlacedNestRect(board_type_id="B01", part_code="C-SL", name="柜体立侧板", x_mm=5.0, y_mm=5.0, w_mm=2420.0, h_mm=380.0, grain_along_x=True),
                PlacedNestRect(board_type_id="B01", part_code="C-ML", name="柜体中立板", x_mm=5.0, y_mm=389.0, w_mm=2420.0, h_mm=380.0, grain_along_x=True),
                PlacedNestRect(board_type_id="B03", part_code="C-BOT-L", name="柜体顶底横板", x_mm=5.0, y_mm=773.0, w_mm=782.0, h_mm=368.0, grain_along_x=True),
                PlacedNestRect(board_type_id="B03", part_code="C-TOP-L", name="柜体顶底横板", x_mm=791.0, y_mm=773.0, w_mm=782.0, h_mm=368.0, grain_along_x=True),
                PlacedNestRect(board_type_id="B03", part_code="C-BOT-R", name="柜体顶底横板", x_mm=1577.0, y_mm=773.0, w_mm=782.0, h_mm=368.0, grain_along_x=True),
            ],
        ),
        NestedMasterSheet(
            sheet_id="S02",
            material="door",
            material_label="香槟肤感烤漆板",
            thick_mm=20.0,
            sheet_length_mm=2440.0,
            sheet_width_mm=1220.0,
            trim_mm=5.0,
            kerf_mm=4.0,
            utilization_pct=78.2,
            used_area_m2=2.33,
            placements=[
                PlacedNestRect(board_type_id="B06", part_code="WT-SCR-L", name="靠墙收口长条", x_mm=5.0, y_mm=5.0, w_mm=2382.0, h_mm=80.0, grain_along_x=True),
                PlacedNestRect(board_type_id="B06", part_code="WT-SCR-R", name="顶部收口长条", x_mm=5.0, y_mm=89.0, w_mm=2382.0, h_mm=80.0, grain_along_x=True),
                PlacedNestRect(board_type_id="B04", part_code="DR-L1", name="香槟格栅门左", x_mm=5.0, y_mm=173.0, w_mm=556.0, h_mm=388.0, grain_along_x=True),
                PlacedNestRect(board_type_id="B04", part_code="DR-L2", name="香槟格栅门右", x_mm=565.0, y_mm=173.0, w_mm=556.0, h_mm=388.0, grain_along_x=True),
                PlacedNestRect(board_type_id="B04", part_code="DR-R1", name="香槟格栅门左", x_mm=1125.0, y_mm=173.0, w_mm=556.0, h_mm=388.0, grain_along_x=True),
                PlacedNestRect(board_type_id="B04", part_code="DR-R2", name="香槟格栅门右", x_mm=1685.0, y_mm=173.0, w_mm=556.0, h_mm=388.0, grain_along_x=True),
                PlacedNestRect(board_type_id="B06", part_code="WT-VERT", name="竖向收口条", x_mm=2350.0, y_mm=173.0, w_mm=80.0, h_mm=980.0, rotated_90=True, grain_along_x=False),
            ],
        ),
    ]

    return CompiledPanelPackage(
        unit_id="curio_01",
        title="客厅胡桃木圆弧包框博古展示柜",
        overall_mm=(1800.0, 420.0, 2600.0),
        total_cut_parts=sum(b.quantity for b in board_types),
        unique_board_types=len(board_types),
        total_sheets=len(nested_sheets),
        overall_utilization_pct=82.3,
        board_types=board_types,
        nested_sheets=nested_sheets,
    )


def test_render_panel_drawings_svg_and_png(tmp_path: Path) -> None:
    pkg = _build_synthetic_panel_package()
    res = render_panel_drawings_svg(pkg, tmp_path, render_png=True)

    assert res["ok"] is True
    assert res["unit_id"] == "curio_01"

    svg_a = tmp_path / "curio_01_01_分件加工孔槽大样图.svg"
    svg_b = tmp_path / "curio_01_02_标准大板开料套料排版图.svg"
    assert Path(str(res["machining_svg_path"])) == svg_a
    assert Path(str(res["nesting_svg_path"])) == svg_b
    assert svg_a.exists() and svg_b.exists()

    root_a = ET.fromstring(svg_a.read_text(encoding="utf-8"))
    assert root_a.tag.endswith("svg")
    text_a = "\n".join(root_a.itertext())
    for expected in (
        "木作拆单分件工艺图 · PANEL MACHINING & DRILLING SHEET — 客厅胡桃木圆弧包框博古展示柜",
        "总开料件数 23 件 ｜ 归并板件图号 8 种 ｜ 单位: mm",
        "粗蓝边 = 1.0mm同色PUR封边",
        "红虚槽 = LED灯槽/背板拉槽",
        "绿圆⊕ = Ø35铰链杯孔",
        "蓝十字 = 三合一连接孔/Ø5层板销孔",
        "══▶ 顺纹方向",
        "B01",
        "B04",
        "B06",
        "B08",
        "2382",
        "80",
        "LED灯槽×1",
        "背板拉槽×1",
        "Ø35铰杯×2",
        "半圆格栅面",
    ):
        assert expected in text_a, f"Missing expected annotation in Sheet A SVG: {expected}"

    root_b = ET.fromstring(svg_b.read_text(encoding="utf-8"))
    assert root_b.tag.endswith("svg")
    text_b = "\n".join(root_b.itertext())
    for expected in (
        "标准大板开料排版套料图 · 1220×2440 MASTER SHEET NESTING — 客厅胡桃木圆弧包框博古展示柜",
        "合计用板 2 张 ｜ 综合板材利用率 82.3% ｜ 锯缝 Kerf=4mm · 四周修边 Trim=5mm",
        "S01 ｜ 北美黑胡桃木生态板 (18mm厚) — 规格 2440×1220mm ｜ 利用率 86.4% (5件)",
        "S02 ｜ 香槟肤感烤漆板 (20mm厚) — 规格 2440×1220mm ｜ 利用率 78.2% (7件)",
        "2440",
        "1220",
        "B06 2382×80",
    ):
        assert expected in text_b, f"Missing expected annotation in Sheet B SVG: {expected}"

    if shutil.which("rsvg-convert"):
        for key in ("machining_png_path", "nesting_png_path"):
            assert res[key] is not None
            png_path = Path(str(res[key]))
            assert png_path.exists()
            raw = png_path.read_bytes()
            assert raw.startswith(b"\x89PNG\r\n\x1a\n")
            width_px, height_px = struct.unpack(">II", raw[16:24])
            assert width_px == 2600
            assert height_px > 600
            assert len(raw) > 30_000

    no_png_dir = tmp_path / "no_png"
    res_no_png = render_panel_drawings_svg(pkg, no_png_dir, render_png=False)
    assert res_no_png["machining_png_path"] is None
    assert res_no_png["nesting_png_path"] is None
    assert res_no_png["png_paths"] == []


def test_export_panel_drawings_dxf_1to1_layers_and_drills(tmp_path: Path) -> None:
    pkg = _build_synthetic_panel_package()
    out_dxf = tmp_path / "curio_01_panels_cnc.dxf"
    res = export_panel_drawings_dxf(pkg, out_dxf)

    assert res["ok"] is True
    assert Path(str(res["dxf_path"])) == out_dxf
    assert out_dxf.exists()

    doc = ezdxf.readfile(str(out_dxf))
    assert doc.units == ezdxf.units.MM

    for lname, (expected_col, expected_lt) in CNC_LAYERS.items():
        assert lname in doc.layers, f"Missing CNC DXF layer: {lname}"
        layer = doc.layers.get(lname)
        assert layer.color == expected_col
        if expected_lt:
            assert layer.dxf.linetype.upper() == expected_lt

    msp = doc.modelspace()
    used_layers = {ent.dxf.layer for ent in msp}
    for lname in CNC_LAYERS:
        assert lname in used_layers, f"Expected CAD entities on layer {lname}"

    circles_35 = [c for c in msp.query("CIRCLE") if c.dxf.layer == "CNC-DRILL-35MM"]
    assert len(circles_35) == 2
    assert all(abs(c.dxf.radius - 17.5) < 1e-6 for c in circles_35)

    circles_cam5 = [c for c in msp.query("CIRCLE") if c.dxf.layer == "CNC-DRILL-CAM5"]
    assert len(circles_cam5) >= 18
    radii = {round(c.dxf.radius, 2) for c in circles_cam5}
    assert {2.5, 4.0, 7.5}.issubset(radii)

    sheet_polys = [p for p in msp.query("LWPOLYLINE") if p.dxf.layer == "CNC-NEST-SHEET"]
    has_master_2440x1220 = False
    for poly in sheet_polys:
        pts = list(poly.get_points("xy"))
        xs, ys = [pt[0] for pt in pts], [pt[1] for pt in pts]
        if abs((max(xs) - min(xs)) - 2440.0) < 1e-4 and abs((max(ys) - min(ys)) - 1220.0) < 1e-4:
            has_master_2440x1220 = True
    assert has_master_2440x1220, "Expected true 1:1 2440x1220mm master sheet polyline on CNC-NEST-SHEET"
