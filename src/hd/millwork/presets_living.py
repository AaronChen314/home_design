"""Living-room (`r_living`) LOD-350 millwork presets and UTF-8-SIG factory cutlist CSV exporter."""

from __future__ import annotations

import csv
from pathlib import Path

from hd.millwork.compiler import cut_dimensions_mm
from hd.millwork.spec import (
    CabinetModuleSpec,
    CompiledMillwork,
    LowerZoneSpec,
    MillworkUnitSpec,
    UpperTierSpec,
    UpperZoneSpec,
    WrapFrameSpec,
)
from hd.schema import VariantState

_DEFAULT_LIVING_SIZES: dict[str, tuple[float, float, float]] = {
    "cab_living_curio_w": (1076.0, 450.0, 2480.0),
    "cab_living_book_center": (2146.0, 450.0, 2480.0),
    "cab_living_curio_e": (1076.0, 450.0, 2480.0),
    "cab_living_south_w": (1000.0, 290.0, 2480.0),
}

_FINISH_LABELS: dict[str, str] = {
    "walnut": "烟熏黑胡桃木饰面(walnut)",
    "door": "暖香槟肤感烤漆(door)",
    "pearl_mosaic": "天然贝母马赛克背板(pearl_mosaic)",
    "brass": "拉丝古铜黄铜(brass)",
    "glass": "12mm超白钢化玻璃(glass)",
    "dark_metal": "深枪灰阳极氧化铝(dark_metal)",
}

_CUTLIST_HEADERS = [
    "编号",
    "所属单元",
    "构件名称",
    "角色类别",
    "材质花色",
    "开料长_mm",
    "开料宽_mm",
    "板厚_mm",
    "纹理方向",
    "面积_m2",
    "封边要求",
]


def _tiers_from_ratios(rows: list[list[float]]) -> list[UpperTierSpec]:
    return [UpperTierSpec(sub_ratios=list(r)) for r in rows]


def _load_living_cabinet_sizes(state_path: Path | None) -> dict[str, tuple[float, float, float]]:
    sizes = dict(_DEFAULT_LIVING_SIZES)
    if state_path is None:
        return sizes
    state_file = (state_path / "state.json") if state_path.is_dir() else state_path
    if not state_file.exists():
        raise FileNotFoundError(f"Living millwork state file not found: {state_file}")
    variant = VariantState.model_validate_json(state_file.read_text(encoding="utf-8"))
    for item in variant.items:
        if item.room_id == "r_living" and item.id in sizes:
            sizes[item.id] = item.size_mm
    return sizes


def build_living_millwork_presets(state_path: Path | None = None) -> list[MillworkUnitSpec]:
    """Build the 3 production-grade `r_living` custom millwork unit specs (never touches `r_dining`)."""
    sz = _load_living_cabinet_sizes(state_path)
    cw_w, cw_d, cw_h = sz["cab_living_curio_w"]
    bc_w, bc_d, bc_h = sz["cab_living_book_center"]
    ce_w, _, _ = sz["cab_living_curio_e"]
    sw_w, sw_d, sw_h = sz["cab_living_south_w"]

    north_ratios_w = [[0.36, 0.64], [0.64, 0.36], [0.30, 0.40, 0.30], [0.62, 0.38], [0.38, 0.62]]
    north_ratios_e = [[0.64, 0.36], [0.36, 0.64], [0.30, 0.40, 0.30], [0.38, 0.62], [0.62, 0.38]]
    south_ratios = [[0.62, 0.38], [0.36, 0.64], [0.32, 0.36, 0.32], [0.64, 0.36], [0.38, 0.62]]

    unit_01 = MillworkUnitSpec(
        unit_id="01_客厅北墙标准多宝柜_单品",
        title="客厅北墙标准多宝柜（单品深化）",
        room_id="r_living",
        overall_mm=(cw_w, cw_d, cw_h),
        wrap=WrapFrameSpec(style="pilaster_round", pilaster_diam_mm=64.0, finish="door", top_scribe_mm=18.0),
        modules=[
            CabinetModuleSpec(
                id="M1",
                name="标准多宝柜",
                width_mm=None,
                carcass_finish="walnut",
                lower=LowerZoneSpec(height_mm=560.0, door_style="fluted_champagne", door_count=2, internal_shelves=1, ledge_thick_mm=26.0, ledge_overhang_mm=14.0, ledge_finish="door"),
                upper=UpperZoneSpec(back_finish="walnut", shelf_style="wood_led", shelf_thick_mm=25.0, led_front_offset_mm=45.0, top_valance_mm=36.0, tiers=_tiers_from_ratios(north_ratios_w)),
            )
        ],
    )

    unit_02 = MillworkUnitSpec(
        unit_id="02_客厅南墙壁炉侧薄款多宝柜_单品",
        title="客厅南墙壁炉侧薄款多宝柜（290薄款单品深化）",
        room_id="r_living",
        overall_mm=(sw_w, sw_d, sw_h),
        toe_recess_mm=34.0,
        wrap=WrapFrameSpec(style="pilaster_round", pilaster_diam_mm=60.0, finish="door", top_scribe_mm=18.0),
        modules=[
            CabinetModuleSpec(
                id="M1",
                name="南墙壁炉侧薄款多宝柜",
                width_mm=None,
                carcass_finish="walnut",
                lower=LowerZoneSpec(height_mm=560.0, door_style="fluted_champagne", door_count=2, internal_shelves=1, ledge_thick_mm=26.0, ledge_overhang_mm=12.0, ledge_finish="door"),
                upper=UpperZoneSpec(back_finish="walnut", shelf_style="wood_led", shelf_thick_mm=25.0, led_front_offset_mm=38.0, top_valance_mm=36.0, tiers=_tiers_from_ratios(south_ratios)),
            )
        ],
    )

    pil_d, ipil_d = 64.0, 72.0
    side_w_clear = round(cw_w - pil_d - ipil_d / 2.0, 1)
    side_e_clear = round(ce_w - pil_d - ipil_d / 2.0, 1)
    unit_03 = MillworkUnitSpec(
        unit_id="03_客厅北墙主书柜与双多宝柜_三联整组",
        title="客厅北墙主书柜与双多宝柜（三联整组深化）",
        room_id="r_living",
        overall_mm=(round(cw_w + bc_w + ce_w, 1), bc_d, bc_h),
        wrap=WrapFrameSpec(style="pilaster_round", pilaster_diam_mm=pil_d, shared_inner_pilaster_diam_mm=ipil_d, finish="door", top_scribe_mm=18.0),
        modules=[
            CabinetModuleSpec(
                id="M1_WEST",
                name="左西多宝柜",
                width_mm=side_w_clear,
                carcass_finish="walnut",
                lower=LowerZoneSpec(height_mm=560.0, door_style="fluted_champagne", door_count=2, internal_shelves=1, ledge_thick_mm=26.0, ledge_overhang_mm=14.0, ledge_finish="door"),
                upper=UpperZoneSpec(back_finish="walnut", shelf_style="wood_led", shelf_thick_mm=25.0, led_front_offset_mm=45.0, top_valance_mm=36.0, tiers=_tiers_from_ratios(north_ratios_w)),
            ),
            CabinetModuleSpec(
                id="M2_HERO",
                name="中央贝母马赛克玻璃层板主书柜",
                width_mm=None,
                carcass_finish="walnut",
                lower=LowerZoneSpec(height_mm=660.0, door_style="fluted_mixed", door_count=4, internal_shelves=1, ledge_thick_mm=26.0, ledge_overhang_mm=16.0, ledge_finish="walnut"),
                upper=UpperZoneSpec(back_finish="pearl_mosaic", shelf_style="glass_brass_rail", shelf_thick_mm=12.0, led_front_offset_mm=45.0, top_valance_mm=36.0, tiers=[UpperTierSpec() for _ in range(4)]),
            ),
            CabinetModuleSpec(
                id="M3_EAST",
                name="右东多宝柜",
                width_mm=side_e_clear,
                carcass_finish="walnut",
                lower=LowerZoneSpec(height_mm=560.0, door_style="fluted_champagne", door_count=2, internal_shelves=1, ledge_thick_mm=26.0, ledge_overhang_mm=14.0, ledge_finish="door"),
                upper=UpperZoneSpec(back_finish="walnut", shelf_style="wood_led", shelf_thick_mm=25.0, led_front_offset_mm=45.0, top_valance_mm=36.0, tiers=_tiers_from_ratios(north_ratios_e)),
            ),
        ],
    )
    return [unit_01, unit_02, unit_03]


def export_cutlist_csv(compiled: CompiledMillwork, out_csv: Path) -> dict[str, object]:
    """Write UTF-8-SIG factory board cutlist and `HARDWARE` summary rows to `out_csv`."""
    out_csv.parent.mkdir(parents=True, exist_ok=True)
    hw = compiled.hardware
    board_rows: list[list[object]] = []
    for part in compiled.parts:
        if not part.include_in_cutlist:
            continue
        l_mm, w_mm, t_mm = cut_dimensions_mm(part)
        grain_str = "无纹(NONE)" if part.grain_axis == "NONE" else f"顺长向({part.grain_axis})"
        board_rows.append([
            part.code,
            part.module_id,
            part.name,
            part.role,
            _FINISH_LABELS.get(part.material, part.material),
            l_mm,
            w_mm,
            t_mm,
            grain_str,
            round((l_mm * w_mm) / 1_000_000.0, 4),
            part.edge_band or "免封边",
        ])

    hw_rows: list[list[object]] = [
        ["HW-01", "HARDWARE", "35mm全盖液压阻尼铰链(只)", "HARDWARE", "五金配件", hw.soft_close_hinges, 0, 0, "-", 0, "-"],
        ["HW-02", "HARDWARE", "隐形层板托销/玻璃夹(粒)", "HARDWARE", "五金配件", hw.shelf_pins, 0, 0, "-", 0, "-"],
        ["HW-03", "HARDWARE", "3000K高显指嵌入式LED灯带+铝槽(m)", "HARDWARE", "电气照明", hw.led_strip_m, 0, 0, "-", 0, "-"],
        ["HW-04", "HARDWARE", "24V恒压超薄静音变压器(台)", "HARDWARE", "电气照明", hw.led_drivers_24v, 0, 0, "-", 0, "-"],
        ["HW-05", "HARDWARE", "同色PUR/激光封边带总长(m)", "HARDWARE", "辅材汇总", hw.edge_banding_m, 0, 0, "-", 0, "-"],
        ["HW-06", "HARDWARE", "18mm柜体结构板展开面积汇总(m2)", "HARDWARE", "板材汇总", 0, 0, 18.0, "-", hw.board_18mm_m2, "-"],
        ["HW-07", "HARDWARE", "25mm+厚层板/腰线台面/罗马柱饰汇总(m2)", "HARDWARE", "板材汇总", 0, 0, 25.0, "-", hw.board_25mm_m2, "-"],
        ["HW-08", "HARDWARE", "9mm双饰面防潮背板展开面积汇总(m2)", "HARDWARE", "板材汇总", 0, 0, 9.0, "-", hw.back_9mm_m2, "-"],
        ["HW-09", "HARDWARE", "造型格栅门板投影面积汇总(m2)", "HARDWARE", "门板汇总", 0, 0, 14.0, "-", hw.door_front_m2, "-"],
        ["HW-10", "HARDWARE", "12mm超白钢化玻璃层板面积汇总(m2)", "HARDWARE", "玻璃汇总", 0, 0, 12.0, "-", hw.glass_shelf_m2, "-"],
    ]

    with out_csv.open("w", encoding="utf-8-sig", newline="") as fp:
        writer = csv.writer(fp)
        writer.writerow(_CUTLIST_HEADERS)
        writer.writerows(board_rows)
        writer.writerows(hw_rows)

    return {
        "unit_id": compiled.spec.unit_id,
        "csv_path": str(out_csv),
        "cutlist_board_rows": len(board_rows),
        "hardware_rows": len(hw_rows),
        "hardware": hw.model_dump(),
    }
