"""Unit tests for Shanghai multi-tier quotation aggregation engine, dual UTF-8-SIG CSVs, and HTML workbench."""

from __future__ import annotations

import csv
import json
import re
from decimal import Decimal
from pathlib import Path

import pytest

from hd.quotation.engine import (
    assemble_project_quotation,
    export_quotation_files,
    run_shanghai_quotation,
)
from hd.quotation.models import (
    CabinetAddonTakeoff,
    CabinetUnitTakeoff,
    ProjectQuotation,
    QuotePillar,
    RateEntry,
    RawTakeoffLine,
    TierPriceTriplet,
)
from hd.quotation.report_html import write_quotation_workbench_html


def _mk_rate(
    key: str,
    pillar: QuotePillar,
    cat: str,
    title: str,
    unit: str,
    std: tuple[float, float, float],
    prm: tuple[float, float, float],
    lux: tuple[float, float, float],
) -> RateEntry:
    return RateEntry(
        rate_key=key,
        pillar=pillar,
        category=cat,
        title=title,
        unit=unit,
        tiers={
            "standard": TierPriceTriplet(labor=std[0], aux=std[1], main=std[2]),
            "premium": TierPriceTriplet(labor=prm[0], aux=prm[1], main=prm[2]),
            "luxury": TierPriceTriplet(labor=lux[0], aux=lux[1], main=lux[2]),
        },
        spec_notes={
            "standard": f"{title}-刚改标配",
            "premium": f"{title}-轻奢老钱选配",
            "luxury": f"{title}-高定奢宅顶配",
        },
    )


def _synthetic_fixture() -> tuple[
    list[tuple[str, str, float]],
    dict[str, RateEntry],
    list[RawTakeoffLine],
    list[CabinetUnitTakeoff],
    list[RawTakeoffLine],
]:
    rooms_meta = [
        ("r_living", "客厅", 38.45),
        ("r_master", "主卧", 22.15),
        ("r_bath", "主卫", 7.40),
    ]
    rates_list = [
        _mk_rate("hs_mep", "hardscape", "水电工程", "全屋水电隐蔽改造", "㎡", (165, 125, 0), (205.5, 155.25, 0), (260, 200, 0)),
        _mk_rate("hs_wall_finish", "hardscape", "墙顶饰面", "干区莱姆石艺术漆墙面", "㎡", (20, 6, 22), (55.3, 22.15, 128.45), (95, 35, 250)),
        _mk_rate("hs_waterproof", "hardscape", "泥瓦防水", "主卫柔性防水含闭水", "㎡", (30, 38, 0), (35, 50, 0), (42, 68, 0)),
        _mk_rate("mm_parquet", "main_material", "地面主材", "蜂蜜橡木人字拼实木复合地板", "㎡", (25, 10, 268), (35, 15, 470.6), (50, 20, 810)),
        _mk_rate("mm_toilet", "main_material", "卫浴洁具", "一体式即热智能马桶", "套", (120, 30, 2530), (150, 40, 4490), (200, 50, 8550)),
        _mk_rate("mw_base_bookcase", "millwork", "定制书柜基价", "开放展示书柜投影基价", "㎡", (180, 70, 930), (260, 110, 1610), (380, 160, 2860)),
        _mk_rate("mw_base_wardrobe", "millwork", "定制衣柜基价", "通顶掩门衣柜投影基价", "㎡", (160, 60, 860), (230, 95, 1455), (340, 140, 2520)),
        _mk_rate("mw_add_fluted_door", "millwork", "特殊门型增项", "半圆格栅门板增项", "㎡", (40, 15, 265), (60, 25, 495), (90, 40, 890)),
        _mk_rate("mw_add_pilaster", "millwork", "木作造型增项", "通顶罗马柱立柱", "根", (120, 40, 520), (180, 60, 940), (260, 90, 1650)),
        _mk_rate("mw_add_shell_back", "millwork", "奢材背板增项", "天然珍珠贝母拼花背板", "㎡", (90, 35, 680), (140, 55, 1385), (210, 80, 2510)),
        _mk_rate("mw_add_brass_rail", "millwork", "金属玻璃增项", "超白玻拉丝黄铜护栏", "m", (55, 20, 245), (85, 30, 465), (125, 45, 810)),
        _mk_rate("mw_add_led_strip", "millwork", "柜内灯光增项", "嵌入式3000K层板LED灯带", "m", (25, 10, 65), (35, 15, 118), (50, 20, 210)),
        _mk_rate("mw_add_blum_drawer", "millwork", "五金功能增项", "百隆托底阻尼抽屉", "只", (30, 10, 240), (40, 15, 425), (60, 20, 720)),
    ]
    rate_card = {r.rate_key: r for r in rates_list}

    hs_lines = [
        RawTakeoffLine(
            line_id="hs_01", pillar="hardscape", room_id="whole_house", room_name="全屋综合工程",
            rate_key="hs_mep", quantity=68.0, unit="㎡", formula="套内总净面积 68.00㎡", source_ids=["whole_house"],
        ),
        RawTakeoffLine(
            line_id="hs_02", pillar="hardscape", room_id="r_living", room_name="客厅",
            rate_key="hs_wall_finish", quantity=47.37, unit="㎡", formula="周长26.4m×高2.48m - 门窗 - 书柜遮挡 = 47.37㎡", source_ids=["r_living"],
        ),
        RawTakeoffLine(
            line_id="mm_01", pillar="main_material", room_id="r_living", room_name="客厅",
            rate_key="mm_parquet", quantity=41.53, unit="㎡", formula="38.45㎡ × 1.08损耗 = 41.53㎡", source_ids=["r_living"],
        ),
        RawTakeoffLine(
            line_id="mm_02", pillar="main_material", room_id="r_master", room_name="主卧",
            rate_key="mm_parquet", quantity=23.92, unit="㎡", formula="22.15㎡ × 1.08损耗 = 23.92㎡", source_ids=["r_master"],
        ),
        RawTakeoffLine(
            line_id="hs_03", pillar="hardscape", room_id="r_bath", room_name="主卫",
            rate_key="hs_waterproof", quantity=15.62, unit="㎡", formula="地面7.40㎡ + 周长翻边 + 淋浴区1.8m高防水 = 15.62㎡", source_ids=["r_bath"],
        ),
        RawTakeoffLine(
            line_id="mm_03", pillar="main_material", room_id="r_bath", room_name="主卫",
            rate_key="mm_toilet", quantity=1.0, unit="套", formula="主卫智能坐便器 1 套", source_ids=["item_wc_01"],
        ),
    ]

    cab_book = CabinetUnitTakeoff(
        item_id="cab_living_book_center",
        name="客厅北墙主书柜",
        room_id="r_living",
        room_name="客厅",
        width_mm=2520.0,
        depth_mm=380.0,
        height_mm=2480.0,
        base_rate_key="mw_base_bookcase",
        projection_kind="vertical_wh",
        projection_area_m2=6.25,
        unfolded_est_m2=15.31,
        projection_formula="2.52m × 2.48m = 6.25㎡",
        elevation_svg_rel="../06_全屋定制柜2D立面展开图/r_living_elevations.svg",
        addons=[
            CabinetAddonTakeoff(rate_key="mw_add_fluted_door", label="半圆格栅门", quantity=2.15, unit="㎡", formula="下柜格栅门 2.15㎡"),
            CabinetAddonTakeoff(rate_key="mw_add_pilaster", label="通顶罗马柱", quantity=2.0, unit="根", formula="左右对称罗马柱 2 根"),
            CabinetAddonTakeoff(rate_key="mw_add_shell_back", label="珍珠贝母背板", quantity=1.86, unit="㎡", formula="中轴展示龛 1.86㎡"),
            CabinetAddonTakeoff(rate_key="mw_add_brass_rail", label="超白玻铜护栏", quantity=4.80, unit="m", formula="4层 × 1.20m = 4.80m"),
            CabinetAddonTakeoff(rate_key="mw_add_led_strip", label="LED层板灯带", quantity=9.60, unit="m", formula="4层 × 2.40m = 9.60m"),
        ],
        factory_sheet_ref={
            "unit_id": "03_M2_客厅北墙主书柜_单品",
            "nested_sheets_1220x2440": 7,
            "utilization_pct": 81.6,
            "board_18_25_m2": 14.82,
            "est_factory_cost_rmb": 4380.50,
        },
    )
    cab_wardrobe = CabinetUnitTakeoff(
        item_id="cab_master_wardrobe",
        name="主卧通顶衣柜",
        room_id="r_master",
        room_name="主卧",
        width_mm=2400.0,
        depth_mm=600.0,
        height_mm=2480.0,
        base_rate_key="mw_base_wardrobe",
        projection_kind="vertical_wh",
        projection_area_m2=5.95,
        unfolded_est_m2=16.96,
        projection_formula="2.40m × 2.48m = 5.95㎡",
        elevation_svg_rel="../06_全屋定制柜2D立面展开图/r_master_elevations.svg",
        addons=[
            CabinetAddonTakeoff(rate_key="mw_add_blum_drawer", label="Blum阻尼抽屉", quantity=3.0, unit="只", formula="内嵌三抽 3 只"),
        ],
        factory_sheet_ref=None,
    )
    cab_units = [cab_book, cab_wardrobe]

    mw_lines: list[RawTakeoffLine] = []
    for cu in cab_units:
        mw_lines.append(
            RawTakeoffLine(
                line_id=f"mw_{cu.item_id}_base", pillar="millwork", room_id=cu.room_id, room_name=cu.room_name,
                rate_key=cu.base_rate_key, custom_title=f"{cu.name} · 投影基价", quantity=cu.projection_area_m2,
                unit="㎡", formula=cu.projection_formula, source_ids=[cu.item_id],
            )
        )
        for idx, ad in enumerate(cu.addons, start=1):
            mw_lines.append(
                RawTakeoffLine(
                    line_id=f"mw_{cu.item_id}_add_{idx}", pillar="millwork", room_id=cu.room_id, room_name=cu.room_name,
                    rate_key=ad.rate_key, custom_title=f"{cu.name} · {ad.label}", quantity=ad.quantity,
                    unit=ad.unit, formula=ad.formula, source_ids=[cu.item_id],
                )
            )
    return rooms_meta, rate_card, hs_lines, cab_units, mw_lines


def test_assemble_project_quotation_exact_cent_invariants_and_tiers() -> None:
    rooms_meta, rate_card, hs_lines, cab_units, mw_lines = _synthetic_fixture()
    net_area = 68.0
    quote = assemble_project_quotation(
        "v1_shanghai_oldmoney",
        "old_money_walnut",
        net_area,
        rooms_meta,
        rate_card,
        hs_lines,
        cab_units,
        mw_lines,
        active_tier="premium",
        management_fee_pct=6.0,
        tax_pct=3.38,
    )

    assert quote.city == "上海"
    assert quote.currency == "CNY"
    assert len(quote.lines) == len(hs_lines) + len(mw_lines)
    assert len(quote.cabinets) == 2

    # 1. Exact cent (0.01 RMB) arithmetic invariants using Decimal
    for ln in quote.lines:
        assert Decimal(str(ln.labor_total)) + Decimal(str(ln.aux_total)) + Decimal(str(ln.main_total)) == Decimal(str(ln.subtotal))

    assert (
        Decimal(str(quote.hardscape_half_pack_total))
        + Decimal(str(quote.main_material_total))
        + Decimal(str(quote.millwork_total))
        == Decimal(str(quote.direct_engineering_total))
    )
    assert Decimal(str(quote.millwork_base_total)) + Decimal(str(quote.millwork_addon_total)) == Decimal(str(quote.millwork_total))
    assert sum(Decimal(str(ln.subtotal)) for ln in quote.lines) == Decimal(str(quote.direct_engineering_total))

    # 2. Room totals preserve room order + whole_house and sum to direct_engineering_total
    assert [r["room_id"] for r in quote.room_totals] == ["r_living", "r_master", "r_bath", "whole_house"]
    assert sum(Decimal(str(r["total"])) for r in quote.room_totals) == Decimal(str(quote.direct_engineering_total))
    assert sum(Decimal(str(r["hardscape"])) for r in quote.room_totals) == Decimal(str(quote.hardscape_half_pack_total))
    assert sum(Decimal(str(r["main_material"])) for r in quote.room_totals) == Decimal(str(quote.main_material_total))
    assert sum(Decimal(str(r["millwork"])) for r in quote.room_totals) == Decimal(str(quote.millwork_total))

    # 3. Cabinet schedule rows match millwork_base_total & millwork_addon_total and format Chinese addon_summary
    book_row, ward_row = quote.cabinets
    assert book_row.addon_summary == "半圆格栅门 + 通顶罗马柱×2 + 珍珠贝母背板 + 超白玻铜护栏 + LED层板灯带"
    assert ward_row.addon_summary == "Blum阻尼抽屉×3"
    assert Decimal(str(book_row.base_cost)) + Decimal(str(ward_row.base_cost)) == Decimal(str(quote.millwork_base_total))
    assert Decimal(str(book_row.addon_cost)) + Decimal(str(ward_row.addon_cost)) == Decimal(str(quote.millwork_addon_total))
    assert Decimal(str(book_row.total_cost)) + Decimal(str(ward_row.total_cost)) == Decimal(str(quote.millwork_total))

    # 4. Management fee, tax, grand total, and 3-tier consistency
    assert Decimal(str(quote.direct_engineering_total)) + Decimal(str(quote.management_fee)) + Decimal(str(quote.tax_amount)) == Decimal(str(quote.grand_total))
    assert set(quote.tier_direct_totals.keys()) == {"standard", "premium", "luxury"}
    t_std = quote.tier_direct_totals["standard"]
    t_prm = quote.tier_direct_totals["premium"]
    t_lux = quote.tier_direct_totals["luxury"]
    assert t_std["direct_total"] < t_prm["direct_total"] < t_lux["direct_total"]
    assert t_std["grand_total"] < t_prm["grand_total"] < t_lux["grand_total"]
    assert t_std["unit_cost_per_m2"] < t_prm["unit_cost_per_m2"] < t_lux["unit_cost_per_m2"]
    assert t_prm["direct_total"] == quote.direct_engineering_total
    assert t_prm["grand_total"] == quote.grand_total

    # Re-assembling at luxury tier matches tier_direct_totals["luxury"] to the exact cent
    quote_lux = assemble_project_quotation(
        "v1_shanghai_oldmoney", "old_money_walnut", net_area, rooms_meta, rate_card,
        hs_lines, cab_units, mw_lines, active_tier="luxury",
    )
    assert quote_lux.direct_engineering_total == t_lux["direct_total"]
    assert quote_lux.grand_total == t_lux["grand_total"]


def test_missing_rate_key_raises_descriptive_key_error() -> None:
    rooms_meta, rate_card, hs_lines, cab_units, mw_lines = _synthetic_fixture()
    bad_line = RawTakeoffLine(
        line_id="bad_99", pillar="hardscape", room_id="r_living", room_name="客厅",
        rate_key="hs_non_existent_key", quantity=5.0, unit="㎡", formula="5.0㎡",
    )
    with pytest.raises(KeyError, match="hs_non_existent_key"):
        assemble_project_quotation(
            "v_err", "walnut", 68.0, rooms_meta, rate_card, [*hs_lines, bad_line], cab_units, mw_lines
        )


def test_export_quotation_files_utf8_sig_csvs_json_and_workbench_html(tmp_path: Path) -> None:
    rooms_meta, rate_card, hs_lines, cab_units, mw_lines = _synthetic_fixture()
    quote = assemble_project_quotation(
        "v1_shanghai_oldmoney", "old_money_walnut", 68.0, rooms_meta, rate_card, hs_lines, cab_units, mw_lines
    )
    res = export_quotation_files(quote, tmp_path / "quote_out")

    json_path = Path(str(res["quote_json"]))
    summary_csv = Path(str(res["summary_csv"]))
    millwork_csv = Path(str(res["millwork_csv"]))
    html_path = Path(str(res["workbench_html"]))

    assert json_path.name == "quotation_shanghai.json"
    assert summary_csv.name == "01_上海硬装主材定制总预算与分空间明细.csv"
    assert millwork_csv.name == "02_全屋定制柜分项报价表_投影加增项.csv"
    assert html_path.name == "上海硬装主材定制报价工作台.html"

    # Round-trip JSON validation
    reloaded = ProjectQuotation.model_validate_json(json_path.read_text(encoding="utf-8"))
    assert reloaded.grand_total == quote.grand_total
    assert len(reloaded.lines) == len(quote.lines)

    # Both CSVs MUST carry UTF-8-SIG BOM for Excel on Mac/Windows
    assert summary_csv.read_bytes().startswith(b"\xef\xbb\xbf")
    assert millwork_csv.read_bytes().startswith(b"\xef\xbb\xbf")

    with summary_csv.open("r", encoding="utf-8-sig", newline="") as fh:
        s_rows = list(csv.reader(fh))
    assert s_rows[0] == [
        "序号", "费用板块", "类别", "所属空间", "项目名称", "单位", "工程量",
        "人工单价(元)", "辅材单价(元)", "主材/产品单价(元)", "综合单价(元)", "合价(元)",
        "几何计算式溯源", "上海工艺与品牌标准",
    ]
    assert all(len(r) == 14 for r in s_rows)
    assert len(s_rows) == 1 + len(quote.lines) + 8
    footer_map = {r[0]: float(r[11]) for r in s_rows[-8:]}
    assert footer_map["汇总-1"] == quote.hardscape_half_pack_total
    assert footer_map["汇总-2"] == quote.main_material_total
    assert footer_map["汇总-3"] == quote.millwork_total
    assert footer_map["汇总-4"] == quote.direct_engineering_total
    assert footer_map["汇总-5"] == quote.management_fee
    assert footer_map["汇总-6"] == quote.tax_amount
    assert footer_map["汇总-7"] == quote.grand_total
    assert footer_map["汇总-8"] == quote.unit_cost_per_m2

    with millwork_csv.open("r", encoding="utf-8-sig", newline="") as fh:
        m_rows = list(csv.reader(fh))
    assert m_rows[0] == [
        "序号", "所属空间", "柜体编号", "柜体名称", "宽×深×高(mm)", "投影面积/延米", "计价算式",
        "投影基价单价(元)", "投影基价小计(元)", "五金灯光奢石工艺增项明细", "增项小计(元)",
        "该柜总价(元)", "预估展开面积(㎡)", "工厂大板拆单核价参考", "对应2D立面图",
    ]
    assert all(len(r) == 15 for r in m_rows)
    assert len(m_rows) == 1 + len(quote.cabinets) + 1
    assert "2520×380×2480" in m_rows[1][4]
    assert "1220×2440大板 7张" in m_rows[1][13]
    assert "工厂底价参考 ¥4380.50" in m_rows[1][13]
    assert float(m_rows[-1][11]) == quote.millwork_total

    # Workbench HTML assertions: zero-CDN, embedded JSON, 3 tiers, 3 tabs, print CSS, live editors, CSV export
    html_text = html_path.read_text(encoding="utf-8")
    assert "http://" not in html_text and "https://" not in html_text
    assert "@media print" in html_text
    assert "品质刚改档 (Standard)" in html_text
    assert "轻奢老钱档 (Premium)" in html_text
    assert "高定奢宅档 (Luxury)" in html_text
    assert "仅看纯半包人工+辅材(剥离主材列)" in html_text
    assert "LOD-350 工厂大板套料拆单底价对照" in html_text
    assert "导出当前调整后报价单 (.csv)" in html_text
    assert "打印 / 导出 PDF" in html_text

    m = re.search(r"const Q = (\{.*?\}), \$ = id =>", html_text, flags=re.DOTALL)
    assert m is not None
    embedded = json.loads(m.group(1))
    assert embedded["variant_id"] == "v1_shanghai_oldmoney"
    assert embedded["grand_total"] == quote.grand_total


def test_workbench_html_escapes_closing_script_tags_safely(tmp_path: Path) -> None:
    rooms_meta, rate_card, hs_lines, cab_units, mw_lines = _synthetic_fixture()
    hs_lines[0].custom_title = "危险测试</script><script>alert(1)</script>"
    quote = assemble_project_quotation(
        "v_xss_guard", "walnut", 68.0, rooms_meta, rate_card, hs_lines, cab_units, mw_lines
    )
    out_html = write_quotation_workbench_html(quote, tmp_path / "safe.html")
    raw_html = out_html.read_text(encoding="utf-8")
    assert raw_html.count("</script>") == 1


def test_run_shanghai_quotation_synthetic_scene_end_to_end(tmp_path: Path) -> None:
    base_dir = tmp_path / "proj" / "base"
    var_dir = tmp_path / "proj" / "variants" / "v1_demo"
    base_dir.mkdir(parents=True)
    var_dir.mkdir(parents=True)

    base_shell = {
        "schema_version": "1.0",
        "unit": "mm",
        "project_name": "synthetic_shanghai_flat",
        "ceiling_height_mm": 2800.0,
        "outer_boundary": [[0, 0], [5000, 0], [5000, 4000], [0, 4000]],
        "walls": [
            {"id": "w_s", "start": [0, 0], "end": [5000, 0], "thickness_mm": 200, "load_bearing": True, "room_ids": ["r_living"]},
            {"id": "w_e", "start": [5000, 0], "end": [5000, 4000], "thickness_mm": 200, "load_bearing": True, "room_ids": ["r_living"]},
            {"id": "w_n", "start": [5000, 4000], "end": [0, 4000], "thickness_mm": 200, "load_bearing": True, "room_ids": ["r_living"]},
            {"id": "w_w", "start": [0, 4000], "end": [0, 0], "thickness_mm": 200, "load_bearing": True, "room_ids": ["r_living"]},
        ],
        "openings": [
            {"id": "op_win", "kind": "window", "wall_id": "w_s", "offset_mm": 1200, "width_mm": 2400, "height_mm": 1500, "sill_mm": 850},
            {"id": "op_entry", "kind": "door", "wall_id": "w_w", "offset_mm": 1500, "width_mm": 1000, "height_mm": 2200, "sill_mm": 0, "swing": "in_left"},
        ],
        "fixed_obstacles": [],
        "rooms": [
            {"id": "r_living", "name": "客厅", "polygon": [[0, 0], [5000, 0], [5000, 4000], [0, 4000]]},
        ],
    }
    (base_dir / "base_shell.json").write_text(json.dumps(base_shell, ensure_ascii=False), encoding="utf-8")

    state = {
        "schema_version": "1.0",
        "variant_id": "v1_demo",
        "base_shell_path": "../../base/base_shell.json",
        "style": {"palette_name": "old_money_walnut"},
        "items": [
            {
                "id": "cab_book_01",
                "name": "客厅满墙书柜",
                "category": "cabinet",
                "room_id": "r_living",
                "size_mm": [2400, 380, 2480],
                "placement": {"mode": "against_wall", "wall_id": "w_n", "align": "center"},
                "lod200": {"door_count": 4, "front_style": "curio_grid", "align_top": "soffit"},
            }
        ],
    }
    state_path = var_dir / "state.json"
    state_path.write_text(json.dumps(state, ensure_ascii=False), encoding="utf-8")

    summary = run_shanghai_quotation(state_path, var_dir / "quotation", tier="premium")
    assert summary["ok"] is True
    assert summary["city"] == "上海"
    assert summary["variant_id"] == "v1_demo"
    assert summary["tier"] == "premium"
    assert summary["net_floor_area_m2"] == 20.0
    assert summary["cabinet_count"] == 1
    assert summary["grand_total"] > summary["direct_total"] > 0
    assert len(json.dumps(summary, ensure_ascii=False, indent=2).splitlines()) <= 22
    assert Path(str(summary["workbench_html"])).is_file()
    assert Path(str(summary["summary_csv"])).is_file()
    assert Path(str(summary["millwork_csv"])).is_file()
    assert Path(str(summary["quote_json"])).is_file()

    # Custom rate override JSON bumps MEP price deterministically
    custom_json = tmp_path / "custom_rates.json"
    custom_json.write_text(
        json.dumps({"hs_mep_plumb_elec": {"tiers": {"premium": {"labor": 300.0, "aux": 200.0, "main": 0.0}}}}, ensure_ascii=False),
        encoding="utf-8",
    )
    summary_ovr = run_shanghai_quotation(
        state_path, var_dir / "quotation_ovr", tier="premium", custom_rates_json=custom_json
    )
    assert float(summary_ovr["hardscape_total"]) > float(summary["hardscape_total"])  # type: ignore[arg-type]
    assert float(summary_ovr["grand_total"]) > float(summary["grand_total"])  # type: ignore[arg-type]

