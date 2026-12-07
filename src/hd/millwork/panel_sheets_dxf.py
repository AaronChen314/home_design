"""Factory 1:1 millimeter AutoCAD R2018 CNC single-panel & 1220x2440 nesting DXF/DWG exporter."""

from __future__ import annotations

import math
from pathlib import Path

import ezdxf

from hd.exporters.dwg_sheets import convert_dxf_to_dwg
from hd.millwork.panel_spec import CompiledPanelPackage, MachinedBoardType, NestedMasterSheet

CNC_LAYERS: dict[str, tuple[int, str | None]] = {
    "CNC-OUTLINE": (7, None),
    "CNC-EDGEBAND": (5, None),
    "CNC-GROOVE-LED": (1, "DASHED"),
    "CNC-GROOVE-BACK": (30, "DASHED"),
    "CNC-DRILL-35MM": (3, None),
    "CNC-DRILL-CAM5": (4, None),
    "CNC-NEST-SHEET": (8, None),
    "CNC-ANNO": (2, None),
}


def _rect(msp, x0: float, y0: float, x1: float, y1: float, layer: str) -> None:
    msp.add_lwpolyline([(x0, y0), (x1, y0), (x1, y1), (x0, y1)], close=True, dxfattribs={"layer": layer})


def _dim_h(msp, x0: float, x1: float, y: float, label: str, ref_y: float) -> None:
    if abs(x1 - x0) < 1.0:
        return
    ey = y - 24.0 if y < ref_y else y + 24.0
    for px in (x0, x1):
        msp.add_line((px, ref_y), (px, ey), dxfattribs={"layer": "CNC-ANNO"})
        msp.add_line((px - 18.0, y - 18.0), (px + 18.0, y + 18.0), dxfattribs={"layer": "CNC-ANNO"})
    msp.add_line((x0, y), (x1, y), dxfattribs={"layer": "CNC-ANNO"})
    msp.add_text(label, height=36.0, dxfattribs={"layer": "CNC-ANNO", "insert": ((x0 + x1) / 2.0 - len(label) * 11.0, y + 14.0)})


def _dim_v(msp, x: float, y0: float, y1: float, label: str, ref_x: float) -> None:
    if abs(y1 - y0) < 1.0:
        return
    ex = x - 24.0 if x < ref_x else x + 24.0
    for py in (y0, y1):
        msp.add_line((ref_x, py), (ex, py), dxfattribs={"layer": "CNC-ANNO"})
        msp.add_line((x - 18.0, py - 18.0), (x + 18.0, py + 18.0), dxfattribs={"layer": "CNC-ANNO"})
    msp.add_line((x, y0), (x, y1), dxfattribs={"layer": "CNC-ANNO"})
    msp.add_text(label, height=36.0, dxfattribs={"layer": "CNC-ANNO", "rotation": 90.0, "insert": (x - 14.0, (y0 + y1) / 2.0 - len(label) * 11.0)})


def _edge_summary(bt: MachinedBoardType) -> str:
    sides = [k for k, v in (("上", bt.edges.top_mm), ("下", bt.edges.bottom_mm), ("左", bt.edges.left_mm), ("右", bt.edges.right_mm)) if v >= 1.0]
    base = "四边1.0PUR" if len(sides) == 4 else (f"{''.join(sides)}边PUR" if sides else "免封边")
    return f"{base}({bt.edges.code})" if bt.edges.code else base


def _draw_single_board_1to1(msp, bt: MachinedBoardType, ox: float, oy: float) -> None:
    l_mm, w_mm = bt.length_mm, bt.width_mm
    _rect(msp, ox, oy, ox + l_mm, oy + w_mm, "CNC-OUTLINE")

    off = 6.0
    if bt.edges.top_mm >= 1.0:
        msp.add_line((ox, oy + w_mm + off), (ox + l_mm, oy + w_mm + off), dxfattribs={"layer": "CNC-EDGEBAND"})
    if bt.edges.bottom_mm >= 1.0:
        msp.add_line((ox, oy - off), (ox + l_mm, oy - off), dxfattribs={"layer": "CNC-EDGEBAND"})
    if bt.edges.left_mm >= 1.0:
        msp.add_line((ox - off, oy), (ox - off, oy + w_mm), dxfattribs={"layer": "CNC-EDGEBAND"})
    if bt.edges.right_mm >= 1.0:
        msp.add_line((ox + l_mm + off, oy), (ox + l_mm + off, oy + w_mm), dxfattribs={"layer": "CNC-EDGEBAND"})

    for g in bt.grooves:
        if g.kind == "flute_array":
            xa, xb = ox + min(g.x0_mm, g.x1_mm), ox + max(g.x0_mm, g.x1_mm)
            ya, yb = oy + min(g.y0_mm, g.y1_mm), oy + max(g.y0_mm, g.y1_mm)
            pitch = max(18.0, g.groove_width_mm * 1.5)
            for k in range(1, max(1, int((xb - xa) // pitch)) + 1):
                xk = xa + k * pitch
                if xk < xb - 2.0:
                    msp.add_line((xk, ya), (xk, yb), dxfattribs={"layer": "CNC-ANNO"})
            continue
        glayer = "CNC-GROOVE-LED" if g.kind == "led_slot" else "CNC-GROOVE-BACK"
        hw = max(1.0, g.groove_width_mm) / 2.0
        if abs(g.x1_mm - g.x0_mm) >= abs(g.y1_mm - g.y0_mm):
            xa, xb = ox + min(g.x0_mm, g.x1_mm), ox + max(g.x0_mm, g.x1_mm)
            ym = oy + (g.y0_mm + g.y1_mm) / 2.0
            _rect(msp, xa, ym - hw, xb, ym + hw, glayer)
            msp.add_line((xa, ym), (xb, ym), dxfattribs={"layer": glayer})
        else:
            ya, yb = oy + min(g.y0_mm, g.y1_mm), oy + max(g.y0_mm, g.y1_mm)
            xm = ox + (g.x0_mm + g.x1_mm) / 2.0
            _rect(msp, xm - hw, ya, xm + hw, yb, glayer)
            msp.add_line((xm, ya), (xm, yb), dxfattribs={"layer": glayer})

    for h in bt.holes:
        hlayer = "CNC-DRILL-35MM" if h.kind == "hinge_cup_35" else "CNC-DRILL-CAM5"
        rad = max(0.5, h.diam_mm / 2.0)
        cx, cy = ox + h.x_mm, oy + h.y_mm
        msp.add_circle((cx, cy), radius=rad, dxfattribs={"layer": hlayer})
        cr = rad + 5.0
        msp.add_line((cx - cr, cy), (cx + cr, cy), dxfattribs={"layer": hlayer})
        msp.add_line((cx, cy - cr), (cx, cy + cr), dxfattribs={"layer": hlayer})

    if "glass" not in bt.material.lower():
        mx, my = ox + l_mm / 2.0, oy + w_mm / 2.0
        if bt.grain_along_length:
            al = min(180.0, max(40.0, l_mm * 0.25))
            msp.add_line((mx - al / 2.0, my), (mx + al / 2.0, my), dxfattribs={"layer": "CNC-ANNO"})
            msp.add_lwpolyline([(mx + al / 2.0 - 16.0, my + 8.0), (mx + al / 2.0, my), (mx + al / 2.0 - 16.0, my - 8.0)], dxfattribs={"layer": "CNC-ANNO"})
        else:
            al = min(160.0, max(36.0, w_mm * 0.25))
            msp.add_line((mx, my - al / 2.0), (mx, my + al / 2.0), dxfattribs={"layer": "CNC-ANNO"})
            msp.add_lwpolyline([(mx - 8.0, my + al / 2.0 - 16.0), (mx, my + al / 2.0), (mx + 8.0, my + al / 2.0 - 16.0)], dxfattribs={"layer": "CNC-ANNO"})

    msp.add_text(
        f"{bt.board_type_id} {bt.name} x{bt.quantity}件 | {bt.material_label}",
        height=40.0,
        dxfattribs={"layer": "CNC-ANNO", "insert": (ox, oy + w_mm + 88.0)},
    )
    msp.add_text(
        f"开料 {l_mm:.0f}x{w_mm:.0f}x{bt.thick_mm:.0f}mm ({bt.unit_area_m2:.2f}m2) | 封边:{_edge_summary(bt)}",
        height=28.0,
        dxfattribs={"layer": "CNC-ANNO", "insert": (ox, oy + w_mm + 36.0)},
    )
    _dim_h(msp, ox, ox + l_mm, oy - 78.0, f"{l_mm:.0f}", ref_y=oy - 12.0)
    _dim_v(msp, ox - 78.0, oy, oy + w_mm, f"{w_mm:.0f}", ref_x=ox - 12.0)


def _draw_nested_sheet_1to1(msp, sh: NestedMasterSheet, sx: float, sy: float) -> None:
    sl, sw, tr = sh.sheet_length_mm, sh.sheet_width_mm, sh.trim_mm
    _rect(msp, sx, sy, sx + sl, sy + sw, "CNC-NEST-SHEET")
    if tr > 0.0 and sl > 2 * tr and sw > 2 * tr:
        _rect(msp, sx + tr, sy + tr, sx + sl - tr, sy + sw - tr, "CNC-NEST-SHEET")

    msp.add_text(
        f"{sh.sheet_id} | {sh.material_label} ({sh.thick_mm:.0f}mm厚) — {sl:.0f}x{sw:.0f}mm | 利用率 {sh.utilization_pct:.1f}% ({len(sh.placements)}件)",
        height=44.0,
        dxfattribs={"layer": "CNC-ANNO", "insert": (sx, sy + sw + 52.0)},
    )
    _dim_h(msp, sx, sx + sl, sy - 85.0, f"{sl:.0f}", ref_y=sy - 12.0)
    _dim_v(msp, sx - 85.0, sy, sy + sw, f"{sw:.0f}", ref_x=sx - 12.0)

    for pl in sh.placements:
        px0, py0 = sx + pl.x_mm, sy + pl.y_mm
        _rect(msp, px0, py0, px0 + pl.w_mm, py0 + pl.h_mm, "CNC-OUTLINE")
        tag = f"{pl.board_type_id} {pl.w_mm:.0f}x{pl.h_mm:.0f}"
        rot = pl.h_mm > pl.w_mm * 1.4 and pl.w_mm < 190.0
        span_short = pl.w_mm if rot else pl.h_mm
        span_long = pl.h_mm if rot else pl.w_mm
        th = min(34.0, max(12.0, span_short * 0.28, min(34.0, span_long / max(6.0, len(tag) * 0.8))))
        th = min(th, span_short * 0.48)
        cx, cy = px0 + pl.w_mm / 2.0, py0 + pl.h_mm / 2.0
        if rot:
            msp.add_text(tag, height=th, dxfattribs={"layer": "CNC-ANNO", "rotation": 90.0, "insert": (cx + th * 0.35, cy - len(tag) * th * 0.30)})
        else:
            msp.add_text(tag, height=th, dxfattribs={"layer": "CNC-ANNO", "insert": (cx - len(tag) * th * 0.30, cy - th * 0.35)})


def export_panel_drawings_dxf(pkg: CompiledPanelPackage, out_dxf: Path) -> dict[str, object]:
    """Export 1:1 millimeter CNC single-panel machining & 1220x2440 sheet nesting AutoCAD R2018 DXF (+ DWG)."""
    out_dxf = Path(out_dxf)
    out_dxf.parent.mkdir(parents=True, exist_ok=True)
    doc = ezdxf.new("R2018")
    doc.units = ezdxf.units.MM
    if "DASHED" not in doc.linetypes:
        doc.linetypes.add("DASHED", pattern=[0.6, 0.4, -0.2])
    for lname, (col, ltype) in CNC_LAYERS.items():
        if lname not in doc.layers:
            attrs: dict[str, object] = {"color": col}
            if ltype:
                attrs["linetype"] = ltype
            doc.layers.add(lname, **attrs)

    msp = doc.modelspace()
    cols_l = 3
    rows_l = max(1, math.ceil(max(1, len(pkg.board_types)) / cols_l))
    max_bl = max((b.length_mm for b in pkg.board_types), default=1200.0)
    max_bw = max((b.width_mm for b in pkg.board_types), default=600.0)
    pitch_lx, pitch_ly = max_bl + 620.0, max_bw + 520.0

    for idx, bt in enumerate(pkg.board_types):
        ox = (idx % cols_l) * pitch_lx
        oy = (rows_l - 1 - (idx // cols_l)) * pitch_ly
        _draw_single_board_1to1(msp, bt, ox, oy)

    left_top_y = rows_l * pitch_ly + 140.0
    msp.add_text(
        f"01_木作拆单分件加工孔槽大样图 (SCALE 1:1 mm) — {pkg.title} | 总件数 {pkg.total_cut_parts}件 / 归并 {pkg.unique_board_types}种",
        height=78.0,
        dxfattribs={"layer": "CNC-ANNO", "insert": (0.0, left_top_y)},
    )

    nest_x0 = cols_l * pitch_lx + 1100.0
    cols_r = 2
    rows_r = max(1, math.ceil(max(1, len(pkg.nested_sheets)) / cols_r))
    max_sl = max((s.sheet_length_mm for s in pkg.nested_sheets), default=2440.0)
    max_sw = max((s.sheet_width_mm for s in pkg.nested_sheets), default=1220.0)
    pitch_rx, pitch_ry = max_sl + 620.0, max_sw + 520.0

    for s_idx, sh in enumerate(pkg.nested_sheets):
        sx = nest_x0 + (s_idx % cols_r) * pitch_rx
        sy = (rows_r - 1 - (s_idx // cols_r)) * pitch_ry
        _draw_nested_sheet_1to1(msp, sh, sx, sy)

    right_top_y = max(left_top_y, rows_r * pitch_ry + 140.0)
    msp.add_text(
        f"02_1220x2440标准大板开料套料排版图 (SCALE 1:1 mm) — 用板 {pkg.total_sheets}张 | 综合利用率 {pkg.overall_utilization_pct:.1f}%",
        height=78.0,
        dxfattribs={"layer": "CNC-ANNO", "insert": (nest_x0, right_top_y)},
    )

    total_max_x = nest_x0 + cols_r * pitch_rx + 250.0
    total_max_y = max(left_top_y, right_top_y) + 280.0
    _rect(msp, -380.0, -360.0, total_max_x, total_max_y, "CNC-NEST-SHEET")

    doc.saveas(str(out_dxf))
    dwg_path = convert_dxf_to_dwg(out_dxf, out_dxf.parent, log_name=f"dxf2dwg_{out_dxf.stem}.log")
    return {
        "ok": True,
        "unit_id": pkg.unit_id,
        "dxf_path": str(out_dxf),
        "dwg_path": str(dwg_path) if dwg_path else None,
        "layers": list(CNC_LAYERS.keys()),
        "unique_board_types": len(pkg.board_types),
        "total_sheets": len(pkg.nested_sheets),
    }
