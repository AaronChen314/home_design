"""Architect-grade 4-in-1 custom millwork AutoCAD R2018 DXF/DWG exporter (1:1 mm)."""

from __future__ import annotations

from pathlib import Path

import ezdxf

from hd.exporters.dwg_sheets import convert_dxf_to_dwg
from hd.millwork.shop_drawing_svg import ROLE_Z, _extract_mep
from hd.millwork.spec import CompiledMillwork, PanelPart

VIEW_TITLES = ["01_正面闭门立面", "02_去门内构水电立面", "03_1-1水平横剖图", "04_A-A垂直纵剖图"]
MILLWORK_LAYERS: dict[str, tuple[int, str | None]] = {
    "MW-FRAME": (7, None), "MW-CARCASS": (4, None), "MW-WRAP": (2, None), "MW-BACK": (8, None),
    "MW-DOOR": (3, None), "MW-LED-MEP": (1, "DASHED"), "MW-GLASS": (5, None), "MW-DIM": (6, None),
}


def _part_layer(p: PanelPart) -> str:
    if p.role == "back_panel":
        return "MW-BACK"
    if p.role in {"wrap_pilaster", "wrap_trim", "ledge", "brass_rail"}:
        return "MW-WRAP"
    if p.role in {"door_front", "flute_slat"}:
        return "MW-DOOR"
    if p.role == "glass_shelf":
        return "MW-GLASS"
    if p.role in {"led_channel", "hinge_hw", "power_box"}:
        return "MW-LED-MEP"
    return "MW-CARCASS"


def _box(msp, x0: float, y0: float, x1: float, y1: float, layer: str) -> None:
    msp.add_lwpolyline([(x0, y0), (x1, y0), (x1, y1), (x0, y1)], close=True, dxfattribs={"layer": layer})


def _dim_h(msp, x0: float, x1: float, y: float, label: str, ref_y: float | None = None) -> None:
    if abs(x1 - x0) < 1.0:
        return
    if ref_y is not None:
        ey = y - 40.0 if y < ref_y else y + 40.0
        for px in (x0, x1):
            msp.add_line((px, ref_y), (px, ey), dxfattribs={"layer": "MW-DIM"})
    msp.add_line((x0, y), (x1, y), dxfattribs={"layer": "MW-DIM"})
    for px in (x0, x1):
        msp.add_line((px - 28.0, y - 28.0), (px + 28.0, y + 28.0), dxfattribs={"layer": "MW-DIM"})
    msp.add_text(label, height=58.0, dxfattribs={"layer": "MW-DIM", "insert": ((x0 + x1) / 2.0 - len(label) * 18.0, y + 20.0)})


def _dim_v(msp, x: float, y0: float, y1: float, label: str, ref_x: float | None = None) -> None:
    if abs(y1 - y0) < 1.0:
        return
    if ref_x is not None:
        ex = x - 40.0 if x < ref_x else x + 40.0
        for py in (y0, y1):
            msp.add_line((ref_x, py), (ex, py), dxfattribs={"layer": "MW-DIM"})
    msp.add_line((x, y0), (x, y1), dxfattribs={"layer": "MW-DIM"})
    for py in (y0, y1):
        msp.add_line((x - 28.0, py - 28.0), (x + 28.0, py + 28.0), dxfattribs={"layer": "MW-DIM"})
    msp.add_text(label, height=58.0, dxfattribs={"layer": "MW-DIM", "rotation": 90.0, "insert": (x - 20.0, (y0 + y1) / 2.0 - len(label) * 18.0)})


def _draw_cad_elev(msp, compiled: CompiledMillwork, ox: float, oy: float, title: str, *, internal: bool, x_sec: float, z_plan: float) -> None:
    spec = compiled.spec
    w_mm, _, h_mm = spec.overall_mm
    tx = lambda xm: ox + xm + w_mm / 2.0  # noqa: E731
    tz = lambda zm: oy + zm  # noqa: E731
    msp.add_line((ox - 120.0, oy), (ox + w_mm + 140.0, oy), dxfattribs={"layer": "MW-FRAME"})
    msp.add_line((ox - 120.0, oy + h_mm), (ox + w_mm + 140.0, oy + h_mm), dxfattribs={"layer": "MW-FRAME"})
    msp.add_text(title, height=92.0, dxfattribs={"layer": "MW-FRAME", "insert": (ox, oy - 420.0)})

    parts = sorted(
        [p for p in compiled.parts if (p.layer_group != "fronts" if internal else p.role not in {"hinge_hw", "power_box", "led_channel"})],
        key=lambda p: (round(p.center_mm[1] + p.size_mm[1] * 0.5, 2), ROLE_Z.get(p.role, 5)),
    )
    has_flutes = any(p.role == "flute_slat" for p in parts)
    doors = sorted([p for p in parts if p.role == "door_front"], key=lambda d: (d.module_id, d.center_mm[0]))
    door_idx = {id(d): idx for idx, d in enumerate(doors)}

    for p in parts:
        cx, _, cz = p.center_mm
        pw, _, ph = p.size_mm
        x0, x1, z0, z1 = tx(cx - pw / 2.0), tx(cx + pw / 2.0), tz(cz - ph / 2.0), tz(cz + ph / 2.0)
        lay = _part_layer(p)
        if p.role == "flute_slat":
            msp.add_line(((x0 + x1) / 2.0, z0), ((x0 + x1) / 2.0, z1), dxfattribs={"layer": lay})
        elif p.role == "led_channel":
            msp.add_line((x0, (z0 + z1) / 2.0), (x1, (z0 + z1) / 2.0), dxfattribs={"layer": lay})
        elif p.role == "hinge_hw":
            hx, hz = (x0 + x1) / 2.0, (z0 + z1) / 2.0
            msp.add_circle((hx, hz), radius=17.5, dxfattribs={"layer": lay})
            msp.add_line((hx - 24.0, hz), (hx + 24.0, hz), dxfattribs={"layer": lay})
            msp.add_line((hx, hz - 24.0), (hx, hz + 24.0), dxfattribs={"layer": lay})
        else:
            _box(msp, x0, z0, x1, z1, lay)
            if p.role == "wrap_pilaster":
                for f in (0.25, 0.5, 0.75):
                    msp.add_line((x0 + pw * f, z0), (x0 + pw * f, z1), dxfattribs={"layer": lay})
            elif p.role == "door_front":
                if not has_flutes:
                    for k in range(1, int(pw // 24.0)):
                        msp.add_line((x0 + k * 24.0, z0), (x0 + k * 24.0, z1), dxfattribs={"layer": lay})
                hx, lx = (x0, x1) if door_idx.get(id(p), 0) % 2 == 0 else (x1, x0)
                msp.add_lwpolyline([(hx, z1), (lx, (z0 + z1) / 2.0), (hx, z0)], dxfattribs={"layer": "MW-DIM"})

    if not internal:
        low_h = spec.modules[0].lower.height_mm
        z_stops = [0.0, *([spec.toe_kick_mm] if spec.toe_kick_mm > 0 else []), *([spec.toe_kick_mm + low_h] if 0 < low_h and spec.toe_kick_mm + low_h < h_mm - 40 else []), h_mm]
        for za, zb in zip(z_stops, z_stops[1:]):
            _dim_v(msp, ox - 160.0, tz(za), tz(zb), f"{round(zb - za)}", ref_x=ox - 20.0)
        _dim_v(msp, ox - 310.0, oy, oy + h_mm, f"{round(h_mm)}", ref_x=ox - 20.0)
        _dim_h(msp, ox, ox + w_mm, oy - 190.0, f"{round(w_mm)}", ref_y=oy - 20.0)
        msp.add_line((tx(x_sec), oy - 95.0), (tx(x_sec), oy + h_mm + 95.0), dxfattribs={"layer": "MW-DIM"})
        msp.add_text("A", height=75.0, dxfattribs={"layer": "MW-DIM", "insert": (tx(x_sec) + 24.0, oy + h_mm + 45.0)})
        msp.add_line((ox - 95.0, tz(z_plan)), (ox + w_mm + 95.0, tz(z_plan)), dxfattribs={"layer": "MW-DIM"})
        msp.add_text("1", height=75.0, dxfattribs={"layer": "MW-DIM", "insert": (ox + w_mm + 50.0, tz(z_plan) + 18.0)})
    else:
        for tag in compiled.clear_openings:
            cw, ch = round(tag.x1_mm - tag.x0_mm), round(tag.z1_mm - tag.z0_mm)
            txt = f"{cw}x{ch}"
            th = min(50.0, max(26.0, (tag.x1_mm - tag.x0_mm) * 0.11))
            msp.add_text(txt, height=th, dxfattribs={"layer": "MW-DIM", "insert": (tx((tag.x0_mm + tag.x1_mm) / 2.0) - len(txt) * th * 0.3, tz((tag.z0_mm + tag.z1_mm) / 2.0) - th * 0.5)})
        for mx_m, _, mz_m, lbl in _extract_mep(compiled):
            px, pz = tx(mx_m), tz(mz_m)
            _box(msp, px - 55.0, pz - 35.0, px + 55.0, pz + 35.0, "MW-LED-MEP")
            msp.add_text(f"24V:{lbl}", height=44.0, dxfattribs={"layer": "MW-LED-MEP", "insert": (px - 50.0, pz + 48.0)})


def _draw_cad_plan_section(msp, compiled: CompiledMillwork, ox: float, oy: float, z_cut: float) -> None:
    spec = compiled.spec
    w_mm, d_mm, _ = spec.overall_mm
    tx = lambda xm: ox + xm + w_mm / 2.0  # noqa: E731
    ty = lambda ym: oy + (d_mm / 2.0 - ym)  # noqa: E731
    msp.add_line((ox - 100.0, oy + d_mm), (ox + w_mm + 100.0, oy + d_mm), dxfattribs={"layer": "MW-FRAME"})
    msp.add_text(VIEW_TITLES[2], height=92.0, dxfattribs={"layer": "MW-FRAME", "insert": (ox, oy - 380.0)})
    for p in compiled.parts:
        if p.role in {"shelf", "glass_shelf"} and p.center_mm[2] <= z_cut + 260.0:
            _box(msp, tx(p.center_mm[0] - p.size_mm[0] / 2.0), ty(p.center_mm[1] + p.size_mm[1] / 2.0), tx(p.center_mm[0] + p.size_mm[0] / 2.0), ty(p.center_mm[1] - p.size_mm[1] / 2.0), _part_layer(p))
    for p in compiled.parts:
        if p.size_mm[2] > 45.0 and p.center_mm[2] - p.size_mm[2] / 2.0 <= z_cut <= p.center_mm[2] + p.size_mm[2] / 2.0 and p.role not in {"hinge_hw", "led_channel", "shelf", "glass_shelf", "ledge"}:
            cx, cy, _ = p.center_mm
            pw, pd, _ = p.size_mm
            if p.cyl_axis == "Z" or p.role == "wrap_pilaster":
                msp.add_circle((tx(cx), ty(cy)), radius=max(pw, pd) / 2.0, dxfattribs={"layer": _part_layer(p)})
            else:
                _box(msp, tx(cx - pw / 2.0), ty(cy + pd / 2.0), tx(cx + pw / 2.0), ty(cy - pd / 2.0), _part_layer(p))
    _dim_v(msp, ox - 180.0, oy, oy + d_mm, f"{round(d_mm)}", ref_x=ox - 20.0)
    _dim_h(msp, ox, ox + w_mm, oy - 180.0, f"{round(w_mm)}", ref_y=oy - 20.0)
    msp.add_text(f"背板前移{round(spec.back_void_mm)}mm防潮走线腔 + {round(spec.back_thick_mm)}mm拉槽背板", height=48.0, dxfattribs={"layer": "MW-DIM", "insert": (ox + 40.0, oy + d_mm + 55.0)})


def _draw_cad_vert_section(msp, compiled: CompiledMillwork, ox: float, oy: float, x_cut: float) -> None:
    spec, mod = compiled.spec, compiled.spec.modules[0]
    _, d_mm, h_mm = spec.overall_mm
    ty = lambda ym: ox + ym + d_mm / 2.0  # noqa: E731
    tz = lambda zm: oy + zm  # noqa: E731
    msp.add_line((ox, oy - 80.0), (ox, oy + h_mm + 80.0), dxfattribs={"layer": "MW-FRAME"})
    msp.add_line((ox - 80.0, oy), (ox + d_mm + 120.0, oy), dxfattribs={"layer": "MW-FRAME"})
    msp.add_line((ox - 80.0, oy + h_mm), (ox + d_mm + 120.0, oy + h_mm), dxfattribs={"layer": "MW-FRAME"})
    msp.add_text(VIEW_TITLES[3], height=92.0, dxfattribs={"layer": "MW-FRAME", "insert": (ox, oy - 380.0)})
    _box(msp, ox, oy, ox + d_mm, oy + h_mm, "MW-CARCASS")
    for p in compiled.parts:
        if p.center_mm[0] - p.size_mm[0] / 2.0 - 4.0 <= x_cut <= p.center_mm[0] + p.size_mm[0] / 2.0 + 4.0 and p.role not in {"flute_slat", "hinge_hw", "power_box", "divider"}:
            _, cy, cz = p.center_mm
            _, pd, ph = p.size_mm
            _box(msp, ty(cy - pd / 2.0), tz(cz - ph / 2.0), ty(cy + pd / 2.0), tz(cz + ph / 2.0), _part_layer(p))
    _dim_v(msp, ox - 180.0, oy, oy + h_mm, f"{round(h_mm)}", ref_x=ox - 20.0)
    _dim_h(msp, ox, ox + d_mm, oy - 180.0, f"{round(d_mm)}", ref_y=oy - 20.0)
    notes = [
        (oy + h_mm - 60.0, f"顶收口条 {round(spec.wrap.top_scribe_mm)}mm / +{round(h_mm)}mm"),
        (oy + h_mm * 0.70, f"暗藏3000K防眩灯槽(距前口{round(mod.upper.led_front_offset_mm)}mm)"),
        (oy + h_mm * 0.50, f"{round(mod.upper.shelf_thick_mm)}mm层板 / {round(spec.carcass_thick_mm)}mm柜体 / {round(spec.back_thick_mm)}mm背板"),
        (oy + spec.toe_kick_mm + 30.0, f"{round(spec.toe_kick_mm)}mm踢脚线(内退{round(spec.toe_recess_mm)}mm) / ±0.000"),
    ]
    for nz, ntxt in notes:
        msp.add_text(ntxt, height=46.0, dxfattribs={"layer": "MW-DIM", "insert": (ox + d_mm + 110.0, nz)})


def export_millwork_shop_dxf(compiled: CompiledMillwork, out_dxf: Path) -> dict[str, object]:
    """Export 4-in-1 1:1 millimeter AutoCAD R2018 DXF (+ native DWG when converter exists)."""
    out_dxf = Path(out_dxf)
    out_dxf.parent.mkdir(parents=True, exist_ok=True)
    doc = ezdxf.new("R2018")
    doc.units = ezdxf.units.MM
    if "DASHED" not in doc.linetypes:
        doc.linetypes.add("DASHED", pattern=[0.6, 0.4, -0.2])
    for lname, (col, ltype) in MILLWORK_LAYERS.items():
        if lname not in doc.layers:
            attrs: dict[str, object] = {"color": col}
            if ltype:
                attrs["linetype"] = ltype
            doc.layers.add(lname, **attrs)

    msp = doc.modelspace()
    spec, hw = compiled.spec, compiled.hardware
    w_mm, d_mm, h_mm = spec.overall_mm
    x_sec = (compiled.module_spans_x_mm[0][1] + compiled.module_spans_x_mm[0][2]) / 2.0 if compiled.module_spans_x_mm else 0.0
    low_h = spec.modules[0].lower.height_mm
    z_plan = (spec.toe_kick_mm + low_h * 0.5) if low_h > 120.0 else (h_mm * 0.42)
    col_gap, top_y = max(1350.0, w_mm * 0.45), h_mm + 1450.0

    _draw_cad_elev(msp, compiled, 0.0, top_y, VIEW_TITLES[0], internal=False, x_sec=x_sec, z_plan=z_plan)
    _draw_cad_elev(msp, compiled, w_mm + col_gap, top_y, VIEW_TITLES[1], internal=True, x_sec=x_sec, z_plan=z_plan)
    _draw_cad_plan_section(msp, compiled, 0.0, max(240.0, h_mm * 0.35), z_plan)
    _draw_cad_vert_section(msp, compiled, w_mm + col_gap, 0.0, x_sec)

    sx0 = w_mm + col_gap + d_mm + 1350.0
    _box(msp, sx0, 0.0, sx0 + 1650.0, min(h_mm, 1650.0), "MW-FRAME")
    sched_lines = [
        f"05_板材五金定额表 | {spec.title} ({spec.unit_id})",
        f"总尺寸: W{round(w_mm)}xD{round(d_mm)}xH{round(h_mm)} mm | 1:1 (mm)",
        f"18mm柜体板: {hw.board_18mm_m2:.2f} m2 | 25mm层板/框: {hw.board_25mm_m2:.2f} m2",
        f"9mm拉槽背板: {hw.back_9mm_m2:.2f} m2 | 门板: {hw.door_front_m2:.2f} m2",
        f"封边: {hw.edge_banding_m:.1f} m | 铰链: {hw.soft_close_hinges}颗 | 层板托: {hw.shelf_pins}颗",
        f"LED灯带: {hw.led_strip_m:.2f} m | 24V驱动电源: {hw.led_drivers_24v}台",
        "板件未注公差±0.5mm，靠墙留收口条，背板拉槽前移18mm防潮走线",
    ]
    for idx, sline in enumerate(sched_lines):
        msp.add_text(sline, height=52.0 if idx == 0 else 44.0, dxfattribs={"layer": "MW-DIM", "insert": (sx0 + 65.0, min(h_mm, 1650.0) - 130.0 - idx * 145.0)})

    bx0, by0, bx1, by1 = -750.0, -780.0, max(w_mm * 2 + col_gap + 750.0, sx0 + 1900.0), top_y + h_mm + 650.0
    _box(msp, bx0, by0, bx1, by1, "MW-FRAME")
    _box(msp, bx0 + 70.0, by0 + 70.0, bx1 - 70.0, by1 - 70.0, "MW-FRAME")
    msp.add_text(f"{spec.title} ({spec.unit_id}) — 定制柜体四合一深化施工图 | SCALE 1:1 (mm)", height=110.0, dxfattribs={"layer": "MW-FRAME", "insert": (bx0 + 160.0, by1 - 240.0)})

    doc.saveas(str(out_dxf))
    dwg_path = convert_dxf_to_dwg(out_dxf, out_dxf.parent, log_name=f"dxf2dwg_{out_dxf.stem}.log")
    return {"ok": True, "unit_id": spec.unit_id, "dxf_path": str(out_dxf), "dwg_path": str(dwg_path) if dwg_path else None, "layers": list(MILLWORK_LAYERS.keys()), "views": list(VIEW_TITLES)}
