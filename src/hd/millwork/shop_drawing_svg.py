"""Architect-grade 4-in-1 custom millwork shop drawing SVG/PNG blueprint generator."""

from __future__ import annotations

from html import escape
from pathlib import Path
import shutil, subprocess  # noqa: E401
from hd.millwork.spec import CompiledMillwork, PanelPart

PAPER, INK, DIM_BLUE, MEP_RED, WALNUT, CHAMPAGNE, PEARL, GLASS, BRASS = "#FAF8F4", "#1E242B", "#1D5B9B", "#C85A17", "#7C5338", "#DDD2C0", "#ECE6DA", "#D8EBF2", "#B8892D"
ROLE_Z = {"back_panel": 0, "toe_kick": 1, "carcass": 2, "shelf": 3, "glass_shelf": 3, "divider": 4, "brass_rail": 5, "led_channel": 6, "power_box": 6, "hinge_hw": 7, "ledge": 8, "door_front": 9, "flute_slat": 10, "wrap_trim": 11, "wrap_pilaster": 12}


def _part_fill(p: PanelPart) -> tuple[str, float]:
    mat = p.material.lower()
    if p.role == "glass_shelf" or "glass" in mat:
        return GLASS, 0.75
    if p.role == "brass_rail" or "brass" in mat:
        return BRASS, 0.92
    if p.role in {"led_channel", "power_box"}:
        return MEP_RED, 0.90
    if "pearl" in mat or "mosaic" in mat:
        return PEARL, 0.95
    if "champagne" in mat or "cream" in mat or (mat == "door" and p.role != "back_panel") or (p.role in {"door_front", "flute_slat", "wrap_pilaster", "wrap_trim"} and "walnut" not in mat):
        return CHAMPAGNE, 0.94
    return ((PEARL, 0.94) if mat == "door" else (WALNUT, 0.24)) if p.role == "back_panel" else (WALNUT, 0.86)


def _extract_mep(compiled: CompiledMillwork) -> list[tuple[float, float, float, str]]:
    pts: list[tuple[float, float, float, str]] = []
    for raw in compiled.mep_points:
        pos = raw.get("center_mm") or raw.get("pos_mm") or raw.get("position_mm")
        x, y, z = (float(pos[0]), float(pos[1]), float(pos[2])) if isinstance(pos, (list, tuple)) and len(pos) >= 3 else (
            float(raw.get("x_mm", raw.get("x", 0.0))), float(raw.get("y_mm", raw.get("y", 0.0))), float(raw.get("z_mm", raw.get("z", 320.0)))  # type: ignore[arg-type]
        )
        pts.append((x, y, z, str(raw.get("label") or raw.get("name") or raw.get("kind") or "24V驱动电源")))
    return pts or [(*p.center_mm, p.name or "24V驱动电源") for p in compiled.parts if p.role == "power_box"]


def _panel_frame(out: list[str], x: float, y: float, w: float, h: float, title: str, sub: str) -> None:
    out.append(f'<rect x="{x:.1f}" y="{y:.1f}" width="{w:.1f}" height="{h:.1f}" fill="none" stroke="{INK}" stroke-width="1.4"/><rect x="{x:.1f}" y="{y:.1f}" width="{w:.1f}" height="40" fill="#EFEAE0" stroke="{INK}" stroke-width="1.2"/>')
    out.append(f'<text x="{x + 16:.1f}" y="{y + 26:.1f}" fill="{INK}" font-size="15.5" font-weight="700">{escape(title)}</text><text x="{x + w - 16:.1f}" y="{y + 25:.1f}" fill="#52606D" font-size="11.5" text-anchor="end">{escape(sub)}</text>')


def _leader(out: list[str], px: float, py: float, lx: float, ly: float, text: str, col: str = INK) -> None:
    out.append(f'<polyline points="{px:.1f},{py:.1f} {lx - 12:.1f},{ly:.1f} {lx:.1f},{ly:.1f}" fill="none" stroke="{col}" stroke-width="1.0"/><circle cx="{px:.1f}" cy="{py:.1f}" r="2.1" fill="{col}"/><text x="{lx + 5:.1f}" y="{ly + 4:.1f}" fill="{col}" font-size="11.2" font-weight="600">{escape(text)}</text>')


def _dim_h(out: list[str], x0: float, x1: float, y: float, text: str, ref_y: float | None = None) -> None:
    if abs(x1 - x0) < 3.0:
        return
    if ref_y is not None:
        ey = y + (5.0 if y > ref_y else -5.0)
        out.extend(f'<line x1="{px:.1f}" y1="{ref_y:.1f}" x2="{px:.1f}" y2="{ey:.1f}" stroke="{DIM_BLUE}" stroke-width="0.7" stroke-opacity="0.55"/>' for px in (x0, x1))
    mx, tw = (x0 + x1) / 2.0, max(28.0, len(text) * 7.2 + 10.0)
    out.append(f'<line x1="{x0:.1f}" y1="{y:.1f}" x2="{x1:.1f}" y2="{y:.1f}" stroke="{DIM_BLUE}" stroke-width="1.15"/>' + "".join(f'<line x1="{px - 4:.1f}" y1="{y + 4:.1f}" x2="{px + 4:.1f}" y2="{y - 4:.1f}" stroke="{DIM_BLUE}" stroke-width="1.5"/>' for px in (x0, x1)))
    out.append(f'<rect x="{mx - tw / 2:.1f}" y="{y - 8.5:.1f}" width="{tw:.1f}" height="15" rx="2" fill="{PAPER}"/><text x="{mx:.1f}" y="{y + 3.8:.1f}" fill="{DIM_BLUE}" font-size="11.5" font-weight="600" text-anchor="middle">{escape(text)}</text>')


def _dim_v(out: list[str], x: float, y0: float, y1: float, text: str, ref_x: float | None = None) -> None:
    if abs(y1 - y0) < 3.0:
        return
    if ref_x is not None:
        ex = x + (5.0 if x > ref_x else -5.0)
        out.extend(f'<line x1="{ref_x:.1f}" y1="{py:.1f}" x2="{ex:.1f}" y2="{py:.1f}" stroke="{DIM_BLUE}" stroke-width="0.7" stroke-opacity="0.55"/>' for py in (y0, y1))
    my, tw = (y0 + y1) / 2.0, max(26.0, len(text) * 7.0 + 8.0)
    out.append(f'<line x1="{x:.1f}" y1="{y0:.1f}" x2="{x:.1f}" y2="{y1:.1f}" stroke="{DIM_BLUE}" stroke-width="1.15"/>' + "".join(f'<line x1="{x - 4:.1f}" y1="{py + 4:.1f}" x2="{x + 4:.1f}" y2="{py - 4:.1f}" stroke="{DIM_BLUE}" stroke-width="1.5"/>' for py in (y0, y1)))
    out.append(f'<g transform="translate({x:.1f},{my:.1f}) rotate(-90)"><rect x="{-tw / 2:.1f}" y="-8" width="{tw:.1f}" height="14.5" rx="2" fill="{PAPER}"/><text x="0" y="3.8" fill="{DIM_BLUE}" font-size="11" font-weight="600" text-anchor="middle">{escape(text)}</text></g>')


def _draw_elevation(out: list[str], compiled: CompiledMillwork, bx: float, by: float, bw: float, bh: float, *, internal: bool, x_sec_mm: float, z_plan_mm: float) -> None:
    spec = compiled.spec
    w_mm, _, h_mm = spec.overall_mm
    ml, mr, mt, mb = (128.0, 152.0, 96.0, 96.0) if internal else (142.0, 126.0, 98.0, 106.0)
    s = min((bw - ml - mr) / max(1.0, w_mm), (bh - mt - mb) / max(1.0, h_mm))
    ox, oy = bx + ml + ((bw - ml - mr) - w_mm * s) / 2.0, by + mt + ((bh - mt - mb) - h_mm * s) / 2.0
    sx, sz = lambda xm: ox + (xm + w_mm / 2.0) * s, lambda zm: oy + (h_mm - zm) * s  # noqa: E731
    out.append(f'<line x1="{ox - 28:.1f}" y1="{sz(h_mm):.1f}" x2="{ox + w_mm * s + 34:.1f}" y2="{sz(h_mm):.1f}" stroke="{INK}" stroke-width="1.6" stroke-dasharray="10,5"/><line x1="{ox - 28:.1f}" y1="{sz(0.0):.1f}" x2="{ox + w_mm * s + 34:.1f}" y2="{sz(0.0):.1f}" stroke="{INK}" stroke-width="2.4"/>')
    out.append(f'<text x="{ox + w_mm * s + 10:.1f}" y="{sz(0.0) - 5:.1f}" fill="{INK}" font-size="11" font-weight="600">±0.000</text><text x="{ox + w_mm * s + 10:.1f}" y="{sz(h_mm) + 13:.1f}" fill="{INK}" font-size="11" font-weight="600">+{round(h_mm)}</text>')

    parts = sorted([p for p in compiled.parts if (p.layer_group != "fronts" if internal else p.role not in {"hinge_hw", "power_box", "led_channel"})], key=lambda p: (round(p.center_mm[1] + p.size_mm[1] * 0.5, 2), ROLE_Z.get(p.role, 5)))
    has_flutes, has_rails = any(p.role == "flute_slat" for p in parts), any(p.role == "brass_rail" for p in parts)
    mod_map = {m.id: m for m in spec.modules}
    door_idx_map = {id(d): idx for idx, d in enumerate(sorted([p for p in parts if p.role == "door_front"], key=lambda d: (d.module_id, d.center_mm[0])))}

    for p in parts:
        cx, _, cz = p.center_mm
        pw, _, ph = p.size_mm
        x0, x1, y_top, y_bot = sx(cx - pw / 2.0), sx(cx + pw / 2.0), sz(cz + ph / 2.0), sz(cz - ph / 2.0)
        rw, rh, mx, my = max(0.8, x1 - x0), max(0.8, y_bot - y_top), (x0 + x1) / 2.0, (y_top + y_bot) / 2.0
        if p.role == "flute_slat":
            out.append(f'<line x1="{mx:.1f}" y1="{y_top + 1:.1f}" x2="{mx:.1f}" y2="{y_bot - 1:.1f}" stroke="#8C7A65" stroke-width="0.75"/>')
        elif p.role == "led_channel":
            out.append(f'<line x1="{x0 + 2:.1f}" y1="{my:.1f}" x2="{x1 - 2:.1f}" y2="{my:.1f}" stroke="{MEP_RED}" stroke-width="2.2" stroke-dasharray="6,3"/>')
        elif p.role == "hinge_hw":
            out.append(f'<circle cx="{mx:.1f}" cy="{my:.1f}" r="4.5" fill="{PAPER}" stroke="{DIM_BLUE}" stroke-width="1.3"/><line x1="{mx - 6:.1f}" y1="{my:.1f}" x2="{mx + 6:.1f}" y2="{my:.1f}" stroke="{DIM_BLUE}" stroke-width="0.9"/><line x1="{mx:.1f}" y1="{my - 6:.1f}" x2="{mx:.1f}" y2="{my + 6:.1f}" stroke="{DIM_BLUE}" stroke-width="0.9"/>')
        elif p.role != "power_box":
            fill, op = _part_fill(p)
            out.append(f'<rect x="{x0:.1f}" y="{y_top:.1f}" width="{rw:.1f}" height="{rh:.1f}" fill="{fill}" fill-opacity="{op:.2f}" stroke="{INK}" stroke-width="{0.8 if p.role == "back_panel" else 1.25}"/>')
            if p.role == "wrap_pilaster":
                out.extend(f'<line x1="{x0 + rw * f:.1f}" y1="{y_top + 2:.1f}" x2="{x0 + rw * f:.1f}" y2="{y_bot - 2:.1f}" stroke="#6E5D4F" stroke-width="0.65" stroke-opacity="0.5"/>' for f in (0.2, 0.4, 0.72, 0.86))
            elif p.role == "glass_shelf" and not has_rails:
                out.extend(f'<line x1="{x0 + 3:.1f}" y1="{sz(cz + ph / 2.0 + off):.1f}" x2="{x1 - 3:.1f}" y2="{sz(cz + ph / 2.0 + off):.1f}" stroke="{BRASS}" stroke-width="1.4"/>' for off in (13.0, 26.0))
            elif p.role == "door_front":
                mod = mod_map.get(p.module_id)
                door_has_fl = has_flutes and any(f.role == "flute_slat" and x0 <= sx(f.center_mm[0]) <= x1 for f in parts)
                if not door_has_fl and (mod is None or mod.lower.door_style.startswith("fluted")):
                    step = max(3.2, 22.0 * s)
                    out.extend(f'<line x1="{x0 + k * step:.1f}" y1="{y_top + 2:.1f}" x2="{x0 + k * step:.1f}" y2="{y_bot - 2:.1f}" stroke="#8C7A65" stroke-width="0.7" stroke-opacity="0.65"/>' for k in range(1, int((rw - 2.0) // step) + 1))
                hx, lx = (x0, x1) if door_idx_map.get(id(p), 0) % 2 == 0 else (x1, x0)
                out.append(f'<polyline points="{hx:.1f},{y_top:.1f} {lx:.1f},{my:.1f} {hx:.1f},{y_bot:.1f}" fill="none" stroke="{DIM_BLUE}" stroke-width="1.1" stroke-dasharray="6,4" stroke-opacity="0.8"/>')

    if not internal:
        low_h, y_bot_cab = spec.modules[0].lower.height_mm, sz(0.0)
        z_stops = [0.0, *([spec.toe_kick_mm] if spec.toe_kick_mm > 0 else []), *([spec.toe_kick_mm + low_h] if 0 < low_h and spec.toe_kick_mm + low_h < h_mm - 40 else []), h_mm]
        for z_a, z_b in zip(z_stops, z_stops[1:]):
            _dim_v(out, ox - 34.0, sz(z_b), sz(z_a), f"{round(z_b - z_a)}", ref_x=ox - 4.0)
        _dim_v(out, ox - 64.0, sz(h_mm), y_bot_cab, f"{round(h_mm)}", ref_x=ox - 4.0)
        for _, mx0, mx1 in (compiled.module_spans_x_mm if len(compiled.module_spans_x_mm) > 1 else []):
            _dim_h(out, sx(mx0), sx(mx1), y_bot_cab + 36.0, f"{round(mx1 - mx0)}", ref_y=y_bot_cab + 3.0)
        _dim_h(out, sx(-w_mm / 2.0), sx(w_mm / 2.0), y_bot_cab + (62.0 if len(compiled.module_spans_x_mm) > 1 else 38.0), f"{round(w_mm)}", ref_y=y_bot_cab + 3.0)
        ax, py = sx(x_sec_mm), sz(z_plan_mm)
        out.append(f'<line x1="{ax:.1f}" y1="{sz(h_mm) - 26:.1f}" x2="{ax:.1f}" y2="{sz(h_mm) + 10:.1f}" stroke="{MEP_RED}" stroke-width="2"/><text x="{ax + 7:.1f}" y="{sz(h_mm) - 12:.1f}" fill="{MEP_RED}" font-size="12.5" font-weight="700">A</text><line x1="{ax:.1f}" y1="{y_bot_cab - 8:.1f}" x2="{ax:.1f}" y2="{y_bot_cab + 18:.1f}" stroke="{MEP_RED}" stroke-width="2"/><text x="{ax + 7:.1f}" y="{y_bot_cab + 18:.1f}" fill="{MEP_RED}" font-size="12.5" font-weight="700">A</text>')
        out.extend(f'<line x1="{pc:.1f}" y1="{py:.1f}" x2="{pc + 18:.1f}" y2="{py:.1f}" stroke="{MEP_RED}" stroke-width="2"/><text x="{pc + to:.1f}" y="{py + 4:.1f}" fill="{MEP_RED}" font-size="12.5" font-weight="700">1</text>' for pc, to in ((ox - 102.0, -13.0), (ox + w_mm * s + 10.0, 24.0)))
    else:
        for tag in compiled.clear_openings:
            cx0, cx1, cy_t, cy_b = sx(tag.x0_mm), sx(tag.x1_mm), sz(tag.z1_mm), sz(tag.z0_mm)
            cw_px, ch_px = cx1 - cx0, cy_b - cy_t
            if cw_px >= 18.0 and ch_px >= 14.0:
                txt = f"{round(tag.x1_mm - tag.x0_mm)}×{round(tag.z1_mm - tag.z0_mm)}"
                fs = min(11.5, max(8.2, (cw_px - 6.0) / max(4.5, len(txt) * 0.62)))
                tw, mx, my = min(cw_px - 4.0, len(txt) * fs * 0.62 + 8.0), (cx0 + cx1) / 2.0, (cy_t + cy_b) / 2.0
                out.append(f'<line x1="{cx0 + 3:.1f}" y1="{my:.1f}" x2="{cx1 - 3:.1f}" y2="{my:.1f}" stroke="{DIM_BLUE}" stroke-width="0.6" stroke-dasharray="3,3" stroke-opacity="0.5"/><rect x="{mx - tw / 2:.1f}" y="{my - 7.5:.1f}" width="{tw:.1f}" height="15" rx="2.5" fill="{PAPER}" fill-opacity="0.92" stroke="{DIM_BLUE}" stroke-width="0.7"/><text x="{mx:.1f}" y="{my + 3.8:.1f}" fill="{DIM_BLUE}" font-size="{fs:.1f}" font-weight="700" text-anchor="middle">{txt}</text>')
        mep_y = sz(h_mm) + 18.0
        for mx_m, _, mz_m, lbl in _extract_mep(compiled):
            px_m, py_m = sx(mx_m), sz(mz_m)
            ly = max(mep_y, min(sz(0.0) - 18.0, py_m))
            mep_y = ly + 22.0
            out.append(f'<rect x="{px_m - 13:.1f}" y="{py_m - 8:.1f}" width="26" height="16" rx="2" fill="#FFF7ED" stroke="{MEP_RED}" stroke-width="1.6"/><text x="{px_m:.1f}" y="{py_m + 3.5:.1f}" fill="{MEP_RED}" font-size="9" font-weight="700" text-anchor="middle">24V</text>')
            if mx_m < 0.0:
                lx_l = ox - 14.0
                out.append(f'<polyline points="{px_m - 13:.1f},{py_m:.1f} {lx_l + 10:.1f},{ly:.1f} {lx_l:.1f},{ly:.1f}" fill="none" stroke="{MEP_RED}" stroke-width="1.0"/><text x="{lx_l - 4:.1f}" y="{ly + 4:.1f}" fill="{MEP_RED}" font-size="10.8" font-weight="600" text-anchor="end">{escape(lbl[:11])}</text>')
            else:
                _leader(out, px_m + 13.0, py_m, ox + w_mm * s + 18.0, ly, lbl[:11], MEP_RED)
        ly_g = sz(0.0) + 34.0
        out.append(f'<circle cx="{ox + 8:.1f}" cy="{ly_g:.1f}" r="4.5" fill="{PAPER}" stroke="{DIM_BLUE}" stroke-width="1.3"/><text x="{ox + 18:.1f}" y="{ly_g + 4:.1f}" fill="{INK}" font-size="11">Ø35mm 阻尼铰链孔位</text><line x1="{ox + 165:.1f}" y1="{ly_g:.1f}" x2="{ox + 195:.1f}" y2="{ly_g:.1f}" stroke="{MEP_RED}" stroke-width="2.2" stroke-dasharray="6,3"/><text x="{ox + 202:.1f}" y="{ly_g + 4:.1f}" fill="{MEP_RED}" font-size="11" font-weight="600">暗藏3000K LED灯带</text><rect x="{ox + 345:.1f}" y="{ly_g - 6:.1f}" width="18" height="12" fill="{PAPER}" stroke="{DIM_BLUE}" stroke-width="0.8"/><text x="{ox + 368:.1f}" y="{ly_g + 4:.1f}" fill="{DIM_BLUE}" font-size="11">格口净宽×净高(mm)</text>')


def _draw_plan_section(out: list[str], compiled: CompiledMillwork, bx: float, by: float, bw: float, bh: float, z_cut: float) -> None:
    spec = compiled.spec
    w_mm, d_mm, _ = spec.overall_mm
    ml, mr, mt, mb = 118.0, 70.0, 175.0, 175.0
    s = min((bw - ml - mr) / max(1.0, w_mm), (bh - mt - mb) / max(1.0, d_mm))
    ox, oy = bx + ml + ((bw - ml - mr) - w_mm * s) / 2.0, by + mt + ((bh - mt - mb) - d_mm * s) / 2.0
    sx, sy = lambda xm: ox + (xm + w_mm / 2.0) * s, lambda ym: oy + (ym + d_mm / 2.0) * s  # noqa: E731
    wy, fy = sy(-d_mm / 2.0), sy(d_mm / 2.0)
    out.append(f'<rect x="{ox - 20:.1f}" y="{wy - 14:.1f}" width="{w_mm * s + 40:.1f}" height="14" fill="#E5E0D5" stroke="{INK}" stroke-width="1.2"/>' + "".join(f'<line x1="{hx}" y1="{wy:.1f}" x2="{hx + 10}" y2="{wy - 14:.1f}" stroke="#7B8794" stroke-width="0.8"/>' for hx in range(int(ox - 16), int(ox + w_mm * s + 18), 14)))
    out.extend(f'<rect x="{sx(p.center_mm[0] - p.size_mm[0] / 2):.1f}" y="{sy(p.center_mm[1] - p.size_mm[1] / 2):.1f}" width="{max(1.0, p.size_mm[0] * s):.1f}" height="{max(1.0, p.size_mm[1] * s):.1f}" fill="#F1ECE2" stroke="#64748B" stroke-width="0.9"/>' for p in compiled.parts if p.role in {"shelf", "glass_shelf"} and p.center_mm[2] <= z_cut + 260.0)
    vert_cut = [p for p in compiled.parts if p.size_mm[2] > 45.0 and p.center_mm[2] - p.size_mm[2] / 2 <= z_cut <= p.center_mm[2] + p.size_mm[2] / 2 and p.role not in {"hinge_hw", "led_channel", "shelf", "glass_shelf", "ledge"}]
    for p in sorted(vert_cut, key=lambda p: ROLE_Z.get(p.role, 5)):
        cx, cy, _ = p.center_mm
        pw, pd, _ = p.size_mm
        fill, op = _part_fill(p)
        out.append(f'<ellipse cx="{sx(cx):.1f}" cy="{sy(cy):.1f}" rx="{max(2.5, pw * s / 2):.1f}" ry="{max(2.5, pd * s / 2):.1f}" fill="{fill}" stroke="{INK}" stroke-width="1.5"/>' if (p.cyl_axis == "Z" or p.role == "wrap_pilaster") else f'<rect x="{sx(cx - pw / 2):.1f}" y="{sy(cy - pd / 2):.1f}" width="{max(1.2, pw * s):.1f}" height="{max(1.5, pd * s):.1f}" fill="{fill}" fill-opacity="{max(0.75, op):.2f}" stroke="{INK}" stroke-width="1.4"/>')
    _dim_v(out, ox - 42.0, wy, fy, f"D={round(d_mm)}", ref_x=ox - 4.0)
    _dim_h(out, sx(-w_mm / 2.0), sx(w_mm / 2.0), fy + 88.0, f"{round(w_mm)}", ref_y=fy + 4.0)
    _leader(out, ox + max(6.0, spec.carcass_thick_mm * s * 0.5), sy(0.0), ox + 30.0, wy - 80.0, f"{round(spec.carcass_thick_mm)}mm 柜体侧板")
    _leader(out, ox + w_mm * s * 0.22, sy(-d_mm / 2.0 + spec.back_void_mm * 0.5), ox + w_mm * s * 0.22 + 24.0, wy - 54.0, f"后背空腔 {round(spec.back_void_mm)}mm (防潮走线)")
    _leader(out, ox + w_mm * s * 0.56, sy(-d_mm / 2.0 + spec.back_void_mm + spec.back_thick_mm * 0.5), ox + w_mm * s * 0.56 + 24.0, wy - 28.0, f"{round(spec.back_thick_mm)}mm 拉槽背板")
    _leader(out, ox + 8.0, fy, ox + 32.0, fy + 34.0, f"Ø{round(spec.wrap.pilaster_diam_mm)}mm 圆弧装饰包柱 (凸出柜面)")
    _leader(out, ox + w_mm * s * 0.50, fy - 3.0, ox + w_mm * s * 0.50 + 24.0, fy + 58.0, "20mm 凹凸半圆格栅门板 (闭门正视面)")


def _draw_vert_section(out: list[str], compiled: CompiledMillwork, bx: float, by: float, bw: float, bh: float, x_cut: float) -> None:
    spec, mod = compiled.spec, compiled.spec.modules[0]
    _, d_mm, h_mm = spec.overall_mm
    mt, mb, ox = 86.0, 74.0, bx + 158.0
    s = min(210.0 / max(1.0, d_mm), (bh - mt - mb) / max(1.0, h_mm))
    oy = by + mt + ((bh - mt - mb) - h_mm * s) / 2.0
    sy, sz = lambda ym: ox + (ym + d_mm / 2.0) * s, lambda zm: oy + (h_mm - zm) * s  # noqa: E731
    wx0, fx1 = sy(-d_mm / 2.0), sy(d_mm / 2.0)
    out.append(f'<rect x="{wx0 - 14:.1f}" y="{sz(h_mm):.1f}" width="14" height="{h_mm * s:.1f}" fill="#E5E0D5" stroke="{INK}" stroke-width="1.1"/>' + "".join(f'<line x1="{wx0 - 14:.1f}" y1="{hy + 10}" x2="{wx0:.1f}" y2="{hy}" stroke="#7B8794" stroke-width="0.8"/>' for hy in range(int(sz(h_mm)), int(sz(0.0)), 16)))
    out.append(f'<line x1="{wx0 - 24:.1f}" y1="{sz(h_mm):.1f}" x2="{fx1 + 36:.1f}" y2="{sz(h_mm):.1f}" stroke="{INK}" stroke-width="1.6" stroke-dasharray="9,4"/><line x1="{wx0 - 24:.1f}" y1="{sz(0.0):.1f}" x2="{fx1 + 36:.1f}" y2="{sz(0.0):.1f}" stroke="{INK}" stroke-width="2.3"/><rect x="{wx0:.1f}" y="{sz(h_mm):.1f}" width="{d_mm * s:.1f}" height="{h_mm * s:.1f}" fill="#F4EFE6" stroke="#94A3B8" stroke-width="0.9"/>')
    upper_led_z: float | None = None
    for p in sorted([p for p in compiled.parts if p.center_mm[0] - p.size_mm[0] / 2 - 4 <= x_cut <= p.center_mm[0] + p.size_mm[0] / 2 + 4 and p.role not in {"flute_slat", "hinge_hw", "power_box", "divider"}], key=lambda p: ROLE_Z.get(p.role, 5)):
        _, cy, cz = p.center_mm
        _, pd, ph = p.size_mm
        y0, z_top = sy(cy - pd / 2.0), sz(cz + ph / 2.0)
        if p.role == "led_channel":
            upper_led_z = upper_led_z or cz
            out.append(f'<rect x="{y0 - 1.5:.1f}" y="{z_top - 1:.1f}" width="{max(4.0, pd * s):.1f}" height="{max(3.5, ph * s):.1f}" fill="{MEP_RED}" stroke="{INK}" stroke-width="0.8"/><polygon points="{sy(cy):.1f},{z_top + 3:.1f} {sy(cy) - 10:.1f},{z_top + 22:.1f} {sy(cy) + 10:.1f},{z_top + 22:.1f}" fill="#F59E0B" fill-opacity="0.24"/>')
        else:
            fill, op = _part_fill(p)
            out.append(f'<rect x="{y0:.1f}" y="{z_top:.1f}" width="{max(1.8, pd * s):.1f}" height="{max(1.8, ph * s):.1f}" fill="{fill}" fill-opacity="{max(0.78, op):.2f}" stroke="{INK}" stroke-width="1.35"/>')
    _dim_v(out, wx0 - 42.0, sz(h_mm), sz(0.0), f"{round(h_mm)}", ref_x=wx0 - 14.0)
    if mod.lower.height_mm > 0:
        _dim_v(out, wx0 - 22.0, sz(spec.toe_kick_mm + mod.lower.height_mm), sz(spec.toe_kick_mm), f"{round(mod.lower.height_mm)}")
    _dim_h(out, wx0, fx1, sz(0.0) + 34.0, f"D={round(d_mm)}", ref_y=sz(0.0) + 4.0)
    led_z = upper_led_z if upper_led_z is not None else (spec.toe_kick_mm + mod.lower.height_mm + 340.0)
    callouts = sorted([
        (fx1 - 8.0, sz(h_mm), f"吊顶完成面 +{round(h_mm)} / 顶收口 {round(spec.wrap.top_scribe_mm)}mm", INK),
        (fx1 - mod.upper.led_front_offset_mm * s, sz(led_z), f"暗藏3000K防眩灯槽(距前口{round(mod.upper.led_front_offset_mm)}mm)", MEP_RED),
        (sy(0.0), sz(min(h_mm - 180.0, led_z - 160.0)), f"{round(mod.upper.shelf_thick_mm)}mm层板 / {round(spec.carcass_thick_mm)}mm柜体板", INK),
        (wx0 + (spec.back_void_mm + spec.back_thick_mm * 0.5) * s, sz(h_mm * 0.52), f"{round(spec.back_thick_mm)}mm拉槽背板 + {round(spec.back_void_mm)}mm防潮走线腔", INK),
        (fx1, sz(spec.toe_kick_mm + mod.lower.height_mm + mod.lower.ledge_thick_mm * 0.5), f"{round(mod.lower.ledge_thick_mm)}mm台面挑檐(外探{round(mod.lower.ledge_overhang_mm)}mm)", INK),
        (sy(5.0), sz(spec.toe_kick_mm + max(120.0, mod.lower.height_mm * 0.5)), f"{round(spec.carcass_thick_mm)}mm活动层板 + 20mm格栅门板", INK),
        (fx1 - spec.toe_recess_mm * s, sz(spec.toe_kick_mm * 0.5), f"{round(spec.toe_kick_mm)}mm踢脚线(内退{round(spec.toe_recess_mm)}mm)", INK),
        (fx1, sz(0.0), "完成地面 ±0.000", INK),
    ], key=lambda item: item[1])
    prev_y = by + 56.0
    for px_c, py_c, txt, col in callouts:
        prev_y = max(py_c, prev_y + 30.0)
        _leader(out, px_c, py_c, fx1 + 42.0, prev_y, txt, col)


def _draw_schedule(out: list[str], compiled: CompiledMillwork, bx: float, by: float, bw: float, bh: float) -> None:
    spec, hw = compiled.spec, compiled.hardware
    w_mm, d_mm, h_mm = spec.overall_mm
    tx, ty, tw = bx + 20.0, by + 54.0, bw - 40.0
    rows = [
        ("18mm 柜体板 (侧板/中立板/活动板)", f"{hw.board_18mm_m2:.2f} ㎡"), ("25mm 层板/套框 (加厚展示板/外框)", f"{hw.board_25mm_m2:.2f} ㎡"),
        ("9mm 拉槽背板 (四边嵌入式)", f"{hw.back_9mm_m2:.2f} ㎡"), ("门板 (凹凸格栅/造型门板)", f"{hw.door_front_m2:.2f} ㎡"),
        ("钢化玻璃层板 (超白玻)", f"{hw.glass_shelf_m2:.2f} ㎡"), ("同色PUR封边延米", f"{hw.edge_banding_m:.1f} m"),
        ("阻尼缓冲铰链 (颗)", f"{hw.soft_close_hinges} 颗"), ("金属层板托 (颗)", f"{hw.shelf_pins} 颗"),
        ("嵌入式LED灯带 (3000K防眩, m)", f"{hw.led_strip_m:.2f} m"), ("24V驱动电源 (超薄恒压, 台)", f"{hw.led_drivers_24v} 台"),
    ]
    ry0, rh = ty + 76.0, 32.0
    out.append(f'<rect x="{tx:.1f}" y="{ty:.1f}" width="{tw:.1f}" height="62" fill="#F2EDE3" stroke="{INK}" stroke-width="1.1"/><text x="{tx + 14:.1f}" y="{ty + 25:.1f}" fill="{INK}" font-size="14.5" font-weight="700">柜体名称：{escape(spec.title)} ({escape(spec.unit_id)})</text><text x="{tx + 14:.1f}" y="{ty + 48:.1f}" fill="#334E68" font-size="12.5" font-weight="600">成品总尺寸：W {round(w_mm)} × D {round(d_mm)} × H {round(h_mm)} mm   |   所属空间：{escape(spec.room_id)}</text>')
    out.append(f'<rect x="{tx:.1f}" y="{ry0:.1f}" width="{tw:.1f}" height="{rh:.1f}" fill="{INK}"/><text x="{tx + 14:.1f}" y="{ry0 + 21:.1f}" fill="{PAPER}" font-size="12" font-weight="700">材料与五金定额项目 (SCHEDULE ITEM)</text><text x="{tx + tw - 14:.1f}" y="{ry0 + 21:.1f}" fill="{PAPER}" font-size="12" font-weight="700" text-anchor="end">设计工程量</text>')
    for idx, (k, v) in enumerate(rows):
        ry = ry0 + (idx + 1) * rh
        out.append(f'<rect x="{tx:.1f}" y="{ry:.1f}" width="{tw:.1f}" height="{rh:.1f}" fill="{PAPER if idx % 2 == 0 else "#F2EDE3"}" stroke="#CBD5E1" stroke-width="0.8"/><text x="{tx + 14:.1f}" y="{ry + 21:.1f}" fill="{INK}" font-size="12">{escape(k)}</text><text x="{tx + tw - 14:.1f}" y="{ry + 21:.1f}" fill="{DIM_BLUE}" font-size="12.5" font-weight="700" text-anchor="end">{escape(v)}</text>')
    ny, by_note = ry0 + (len(rows) + 1) * rh + 16.0, ry0 + (len(rows) + 1) * rh + 44.0
    swatches = [(WALNUT, "胡桃木柜体"), (CHAMPAGNE, "香槟格栅/包柱"), (PEARL, "贝母背板"), (GLASS, "超白玻璃"), (MEP_RED, "LED/24V机电")]
    out.extend(f'<rect x="{tx + i * 144:.1f}" y="{ny:.1f}" width="16" height="16" rx="2" fill="{c}" stroke="{INK}" stroke-width="0.9"/><text x="{tx + i * 144 + 22:.1f}" y="{ny + 12.5:.1f}" fill="{INK}" font-size="11">{lb}</text>' for i, (c, lb) in enumerate(swatches))
    notes = [
        "工艺说明：板件未注公差±0.5mm，靠墙留收口条，背板拉槽前移18mm防潮走线。",
        f"1. 墙侧预留 {round(spec.wrap.wall_scribe_mm)}mm、顶面预留 {round(spec.wrap.top_scribe_mm)}mm 同色收口条现场裁切贴合。",
        f"2. 层板底暗藏3000K防眩灯槽(距前口{round(spec.modules[0].upper.led_front_offset_mm)}mm)，弱电线经背板后18mm走线腔汇入24V驱动盒。",
        "3. 现场下单前须复尺核对墙顶地完成面垂直平整度及强弱电预留点位。",
    ]
    out.extend([f'<rect x="{tx:.1f}" y="{by_note:.1f}" width="{tw:.1f}" height="{max(92.0, by + bh - by_note - 16.0):.1f}" fill="#F6F2EA" stroke="{INK}" stroke-width="1.0"/>', *(f'<text x="{tx + 12:.1f}" y="{by_note + 22 + i * 21:.1f}" fill="{INK}" font-size="11.2" font-weight="{"700" if i == 0 else "400"}">{escape(ln)}</text>' for i, ln in enumerate(notes))])


def render_millwork_shop_svg(compiled: CompiledMillwork, out_svg: Path, *, render_png: bool = True) -> dict[str, object]:
    """Render a 4-in-1 + schedule architectural millwork shop drawing SVG (and PNG via rsvg-convert)."""
    out_svg = Path(out_svg)
    out_svg.parent.mkdir(parents=True, exist_ok=True)
    spec = compiled.spec
    w_mm, d_mm, h_mm = spec.overall_mm
    x_sec = (compiled.module_spans_x_mm[0][1] + compiled.module_spans_x_mm[0][2]) / 2.0 if compiled.module_spans_x_mm else 0.0
    z_plan = (spec.toe_kick_mm + spec.modules[0].lower.height_mm * 0.5) if spec.modules[0].lower.height_mm > 120.0 else (h_mm * 0.42)
    out = [
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 2600 1920" width="2600" height="1920" font-family="PingFang SC,Hiragino Sans GB,Microsoft YaHei,Noto Sans CJK SC,sans-serif">',
        f'<rect x="0" y="0" width="2600" height="1920" fill="{PAPER}"/><rect x="20" y="20" width="2560" height="1880" fill="none" stroke="{INK}" stroke-width="2.6"/><rect x="28" y="28" width="2544" height="1864" fill="none" stroke="{INK}" stroke-width="1.1"/><rect x="28" y="28" width="2544" height="58" fill="{INK}"/>',
        f'<text x="48" y="64" fill="{PAPER}" font-size="21" font-weight="700">定制柜体深化施工图 · MILLWORK SHOP DRAWING — {escape(spec.title)}</text><text x="2552" y="63" fill="{CHAMPAGNE}" font-size="14" font-weight="600" text-anchor="end">图号 MW-{escape(spec.unit_id.upper())}  |  W{round(w_mm)}×D{round(d_mm)}×H{round(h_mm)} mm  |  单位: mm</text>',
    ]
    _panel_frame(out, 28, 86, 1272, 1012, "01 正面闭门外观立面图 (Closed Front Elevation)", "正投影立面 · 门板闭合态")
    _draw_elevation(out, compiled, 28, 86, 1272, 1012, internal=False, x_sec_mm=x_sec, z_plan_mm=z_plan)
    _panel_frame(out, 1300, 86, 1272, 1012, "02 去门内部板件净空与水电点位图 (Internal Carcass & MEP Elevation — Doors Hidden)", "隐藏门板 · 净空与机电定位")
    _draw_elevation(out, compiled, 1300, 86, 1272, 1012, internal=True, x_sec_mm=x_sec, z_plan_mm=z_plan)
    _panel_frame(out, 28, 1098, 990, 794, "03 1-1 水平横剖大样图 (Horizontal Plan Section @ Base/Curio)", f"剖切标高 +{round(z_plan)}mm")
    _draw_plan_section(out, compiled, 28, 1098, 990, 794, z_plan)
    _panel_frame(out, 1018, 1098, 780, 794, "04 A-A 垂直纵剖大样图 (Vertical Cross Section)", "节点构造与防眩灯槽大样")
    _draw_vert_section(out, compiled, 1018, 1098, 780, 794, x_sec)
    _panel_frame(out, 1798, 1098, 774, 794, "05 板材五金定额与工艺说明表 (Material & Hardware Schedule)", "板材面积 · 五金清单 · 收口标准")
    _draw_schedule(out, compiled, 1798, 1098, 774, 794)
    out.append("</svg>")
    out_svg.write_text("\n".join(out), encoding="utf-8")

    png_path: Path | None = None
    if render_png and (rsvg := shutil.which("rsvg-convert")):
        candidate = out_svg.with_suffix(".png")
        proc = subprocess.run([rsvg, "-w", "2600", "-o", str(candidate), str(out_svg)], capture_output=True, text=True, check=False)
        if proc.returncode != 0:
            raise RuntimeError(f"rsvg-convert failed (rc={proc.returncode}) for {out_svg}: {proc.stderr.strip()}")
        png_path = candidate
    return {"ok": True, "unit_id": spec.unit_id, "svg_path": str(out_svg), "png_path": str(png_path) if png_path else None}
