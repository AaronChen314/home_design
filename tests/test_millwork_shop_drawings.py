"""Unit tests for 4-in-1 custom millwork shop drawing SVG/PNG and AutoCAD DXF/DWG generators."""

from __future__ import annotations

from pathlib import Path
import shutil
import xml.etree.ElementTree as ET

import ezdxf

from hd.millwork.shop_drawing_dxf import MILLWORK_LAYERS, VIEW_TITLES, export_millwork_shop_dxf
from hd.millwork.shop_drawing_svg import render_millwork_shop_svg
from hd.millwork.spec import (
    CabinetModuleSpec,
    ClearOpeningTag,
    CompiledMillwork,
    HardwareSummary,
    LowerZoneSpec,
    MillworkUnitSpec,
    PanelPart,
    UpperTierSpec,
    UpperZoneSpec,
    WrapFrameSpec,
)


def _build_synthetic_compiled_millwork() -> CompiledMillwork:
    """Construct a realistic twin-bay curio + fluted-base-door CompiledMillwork directly from spec models."""
    w_mm, d_mm, h_mm = 1800.0, 420.0, 2600.0
    spec = MillworkUnitSpec(
        unit_id="curio_01",
        title="客厅胡桃木圆弧包框博古展示柜",
        room_id="r_living",
        overall_mm=(w_mm, d_mm, h_mm),
        carcass_thick_mm=18.0,
        back_thick_mm=9.0,
        back_void_mm=18.0,
        toe_kick_mm=80.0,
        toe_recess_mm=42.0,
        wrap=WrapFrameSpec(
            style="pilaster_round",
            pilaster_diam_mm=64.0,
            shared_inner_pilaster_diam_mm=72.0,
            top_scribe_mm=18.0,
            wall_scribe_mm=12.0,
        ),
        modules=[
            CabinetModuleSpec(
                id="m_left",
                name="左博古格单元",
                width_mm=850.0,
                lower=LowerZoneSpec(height_mm=560.0, door_style="fluted_champagne", door_count=2, internal_shelves=1),
                upper=UpperZoneSpec(
                    back_finish="pearl_mosaic",
                    shelf_style="wood_led",
                    shelf_thick_mm=25.0,
                    led_front_offset_mm=45.0,
                    tiers=[
                        UpperTierSpec(height_mm=360.0, sub_ratios=[0.46, 0.54]),
                        UpperTierSpec(height_mm=420.0, sub_ratios=[0.62, 0.38]),
                        UpperTierSpec(height_mm=460.0),
                    ],
                ),
            ),
            CabinetModuleSpec(
                id="m_right",
                name="右玻璃酒柜单元",
                width_mm=850.0,
                lower=LowerZoneSpec(height_mm=560.0, door_style="fluted_champagne", door_count=2, internal_shelves=1),
                upper=UpperZoneSpec(
                    back_finish="walnut",
                    shelf_style="glass_brass_rail",
                    shelf_thick_mm=10.0,
                    led_front_offset_mm=45.0,
                    tiers=[UpperTierSpec(height_mm=420.0), UpperTierSpec(height_mm=420.0)],
                ),
            ),
        ],
    )

    parts: list[PanelPart] = [
        # Toe kick & top scribe wrap trim
        PanelPart(
            code="TK-01", name="金属踢脚线", module_id="m_left", role="toe_kick",
            material="brass", center_mm=(0.0, 149.0, 40.0), size_mm=(1680.0, 18.0, 80.0),
        ),
        PanelPart(
            code="WT-TOP", name="顶部收口压条", module_id="m_left", role="wrap_trim",
            material="champagne", center_mm=(0.0, 195.0, 2591.0), size_mm=(1800.0, 25.0, 18.0),
        ),
        # Outer & shared rounded pilasters
        PanelPart(
            code="WP-L", name="左圆弧罗马柱", module_id="m_left", role="wrap_pilaster",
            material="champagne", center_mm=(-868.0, 186.0, 1300.0), size_mm=(64.0, 64.0, 2600.0), cyl_axis="Z",
        ),
        PanelPart(
            code="WP-M", name="中共享圆弧柱", module_id="m_left", role="wrap_pilaster",
            material="champagne", center_mm=(0.0, 188.0, 1300.0), size_mm=(72.0, 72.0, 2600.0), cyl_axis="Z",
        ),
        PanelPart(
            code="WP-R", name="右圆弧罗马柱", module_id="m_right", role="wrap_pilaster",
            material="champagne", center_mm=(868.0, 186.0, 1300.0), size_mm=(64.0, 64.0, 2600.0), cyl_axis="Z",
        ),
        # Carcass vertical sides & center partition
        PanelPart(
            code="C-SL", name="左侧板", module_id="m_left", role="carcass",
            material="walnut", center_mm=(-827.0, -10.0, 1331.0), size_mm=(18.0, 380.0, 2502.0),
        ),
        PanelPart(
            code="C-ML", name="左中立板", module_id="m_left", role="carcass",
            material="walnut", center_mm=(-27.0, -10.0, 1331.0), size_mm=(18.0, 380.0, 2502.0),
        ),
        PanelPart(
            code="C-MR", name="右中立板", module_id="m_right", role="carcass",
            material="walnut", center_mm=(27.0, -10.0, 1331.0), size_mm=(18.0, 380.0, 2502.0),
        ),
        PanelPart(
            code="C-SR", name="右侧板", module_id="m_right", role="carcass",
            material="walnut", center_mm=(827.0, -10.0, 1331.0), size_mm=(18.0, 380.0, 2502.0),
        ),
        # Back panels (offset 18mm from rear wall -210 -> -187.5)
        PanelPart(
            code="BP-L", name="左贝母拉槽背板", module_id="m_left", role="back_panel",
            material="pearl_mosaic", center_mm=(-427.0, -187.5, 1331.0), size_mm=(790.0, 9.0, 2490.0),
        ),
        PanelPart(
            code="BP-R", name="右胡桃木拉槽背板", module_id="m_right", role="back_panel",
            material="walnut", center_mm=(427.0, -187.5, 1331.0), size_mm=(790.0, 9.0, 2490.0),
        ),
        # Horizontal carcass bottom/top boards + counter ledges + lower adjustable shelves
        PanelPart(
            code="C-BOT-L", name="左底板", module_id="m_left", role="carcass",
            material="walnut", center_mm=(-427.0, -4.0, 89.0), size_mm=(782.0, 368.0, 18.0),
        ),
        PanelPart(
            code="C-TOP-L", name="左顶板", module_id="m_left", role="carcass",
            material="walnut", center_mm=(-427.0, -4.0, 2573.0), size_mm=(782.0, 368.0, 18.0),
        ),
        PanelPart(
            code="C-BOT-R", name="右底板", module_id="m_right", role="carcass",
            material="walnut", center_mm=(427.0, -4.0, 89.0), size_mm=(782.0, 368.0, 18.0),
        ),
        PanelPart(
            code="C-TOP-R", name="右顶板", module_id="m_right", role="carcass",
            material="walnut", center_mm=(427.0, -4.0, 2573.0), size_mm=(782.0, 368.0, 18.0),
        ),
        PanelPart(
            code="SH-LOW-L", name="左地柜活动层板", module_id="m_left", role="shelf",
            material="walnut", center_mm=(-427.0, -6.0, 360.0), size_mm=(780.0, 340.0, 18.0),
        ),
        PanelPart(
            code="SH-LOW-R", name="右地柜活动层板", module_id="m_right", role="shelf",
            material="walnut", center_mm=(427.0, -6.0, 360.0), size_mm=(780.0, 340.0, 18.0),
        ),
        PanelPart(
            code="LG-L", name="左挑檐台面", module_id="m_left", role="ledge",
            material="champagne", center_mm=(-427.0, 6.0, 653.0), size_mm=(798.0, 398.0, 26.0),
        ),
        PanelPart(
            code="LG-R", name="右挑檐台面", module_id="m_right", role="ledge",
            material="champagne", center_mm=(427.0, 6.0, 653.0), size_mm=(798.0, 398.0, 26.0),
        ),
        # Upper curio 25mm wood shelves + staggered dividers + 45mm recessed LED channels
        PanelPart(
            code="SH-U1", name="博古层板1", module_id="m_left", role="shelf",
            material="walnut", center_mm=(-427.0, -4.0, 1013.5), size_mm=(782.0, 368.0, 25.0),
        ),
        PanelPart(
            code="SH-U2", name="博古层板2", module_id="m_left", role="shelf",
            material="walnut", center_mm=(-427.0, -4.0, 1448.5), size_mm=(782.0, 368.0, 25.0),
        ),
        PanelPart(
            code="SH-U3", name="博古层板3", module_id="m_left", role="shelf",
            material="walnut", center_mm=(-427.0, -4.0, 1988.5), size_mm=(782.0, 368.0, 25.0),
        ),
        PanelPart(
            code="DV-U1", name="错位博古立隔板1", module_id="m_left", role="divider",
            material="walnut", center_mm=(-450.0, -4.0, 833.5), size_mm=(18.0, 355.0, 335.0),
        ),
        PanelPart(
            code="DV-U2", name="错位博古立隔板2", module_id="m_left", role="divider",
            material="walnut", center_mm=(-330.0, -4.0, 1228.5), size_mm=(18.0, 355.0, 410.0),
        ),
        PanelPart(
            code="LED-U1", name="层板防眩灯槽1", module_id="m_left", role="led_channel",
            material="led_3000k", center_mm=(-427.0, 135.0, 999.0), size_mm=(760.0, 14.0, 8.0),
        ),
        PanelPart(
            code="LED-U2", name="层板防眩灯槽2", module_id="m_left", role="led_channel",
            material="led_3000k", center_mm=(-427.0, 135.0, 1434.0), size_mm=(760.0, 14.0, 8.0),
        ),
        # Right bay glass shelves + double brass guard rails
        PanelPart(
            code="GS-R1", name="超白玻层板1", module_id="m_right", role="glass_shelf",
            material="glass", center_mm=(427.0, -4.0, 1140.0), size_mm=(780.0, 355.0, 10.0),
        ),
        PanelPart(
            code="GS-R2", name="超白玻层板2", module_id="m_right", role="glass_shelf",
            material="glass", center_mm=(427.0, -4.0, 1680.0), size_mm=(780.0, 355.0, 10.0),
        ),
        PanelPart(
            code="BR-R1A", name="黄铜护栏1下", module_id="m_right", role="brass_rail",
            material="brass", center_mm=(427.0, 165.0, 1158.0), size_mm=(776.0, 6.0, 6.0), cyl_axis="X",
        ),
        PanelPart(
            code="BR-R1B", name="黄铜护栏1上", module_id="m_right", role="brass_rail",
            material="brass", center_mm=(427.0, 165.0, 1172.0), size_mm=(776.0, 6.0, 6.0), cyl_axis="X",
        ),
        # Hinges & 24V power box (carcass group)
        PanelPart(
            code="HG-L1", name="Ø35阻尼铰链", module_id="m_left", role="hinge_hw",
            material="steel", center_mm=(-806.0, 178.0, 180.0), size_mm=(35.0, 12.0, 35.0),
        ),
        PanelPart(
            code="HG-L2", name="Ø35阻尼铰链", module_id="m_left", role="hinge_hw",
            material="steel", center_mm=(-806.0, 178.0, 540.0), size_mm=(35.0, 12.0, 35.0),
        ),
        PanelPart(
            code="HG-R1", name="Ø35阻尼铰链", module_id="m_left", role="hinge_hw",
            material="steel", center_mm=(-48.0, 178.0, 180.0), size_mm=(35.0, 12.0, 35.0),
        ),
        PanelPart(
            code="HG-R2", name="Ø35阻尼铰链", module_id="m_left", role="hinge_hw",
            material="steel", center_mm=(-48.0, 178.0, 540.0), size_mm=(35.0, 12.0, 35.0),
        ),
        PanelPart(
            code="PWR-24V", name="24V驱动电源盒", module_id="m_left", role="power_box",
            material="mep", center_mm=(-640.0, -170.0, 520.0), size_mm=(140.0, 28.0, 65.0),
        ),
        # Front fluted tambour doors (layer_group="fronts" -> hidden in View 02!)
        PanelPart(
            code="DR-L1", name="左地柜格栅门左扇", module_id="m_left", role="door_front", layer_group="fronts",
            material="champagne", center_mm=(-623.0, 200.0, 360.0), size_mm=(388.0, 20.0, 556.0),
        ),
        PanelPart(
            code="DR-L2", name="左地柜格栅门右扇", module_id="m_left", role="door_front", layer_group="fronts",
            material="champagne", center_mm=(-231.0, 200.0, 360.0), size_mm=(388.0, 20.0, 556.0),
        ),
        PanelPart(
            code="DR-R1", name="右地柜格栅门左扇", module_id="m_right", role="door_front", layer_group="fronts",
            material="champagne", center_mm=(231.0, 200.0, 360.0), size_mm=(388.0, 20.0, 556.0),
        ),
        PanelPart(
            code="DR-R2", name="右地柜格栅门右扇", module_id="m_right", role="door_front", layer_group="fronts",
            material="champagne", center_mm=(623.0, 200.0, 360.0), size_mm=(388.0, 20.0, 556.0),
        ),
    ]
    for sx_fl in (-760.0, -700.0, -640.0, -580.0, -520.0):
        parts.append(
            PanelPart(
                code=f"FL-{round(abs(sx_fl))}", name="半圆格栅条", module_id="m_left",
                role="flute_slat", layer_group="fronts", material="champagne",
                center_mm=(sx_fl, 209.0, 360.0), size_mm=(12.0, 6.0, 554.0),
            )
        )

    clear_openings = [
        ClearOpeningTag(module_id="m_left", label="左地柜下格", zone="lower", x0_mm=-818.0, x1_mm=-36.0, z0_mm=98.0, z1_mm=351.0),
        ClearOpeningTag(module_id="m_left", label="左地柜上格", zone="lower", x0_mm=-818.0, x1_mm=-36.0, z0_mm=369.0, z1_mm=640.0),
        ClearOpeningTag(module_id="m_left", label="博古1左", zone="upper", x0_mm=-818.0, x1_mm=-450.0, z0_mm=666.0, z1_mm=1001.0),
        ClearOpeningTag(module_id="m_left", label="博古1右", zone="upper", x0_mm=-432.0, x1_mm=-36.0, z0_mm=666.0, z1_mm=1001.0),
        ClearOpeningTag(module_id="m_left", label="博古2左", zone="upper", x0_mm=-818.0, x1_mm=-339.0, z0_mm=1026.0, z1_mm=1436.0),
        ClearOpeningTag(module_id="m_left", label="博古2右", zone="upper", x0_mm=-321.0, x1_mm=-36.0, z0_mm=1026.0, z1_mm=1436.0),
        ClearOpeningTag(module_id="m_left", label="博古3通格", zone="upper", x0_mm=-818.0, x1_mm=-36.0, z0_mm=1461.0, z1_mm=1976.0),
        ClearOpeningTag(module_id="m_right", label="右玻柜中格", zone="upper", x0_mm=36.0, x1_mm=818.0, z0_mm=1145.0, z1_mm=1675.0),
    ]

    hardware = HardwareSummary(
        board_18mm_m2=4.86,
        board_25mm_m2=2.34,
        back_9mm_m2=3.92,
        door_front_m2=1.88,
        glass_shelf_m2=0.56,
        edge_banding_m=42.5,
        soft_close_hinges=8,
        shelf_pins=16,
        led_strip_m=6.80,
        led_drivers_24v=2,
    )

    return CompiledMillwork(
        spec=spec,
        module_spans_x_mm=[("m_left", -836.0, -18.0), ("m_right", 18.0, 836.0)],
        parts=parts,
        clear_openings=clear_openings,
        mep_points=[{"kind": "led_driver_24v", "label": "24V驱动电源盒", "x_mm": -640.0, "y_mm": -170.0, "z_mm": 520.0}],
        hardware=hardware,
    )


def test_render_millwork_shop_svg_and_png(tmp_path: Path) -> None:
    compiled = _build_synthetic_compiled_millwork()
    out_svg = tmp_path / "curio_01_shop.svg"
    res = render_millwork_shop_svg(compiled, out_svg, render_png=True)

    assert res["ok"] is True
    assert Path(str(res["svg_path"])) == out_svg
    assert out_svg.exists()

    svg_text = out_svg.read_text(encoding="utf-8")
    root = ET.fromstring(svg_text)
    assert root.tag.endswith("svg")
    rendered_text = "\n".join(root.itertext())

    for expected in (
        "01 正面闭门外观立面图 (Closed Front Elevation)",
        "02 去门内部板件净空与水电点位图 (Internal Carcass & MEP Elevation — Doors Hidden)",
        "03 1-1 水平横剖大样图 (Horizontal Plan Section @ Base/Curio)",
        "04 A-A 垂直纵剖大样图 (Vertical Cross Section)",
        "05 板材五金定额与工艺说明表 (Material & Hardware Schedule)",
        "客厅胡桃木圆弧包框博古展示柜",
        "368×335",
        "396×335",
        "479×410",
        "782×530",
        "暗藏3000K防眩灯槽(距前口45mm)",
        "板件未注公差±0.5mm，靠墙留收口条，背板拉槽前移18mm防潮走线",
        "4.86 ㎡",
        "2.34 ㎡",
        "3.92 ㎡",
        "1.88 ㎡",
        "8 颗",
        "16 颗",
        "6.80 m",
        "2 台",
    ):
        assert expected in rendered_text, f"Missing expected annotation in SVG: {expected}"

    if shutil.which("rsvg-convert"):
        assert res["png_path"] is not None
        png_file = Path(str(res["png_path"]))
        assert png_file.exists()
        raw_png = png_file.read_bytes()
        assert raw_png.startswith(b"\x89PNG\r\n\x1a\n")
        assert len(raw_png) > 25_000

    no_png_svg = tmp_path / "curio_no_png.svg"
    res_no_png = render_millwork_shop_svg(compiled, no_png_svg, render_png=False)
    assert res_no_png["png_path"] is None
    assert not no_png_svg.with_suffix(".png").exists()


def test_export_millwork_shop_dxf_layers_and_views(tmp_path: Path) -> None:
    compiled = _build_synthetic_compiled_millwork()
    out_dxf = tmp_path / "curio_01_shop.dxf"
    res = export_millwork_shop_dxf(compiled, out_dxf)

    assert res["ok"] is True
    assert Path(str(res["dxf_path"])) == out_dxf
    assert out_dxf.exists()

    doc = ezdxf.readfile(str(out_dxf))
    assert doc.units == ezdxf.units.MM

    for lname, (expected_col, expected_lt) in MILLWORK_LAYERS.items():
        assert lname in doc.layers, f"Missing DXF layer {lname}"
        layer = doc.layers.get(lname)
        assert layer.color == expected_col
        if expected_lt:
            assert layer.dxf.linetype.upper() == expected_lt

    msp = doc.modelspace()
    used_layers = {ent.dxf.layer for ent in msp}
    for lname in MILLWORK_LAYERS:
        assert lname in used_layers, f"Expected entities on layer {lname}"

    texts = [ent.dxf.text for ent in msp.query("TEXT")]
    joined_texts = "\n".join(texts)
    for vtitle in VIEW_TITLES:
        assert vtitle in joined_texts, f"Missing CAD view title {vtitle}"
    assert "368x335" in joined_texts
    assert "暗藏3000K防眩灯槽(距前口45mm)" in joined_texts
