"""Structured MEP quantity takeoff driven by VariantState.mep (with area fallback)."""

from __future__ import annotations

from hd.quotation.models import RateEntry, RawTakeoffLine
from hd.spatial.solver import ResolvedScene

_SWITCH_KINDS = {"switch1", "switch2", "switch3", "dimmer"}
_STD_SOCK_KINDS = {"socket", "socket_usb", "socket_floor"}
_WP_SOCK_KINDS = {"socket_wp"}
_HEAVY_SOCK_KINDS = {"socket_16a", "socket_ac", "socket_hood", "socket_ev"}
_WEAK_PORT_KINDS = {"net", "tv", "smoke"}
_PLUMB_KINDS = {"cold", "hot", "drain", "water_in", "gas"}


def _append_line(
    lines: list[RawTakeoffLine],
    card: dict[str, RateEntry],
    room_id: str,
    room_name: str,
    key: str,
    qty: float,
    formula: str,
    source_ids: list[str],
) -> None:
    if (q := round(float(qty), 2)) <= 0.001:
        return
    ent = card[key]
    lines.append(
        RawTakeoffLine(
            line_id=f"tk_{len(lines) + 1:03d}_{room_id}_{key}",
            pillar=ent.pillar,
            room_id=room_id,
            room_name=room_name,
            rate_key=key,
            quantity=q,
            unit=ent.unit,
            formula=formula,
            source_ids=list(dict.fromkeys(source_ids)),
        )
    )


def emit_structured_mep_takeoff(
    lines: list[RawTakeoffLine],
    card: dict[str, RateEntry],
    scene: ResolvedScene,
    total_area_m2: float,
    all_room_ids: list[str],
) -> bool:
    """Emit MEP hardscape & panel takeoff lines from VariantState.mep; return False to use fallback."""
    mep = scene.variant.mep
    if mep is None or not mep.points:
        return False

    wh_id, wh_name = "whole_house", "全屋公共与隐蔽工程"
    pts = mep.points
    sw_cnt = sum(1 for p in pts if p.kind in _SWITCH_KINDS)
    std_cnt = sum(1 for p in pts if p.kind in _STD_SOCK_KINDS)
    wp_cnt = sum(1 for p in pts if p.kind in _WP_SOCK_KINDS)
    hvy_cnt = sum(1 for p in pts if p.kind in _HEAVY_SOCK_KINDS)
    wk_cnt = sum(1 for p in pts if p.kind in _WEAK_PORT_KINDS)
    plumb_cnt = sum(1 for p in pts if p.kind in _PLUMB_KINDS)
    panel_pts = sw_cnt + std_cnt + wp_cnt + hvy_cnt + wk_cnt

    cir_cnt = len(mep.circuits)
    cir_desc = ", ".join(f"{c.id}({c.wire_spec})" for c in mep.circuits[:6])
    cir_tail = f" 等{cir_cnt}路" if cir_cnt > 6 else ""
    mep_fml = (
        f"全屋套内净面积 {total_area_m2:.2f}㎡（按实配水电：{cir_cnt}回路[{cir_desc}{cir_tail}]，"
        f"电气点位{panel_pts}个 + 给排水{plumb_cnt}点）"
    )
    _append_line(lines, card, wh_id, wh_name, "hs_mep_plumb_elec", total_area_m2, mep_fml, [p.id for p in pts])

    if panel_pts > 0:
        parts = [
            f"{lbl}{cnt}"
            for lbl, cnt in (
                ("开关", sw_cnt),
                ("五孔/USB", std_cnt),
                ("防水插", wp_cnt),
                ("大功率/空调/烟机", hvy_cnt),
                ("弱电/烟感", wk_cnt),
            )
            if cnt > 0
        ]
        pkg_fml = f"按 VariantState.mep 实测点位：{' + '.join(parts)} = {panel_pts}点位"
        panel_ids = [
            p.id
            for p in pts
            if p.kind in (_SWITCH_KINDS | _STD_SOCK_KINDS | _WP_SOCK_KINDS | _HEAVY_SOCK_KINDS | _WEAK_PORT_KINDS)
        ]
        _append_line(lines, card, wh_id, wh_name, "mm_switch_socket_pkg", float(panel_pts), pkg_fml, panel_ids)
    return True
