"""Deterministic multi-tier Shanghai quotation aggregation engine and CSV/JSON/HTML exporters."""

from __future__ import annotations

import csv
import inspect
import json
from collections.abc import Iterable
from pathlib import Path

from hd.quotation.models import (
    CabinetUnitTakeoff, PricedCabinetScheduleRow, PricedLineItem, ProjectQuotation,
    QuotePillar, QuoteTier, RateEntry, RawTakeoffLine, TierPriceTriplet,
)
from hd.quotation.report_html import write_quotation_workbench_html

_ALL_TIERS: tuple[QuoteTier, QuoteTier, QuoteTier] = ("standard", "premium", "luxury")
_PILLAR_CN: dict[QuotePillar, str] = {
    "hardscape": "① 硬装施工基装", "main_material": "② 主材石材门窗洁具", "millwork": "③ 全屋定制木作",
}
_TIER_CN: dict[QuoteTier, str] = {
    "standard": "品质刚改档 (Standard)", "premium": "轻奢老钱档 (Premium)", "luxury": "高定奢宅档 (Luxury)",
}


def _sum_cents(values: Iterable[float]) -> float:
    return round(sum(round(v * 100) for v in values) / 100.0, 2)


def _price_triplet_sub(qty: float, tr: TierPriceTriplet) -> tuple[float, float, float, float]:
    lab, aux, mn = round(qty * tr.labor, 2), round(qty * tr.aux, 2), round(qty * tr.main, 2)
    return lab, aux, mn, _sum_cents((lab, aux, mn))


def _require_rate(rate_card: dict[str, RateEntry], rate_key: str, ctx: str) -> RateEntry:
    if rate_key not in rate_card:
        raise KeyError(f"Missing rate_key '{rate_key}' in Shanghai rate_card ({ctx})")
    entry = rate_card[rate_key]
    for t in _ALL_TIERS:
        if t not in entry.tiers:
            raise KeyError(f"RateEntry '{rate_key}' missing tier '{t}' ({ctx})")
    return entry


def _format_addon_summary(cu: CabinetUnitTakeoff, addon_lines: list[PricedLineItem]) -> str:
    if cu.addons:
        parts: list[str] = []
        for ad in cu.addons:
            is_int = abs(ad.quantity - round(ad.quantity)) < 1e-6
            if "×" in ad.label or ad.unit in ("m", "㎡", "延米") or not is_int or round(ad.quantity) <= 1:
                parts.append(ad.label)
            else:
                parts.append(f"{ad.label}×{round(ad.quantity)}")
        return " + ".join(parts)
    if addon_lines:
        return " + ".join(ln.title for ln in addon_lines)
    return "标准五金含基价内（无额外增项）"


def _format_factory_ref(ref: dict[str, object] | None) -> str:
    if not ref:
        return ""
    if ref.get("summary"):
        return str(ref["summary"])
    chunks: list[str] = []
    sheets = next((ref[k] for k in ("nested_sheets_1220x2440", "total_sheets", "nested_sheet_count", "sheets") if ref.get(k) is not None), None)
    if sheets is not None:
        chunks.append(f"1220×2440大板 {sheets}张")
    util = next((ref[k] for k in ("utilization_pct", "overall_utilization_pct", "sheet_utilization_pct") if ref.get(k) is not None), None)
    if util is not None:
        chunks.append(f"利用率 {util}%")
    bm2 = ref.get("board_18_25_m2") or ref.get("unique_board_types")
    if bm2 is not None:
        chunks.append(f"主材板 {bm2}㎡" if "board_18_25_m2" in ref else f"板件 {bm2}种")
    fcost = next((ref[k] for k in ("est_factory_cost_rmb", "factory_floor_cost", "estimated_factory_cost", "factory_cost_rmb") if ref.get(k) is not None), None)
    if fcost is not None:
        chunks.append(f"工厂底价参考 ¥{float(fcost):.2f}")  # type: ignore[arg-type]
    return " ｜ ".join(chunks) if chunks else " ｜ ".join(f"{k}={v}" for k, v in ref.items())


def assemble_project_quotation(
    variant_id: str, palette_name: str, net_floor_area_m2: float, rooms_meta: list[tuple[str, str, float]],
    rate_card: dict[str, RateEntry], hardscape_lines: list[RawTakeoffLine],
    cab_units: list[CabinetUnitTakeoff], millwork_lines: list[RawTakeoffLine], *,
    active_tier: QuoteTier = "premium", management_fee_pct: float = 6.0, tax_pct: float = 3.38,
    city: str = "上海", profile_name: str = "default", scope_notes: dict[str, list[str]] | None = None,
) -> ProjectQuotation:
    """Aggregate takeoff quantities and 3-tier Shanghai rate card into a deterministic ProjectQuotation."""
    cab_map = {cu.item_id: cu for cu in cab_units}
    for cu in cab_units:
        _require_rate(rate_card, cu.base_rate_key, f"cabinet='{cu.item_id}'")
        for ad in cu.addons:
            _require_rate(rate_card, ad.rate_key, f"cabinet_addon='{cu.item_id}:{ad.label}'")

    tagged_raw: list[tuple[RawTakeoffLine, bool]] = [*((ln, False) for ln in hardscape_lines), *((ln, True) for ln in millwork_lines)]
    priced_lines: list[PricedLineItem] = []
    for raw, is_mw in tagged_raw:
        entry = _require_rate(rate_card, raw.rate_key, f"line_id='{raw.line_id}', room='{raw.room_id}'")
        tr = entry.tiers[active_tier]
        lab_t, aux_t, mn_t, sub = _price_triplet_sub(raw.quantity, tr)
        cab_id = raw.source_ids[0] if (is_mw and raw.source_ids) else None
        is_addon = bool(is_mw and (raw.rate_key.startswith("mw_add_") or (cab_id in cab_map and raw.rate_key != cab_map[cab_id].base_rate_key)))
        priced_lines.append(PricedLineItem(
            line_id=raw.line_id, pillar=raw.pillar, category=entry.category, room_id=raw.room_id, room_name=raw.room_name,
            rate_key=raw.rate_key, title=raw.custom_title or entry.title, unit=raw.unit or entry.unit,
            quantity=raw.quantity, formula=raw.formula, labor_unit=tr.labor, aux_unit=tr.aux, main_unit=tr.main,
            unit_price=tr.unit_total, labor_total=lab_t, aux_total=aux_t, main_total=mn_t, subtotal=sub,
            spec_note=entry.spec_notes.get(active_tier, ""),
            tier_prices={t: tp.model_copy(deep=True) for t, tp in entry.tiers.items()},
            tier_notes=dict(entry.spec_notes), cabinet_id=cab_id, is_addon=is_addon,
        ))

    hs_total = _sum_cents(ln.subtotal for ln in priced_lines if ln.pillar == "hardscape")
    mm_total = _sum_cents(ln.subtotal for ln in priced_lines if ln.pillar == "main_material")
    mw_base = _sum_cents(ln.subtotal for ln in priced_lines if ln.pillar == "millwork" and not ln.is_addon)
    mw_addon = _sum_cents(ln.subtotal for ln in priced_lines if ln.pillar == "millwork" and ln.is_addon)
    mw_total = _sum_cents((mw_base, mw_addon))
    direct_total = _sum_cents((hs_total, mm_total, mw_total))
    mgmt_fee = round(direct_total * management_fee_pct / 100.0, 2)
    tax_amt = round(_sum_cents((direct_total, mgmt_fee)) * tax_pct / 100.0, 2)
    grand_total = _sum_cents((direct_total, mgmt_fee, tax_amt))
    safe_area = max(1.0, float(net_floor_area_m2))
    unit_m2 = round(grand_total / safe_area, 2)

    tier_direct_totals: dict[QuoteTier, dict[str, float]] = {}
    for t in _ALL_TIERS:
        t_hs = _sum_cents(_price_triplet_sub(r.quantity, rate_card[r.rate_key].tiers[t])[3] for r, _ in tagged_raw if r.pillar == "hardscape")
        t_mm = _sum_cents(_price_triplet_sub(r.quantity, rate_card[r.rate_key].tiers[t])[3] for r, _ in tagged_raw if r.pillar == "main_material")
        t_mw = _sum_cents(_price_triplet_sub(r.quantity, rate_card[r.rate_key].tiers[t])[3] for r, _ in tagged_raw if r.pillar == "millwork")
        t_dir = _sum_cents((t_hs, t_mm, t_mw))
        t_mgmt = round(t_dir * management_fee_pct / 100.0, 2)
        t_tax = round(_sum_cents((t_dir, t_mgmt)) * tax_pct / 100.0, 2)
        t_grand = _sum_cents((t_dir, t_mgmt, t_tax))
        tier_direct_totals[t] = {
            "hardscape": t_hs, "main_material": t_mm, "millwork": t_mw, "direct_total": t_dir,
            "management_fee": t_mgmt, "tax_amount": t_tax, "grand_total": t_grand,
            "unit_cost_per_m2": round(t_grand / safe_area, 2),
        }

    cabinets: list[PricedCabinetScheduleRow] = []
    for cu in cab_units:
        clines = [ln for ln in priced_lines if ln.cabinet_id == cu.item_id]
        b_tr = rate_card[cu.base_rate_key].tiers[active_tier]
        if clines:
            b_cost = _sum_cents(ln.subtotal for ln in clines if not ln.is_addon)
            a_cost = _sum_cents(ln.subtotal for ln in clines if ln.is_addon)
        else:
            b_cost = _price_triplet_sub(cu.projection_area_m2, b_tr)[3]
            a_cost = _sum_cents(_price_triplet_sub(ad.quantity, rate_card[ad.rate_key].tiers[active_tier])[3] for ad in cu.addons)
        cabinets.append(PricedCabinetScheduleRow(
            item_id=cu.item_id, name=cu.name, room_id=cu.room_id, room_name=cu.room_name,
            dimensions_mm=(round(cu.width_mm), round(cu.depth_mm), round(cu.height_mm)),
            projection_area_m2=round(cu.projection_area_m2, 3), unfolded_est_m2=round(cu.unfolded_est_m2, 3),
            projection_formula=cu.projection_formula, base_rate_key=cu.base_rate_key, base_unit_price=b_tr.unit_total,
            base_cost=b_cost, addon_cost=a_cost, total_cost=_sum_cents((b_cost, a_cost)),
            addon_summary=_format_addon_summary(cu, [ln for ln in clines if ln.is_addon]),
            elevation_svg_rel=cu.elevation_svg_rel, factory_sheet_ref=cu.factory_sheet_ref,
        ))

    ordered_rooms: list[tuple[str, str, float]] = [(rid, rnm, round(float(ar), 2)) for rid, rnm, ar in rooms_meta]
    seen_rids = {rid for rid, _, _ in ordered_rooms}
    if "whole_house" not in seen_rids:
        wh_name = next((ln.room_name for ln in priced_lines if ln.room_id == "whole_house"), "全屋综合工程")
        ordered_rooms.append(("whole_house", wh_name, 0.0))
        seen_rids.add("whole_house")
    for ln in priced_lines:
        if ln.room_id not in seen_rids:
            ordered_rooms.append((ln.room_id, ln.room_name, 0.0))
            seen_rids.add(ln.room_id)

    room_totals: list[dict[str, object]] = []
    for rid, rnm, rarea in ordered_rooms:
        rhs = _sum_cents(ln.subtotal for ln in priced_lines if ln.room_id == rid and ln.pillar == "hardscape")
        rmm = _sum_cents(ln.subtotal for ln in priced_lines if ln.room_id == rid and ln.pillar == "main_material")
        rmw = _sum_cents(ln.subtotal for ln in priced_lines if ln.room_id == rid and ln.pillar == "millwork")
        room_totals.append({
            "room_id": rid, "room_name": rnm, "area_m2": rarea,
            "hardscape": rhs, "main_material": rmm, "millwork": rmw, "total": _sum_cents((rhs, rmm, rmw)),
        })

    return ProjectQuotation(
        city=city, profile_name=profile_name, variant_id=variant_id, active_tier=active_tier, palette_name=palette_name,
        net_floor_area_m2=round(float(net_floor_area_m2), 2), hardscape_half_pack_total=hs_total,
        main_material_total=mm_total, millwork_base_total=mw_base, millwork_addon_total=mw_addon,
        millwork_total=mw_total, direct_engineering_total=direct_total,
        management_fee_pct=management_fee_pct, management_fee=mgmt_fee, tax_pct=tax_pct, tax_amount=tax_amt,
        grand_total=grand_total, unit_cost_per_m2=unit_m2, scope_notes=scope_notes or {},
        tier_direct_totals=tier_direct_totals, room_totals=room_totals, cabinets=cabinets, lines=priced_lines,
    )


def export_quotation_files(quote: ProjectQuotation, out_dir: Path) -> dict[str, object]:
    """Write Shanghai JSON quotation, dual Excel-ready UTF-8-SIG CSVs, and interactive HTML workbench."""
    out_dir.mkdir(parents=True, exist_ok=True)
    json_path = out_dir / "quotation_shanghai.json"
    json_path.write_text(json.dumps(quote.model_dump(mode="json"), ensure_ascii=False, indent=2), encoding="utf-8")

    summary_csv = out_dir / "01_上海硬装主材定制总预算与分空间明细.csv"
    with summary_csv.open("w", newline="", encoding="utf-8-sig") as fh:
        w = csv.writer(fh)
        w.writerow(["序号", "费用板块", "类别", "所属空间", "项目名称", "单位", "工程量", "人工单价(元)", "辅材单价(元)", "主材/产品单价(元)", "综合单价(元)", "合价(元)", "几何计算式溯源", "上海工艺与品牌标准"])
        for idx, ln in enumerate(quote.lines, start=1):
            w.writerow([idx, _PILLAR_CN[ln.pillar], ln.category, ln.room_name, ln.title, ln.unit, round(ln.quantity, 3), f"{ln.labor_unit:.2f}", f"{ln.aux_unit:.2f}", f"{ln.main_unit:.2f}", f"{ln.unit_price:.2f}", f"{ln.subtotal:.2f}", ln.formula, ln.spec_note])
        t_lbl = _TIER_CN[quote.active_tier]
        w.writerows([
            ["汇总-1", "① 硬装施工基装", "三大板块小计", "全屋汇总", "① 硬装施工基装小计", "项", 1, "", "", "", "", f"{quote.hardscape_half_pack_total:.2f}", "∑ 硬装基装明细合价", t_lbl],
            ["汇总-2", "② 主材石材门窗洁具", "三大板块小计", "全屋汇总", "② 主材石材门窗洁具小计", "项", 1, "", "", "", "", f"{quote.main_material_total:.2f}", "∑ 主材明细合价", t_lbl],
            ["汇总-3", "③ 全屋定制木作", "三大板块小计", "全屋汇总", "③ 全屋定制小计（投影基价+增项）", "项", 1, "", "", "", "", f"{quote.millwork_total:.2f}", f"基价 {quote.millwork_base_total:.2f} + 增项 {quote.millwork_addon_total:.2f}", t_lbl],
            ["汇总-4", "三大板块合计", "直接工程费合计", "全屋汇总", "直接工程费合计（①+②+③）", "项", 1, "", "", "", "", f"{quote.direct_engineering_total:.2f}", "①硬装 + ②主材 + ③定制", "精确到分"],
            ["汇总-5", "工程管理费", "管理与监理", "全屋汇总", f"工程管理费 ({quote.management_fee_pct:.2f}%)", "项", 1, "", "", "", "", f"{quote.management_fee:.2f}", f"直接工程费 × {quote.management_fee_pct}%", "项目经理驻场与成品保护"],
            ["汇总-6", "税金", "增值税及附加", "全屋汇总", f"税金 ({quote.tax_pct:.2f}%)", "项", 1, "", "", "", "", f"{quote.tax_amount:.2f}", f"(直接工程费 + 管理费) × {quote.tax_pct}%", "建筑装饰增值税专/普票"],
            ["汇总-7", "含税总造价", "工程总预算", "全屋汇总", "含税工程总造价 (CNY)", "项", 1, "", "", "", "", f"{quote.grand_total:.2f}", "直接工程费 + 工程管理费 + 税金", f"{quote.city} · {t_lbl}"],
            ["汇总-8", "套内单方造价", "经济技术指标", "全屋汇总", "套内单方造价 (元/㎡)", "元/㎡", f"{quote.net_floor_area_m2:.2f}", "", "", "", "", f"{quote.unit_cost_per_m2:.2f}", f"含税总造价 ÷ {quote.net_floor_area_m2:.2f}㎡", "含硬装+主材+全屋定制"],
        ])

    millwork_csv = out_dir / "02_全屋定制柜分项报价表_投影加增项.csv"
    with millwork_csv.open("w", newline="", encoding="utf-8-sig") as fh:
        mw = csv.writer(fh)
        mw.writerow(["序号", "所属空间", "柜体编号", "柜体名称", "宽×深×高(mm)", "投影面积/延米", "计价算式", "投影基价单价(元)", "投影基价小计(元)", "五金灯光奢石工艺增项明细", "增项小计(元)", "该柜总价(元)", "预估展开面积(㎡)", "工厂大板拆单核价参考", "对应2D立面图"])
        for idx, cab in enumerate(quote.cabinets, start=1):
            wdh = f"{cab.dimensions_mm[0]}×{cab.dimensions_mm[1]}×{cab.dimensions_mm[2]}"
            mw.writerow([idx, cab.room_name, cab.item_id, cab.name, wdh, f"{cab.projection_area_m2:.2f}", cab.projection_formula, f"{cab.base_unit_price:.2f}", f"{cab.base_cost:.2f}", cab.addon_summary, f"{cab.addon_cost:.2f}", f"{cab.total_cost:.2f}", f"{cab.unfolded_est_m2:.2f}", _format_factory_ref(cab.factory_sheet_ref), cab.elevation_svg_rel or ""])
        mw.writerow(["合计", "全屋定制汇总", "-", f"共 {len(quote.cabinets)} 组定制柜", "-", f"{sum(c.projection_area_m2 for c in quote.cabinets):.2f}", "∑ 全屋定制柜", "-", f"{quote.millwork_base_total:.2f}", "五金+灯光+奢石+特殊门型增项合计", f"{quote.millwork_addon_total:.2f}", f"{quote.millwork_total:.2f}", f"{sum(c.unfolded_est_m2 for c in quote.cabinets):.2f}", "", ""])

    html_path = write_quotation_workbench_html(quote, out_dir / "上海硬装主材定制报价工作台.html")
    return {"out_dir": str(out_dir), "quote_json": str(json_path), "summary_csv": str(summary_csv), "millwork_csv": str(millwork_csv), "workbench_html": str(html_path)}


def run_shanghai_quotation(
    state_path: Path, out_dir: Path, *, tier: QuoteTier | None = "premium",
    custom_rates_json: Path | None = None, profile_json: Path | None = None,
    management_fee_pct: float | None = 6.0, tax_pct: float | None = 3.38,
) -> dict[str, object]:
    """End-to-end universal/Shanghai quotation runner: solve scene -> takeoff -> profile/rates -> CSV/JSON/HTML."""
    from shapely.geometry import Polygon

    from hd.quotation.millwork_takeoff import compute_millwork_takeoff
    from hd.quotation.profile import load_quote_profile, load_universal_rate_card
    from hd.quotation.profile_adjust import apply_discount_to_rate_card, apply_profile_to_takeoff
    from hd.quotation.takeoff import compute_hardscape_and_material_takeoff
    from hd.spatial.solver import load_scene, solve_scene

    scene = solve_scene(load_scene(state_path.resolve()))
    rate_card, card_meta = load_universal_rate_card(custom_rates_json)
    hs_lines = compute_hardscape_and_material_takeoff(scene)
    cab_units, mw_lines = compute_millwork_takeoff(scene)

    city, prof_name, scope_notes = str(card_meta.get("region") or "上海"), "default", {}
    eff_tier: QuoteTier = tier or "premium"
    eff_mgmt = 6.0 if management_fee_pct is None else management_fee_pct
    eff_tax = 3.38 if tax_pct is None else tax_pct

    if profile_json is not None:
        prof = load_quote_profile(profile_json)
        prof_name = prof.profile_name
        city = str(card_meta.get("region") or prof.commercial_terms.region or "上海")
        if tier is None and prof.commercial_terms.active_tier is not None:
            eff_tier = prof.commercial_terms.active_tier
        if management_fee_pct is None and prof.commercial_terms.management_fee_pct is not None:
            eff_mgmt = prof.commercial_terms.management_fee_pct
        if tax_pct is None and prof.commercial_terms.tax_pct is not None:
            eff_tax = prof.commercial_terms.tax_pct
        rate_card = apply_discount_to_rate_card(rate_card, prof.commercial_terms.discount_factor)
        hs_lines, cab_units, mw_lines, scope_notes = apply_profile_to_takeoff(scene, hs_lines, cab_units, mw_lines, rate_card, prof)

    if scene.base_shell.underlay_meta and scene.base_shell.underlay_meta.quality_grade == "estimated_scale":
        scope_notes.setdefault("scale_warning", []).append("当前户型底图为无尺寸估算比例（estimated_scale），本预算仅作前期参考，开工前须现场复尺")
    rooms_meta = [(r.id, r.name, round(Polygon(r.polygon).area / 1_000_000.0, 2)) for r in scene.rooms]
    net_area = round(sum(a for _, _, a in rooms_meta), 2)
    quote = assemble_project_quotation(
        scene.variant.variant_id, scene.variant.style.palette_name, net_area, rooms_meta,
        rate_card, hs_lines, cab_units, mw_lines,
        active_tier=eff_tier, management_fee_pct=eff_mgmt, tax_pct=eff_tax,
        city=city, profile_name=prof_name, scope_notes=scope_notes,
    )
    files = export_quotation_files(quote, out_dir.resolve())
    return {
        "ok": True, "city": quote.city, "profile": quote.profile_name, "variant_id": quote.variant_id, "tier": quote.active_tier,
        "net_floor_area_m2": quote.net_floor_area_m2, "hardscape_total": quote.hardscape_half_pack_total,
        "main_material_total": quote.main_material_total, "millwork_total": quote.millwork_total,
        "direct_total": quote.direct_engineering_total, "grand_total": quote.grand_total,
        "unit_cost_per_m2": quote.unit_cost_per_m2, "line_count": len(quote.lines),
        "cabinet_count": len(quote.cabinets), "out_dir": files["out_dir"],
        "workbench_html": files["workbench_html"], "summary_csv": files["summary_csv"],
        "millwork_csv": files["millwork_csv"], "quote_json": files["quote_json"],
    }


run_project_quotation = run_shanghai_quotation
