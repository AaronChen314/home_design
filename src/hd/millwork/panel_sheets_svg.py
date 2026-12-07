"""Factory single-panel CNC machining cards & 1220x2440 master-sheet nesting SVG/PNG blueprint generator."""

from __future__ import annotations

from html import escape
import math, shutil, subprocess  # noqa: E401
from pathlib import Path
from hd.millwork.panel_spec import BoardDrillHole, BoardGroove, CompiledPanelPackage, MachinedBoardType, NestedMasterSheet

PAPER, CARD_BG, INK, MUTED = "#FAF8F4", "#FDFBF7", "#1E242B", "#52606D"
BLUE, GREEN, LED_RED, RABBET_BRN = "#1D5B9B", "#1B7F4B", "#C85A17", "#7A3E1D"
WALNUT_TAN, DOOR_CHAMP, PEARL_FILL, GLASS_FILL = "#DFCCB7", "#EFE8DC", "#ECEAE4", "#DCF0F7"
FONT_STACK = "PingFang SC,Hiragino Sans GB,Microsoft YaHei,Noto Sans CJK SC,sans-serif"


def _board_fill(material: str, role: str = "") -> str:
    mat = material.lower()
    if "glass" in mat or role == "glass_shelf":
        return GLASS_FILL
    if "pearl" in mat or "mosaic" in mat:
        return PEARL_FILL
    if "door" in mat or "champagne" in mat or "cream" in mat or (role in {"door_front", "wrap_trim", "wrap_pilaster", "ledge"} and "walnut" not in mat):
        return DOOR_CHAMP
    return WALNUT_TAN if "walnut" in mat else "#E6DEC8"


def _clip(text: str, max_len: int) -> str:
    return text if len(text) <= max_len else text[: max_len - 1] + "…"


def _dim_h(out: list[str], x0: float, x1: float, y: float, text: str, ref_y: float | None = None) -> None:
    if abs(x1 - x0) < 4.0:
        return
    if ref_y is not None:
        ey = y + (4.5 if y > ref_y else -4.5)
        out.extend(f'<line x1="{px:.1f}" y1="{ref_y:.1f}" x2="{px:.1f}" y2="{ey:.1f}" stroke="{BLUE}" stroke-width="0.75" stroke-opacity="0.55"/>' for px in (x0, x1))
    mx, tw = (x0 + x1) / 2.0, max(28.0, len(text) * 7.2 + 10.0)
    out.append(f'<line x1="{x0:.1f}" y1="{y:.1f}" x2="{x1:.1f}" y2="{y:.1f}" stroke="{BLUE}" stroke-width="1.1"/>' + "".join(f'<line x1="{px - 3.6:.1f}" y1="{y + 3.6:.1f}" x2="{px + 3.6:.1f}" y2="{y - 3.6:.1f}" stroke="{BLUE}" stroke-width="1.4"/>' for px in (x0, x1)))
    out.append(f'<rect x="{mx - tw / 2:.1f}" y="{y - 8.0:.1f}" width="{tw:.1f}" height="14.5" rx="2" fill="{CARD_BG}"/><text x="{mx:.1f}" y="{y + 3.8:.1f}" fill="{BLUE}" font-size="11.2" font-weight="700" text-anchor="middle">{escape(text)}</text>')


def _dim_v(out: list[str], x: float, y0: float, y1: float, text: str, ref_x: float | None = None) -> None:
    if abs(y1 - y0) < 4.0:
        return
    if ref_x is not None:
        ex = x + (4.5 if x > ref_x else -4.5)
        out.extend(f'<line x1="{ref_x:.1f}" y1="{py:.1f}" x2="{ex:.1f}" y2="{py:.1f}" stroke="{BLUE}" stroke-width="0.75" stroke-opacity="0.55"/>' for py in (y0, y1))
    my, tw = (y0 + y1) / 2.0, max(26.0, len(text) * 7.0 + 9.0)
    out.append(f'<line x1="{x:.1f}" y1="{y0:.1f}" x2="{x:.1f}" y2="{y1:.1f}" stroke="{BLUE}" stroke-width="1.1"/>' + "".join(f'<line x1="{x - 3.6:.1f}" y1="{py + 3.6:.1f}" x2="{x + 3.6:.1f}" y2="{py - 3.6:.1f}" stroke="{BLUE}" stroke-width="1.4"/>' for py in (y0, y1)))
    out.append(f'<g transform="translate({x:.1f},{my:.1f}) rotate(-90)"><rect x="{-tw / 2:.1f}" y="-8.0" width="{tw:.1f}" height="14.5" rx="2" fill="{CARD_BG}"/><text x="0" y="3.8" fill="{BLUE}" font-size="11.0" font-weight="700" text-anchor="middle">{escape(text)}</text></g>')


def _sheet_shell(w: int, h: int, title: str, right_meta: str, defs: str = "") -> list[str]:
    return [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" width="{w}" height="{h}" font-family="{FONT_STACK}">',
        *([f"<defs>{defs}</defs>"] if defs else []),
        f'<rect x="0" y="0" width="{w}" height="{h}" fill="{PAPER}"/><rect x="20" y="20" width="{w - 40}" height="{h - 40}" fill="none" stroke="{INK}" stroke-width="2.5"/><rect x="28" y="28" width="{w - 56}" height="{h - 56}" fill="none" stroke="{INK}" stroke-width="1.1"/><rect x="28" y="28" width="{w - 56}" height="58" fill="{INK}"/>',
        f'<text x="48" y="64" fill="{PAPER}" font-size="20.5" font-weight="700">{escape(title)}</text><text x="{w - 48}" y="63" fill="{DOOR_CHAMP}" font-size="13.5" font-weight="600" text-anchor="end">{escape(right_meta)}</text>',
        f'<rect x="28" y="86" width="{w - 56}" height="44" fill="#EFEAE0" stroke="{INK}" stroke-width="1.0"/>',
    ]


def _summarize_process(bt: MachinedBoardType) -> str:
    eb = [k for k, v in (("上", bt.edges.top_mm), ("下", bt.edges.bottom_mm), ("左", bt.edges.left_mm), ("右", bt.edges.right_mm)) if v >= 1.0]
    eb_txt = "四边1.0PUR" if len(eb) == 4 else (f"{''.join(eb)}边1.0PUR" if eb else "免封边")
    eb_txt = f"{eb_txt}({bt.edges.code})" if bt.edges.code else eb_txt
    counts = [
        ("LED灯槽", sum(1 for g in bt.grooves if g.kind == "led_slot")), ("背板拉槽", sum(1 for g in bt.grooves if g.kind == "back_rabbet")),
        ("半圆格栅面", sum(1 for g in bt.grooves if g.kind == "flute_array")), ("Ø35铰杯", sum(1 for h in bt.holes if h.kind == "hinge_cup_35")),
        ("连接孔", sum(1 for h in bt.holes if h.kind in {"cam_dowel", "hinge_base"})), ("Ø5销孔", sum(1 for h in bt.holes if h.kind == "shelf_pin_5")),
    ]
    ops = [lbl if lbl == "半圆格栅面" else f"{lbl}×{cnt}" for lbl, cnt in counts if cnt > 0]
    return _clip(f"封边: {eb_txt} ｜ 工艺: {' · '.join(ops) if ops else '净裁开料'}", 68)


def _draw_grooves(out: list[str], grooves: list[BoardGroove], bx0: float, by0: float, rw: float, rh: float, l_mm: float, w_mm: float) -> None:
    px, py, smin = (lambda xm: bx0 + (xm / l_mm) * rw), (lambda ym: by0 + rh - (ym / w_mm) * rh), min(rw / l_mm, rh / w_mm)  # noqa: E731
    for g in grooves:
        gx0, gy0, gx1, gy1 = px(g.x0_mm), py(g.y0_mm), px(g.x1_mm), py(g.y1_mm)
        horiz = abs(g.x1_mm - g.x0_mm) >= abs(g.y1_mm - g.y0_mm)
        if g.kind == "flute_array":
            xa, xb = max(bx0 + 2.0, min(gx0, gx1)), min(bx0 + rw - 2.0, max(gx0, gx1))
            ya, yb = max(by0 + 2.0, min(gy0, gy1)), min(by0 + rh - 2.0, max(gy0, gy1))
            out.extend(f'<line x1="{xa + k * 7.5:.1f}" y1="{ya:.1f}" x2="{xa + k * 7.5:.1f}" y2="{yb:.1f}" stroke="#A6947E" stroke-width="0.85" stroke-opacity="0.62"/>' for k in range(1, int((xb - xa) // 7.5) + 1) if xa + k * 7.5 < xb - 1.5)
        elif g.kind == "led_slot":
            bp = max(5.0, min(11.0, g.groove_width_mm * smin))
            if horiz:
                xa, xb, ym = max(bx0 + 1.0, min(gx0, gx1)), min(bx0 + rw - 1.0, max(gx0, gx1)), max(by0 + bp / 2 + 2.0, min(by0 + rh - bp / 2 - 2.0, (gy0 + gy1) / 2.0))
                out.append(f'<rect x="{xa:.1f}" y="{ym - bp / 2:.1f}" width="{max(2.0, xb - xa):.1f}" height="{bp:.1f}" fill="{LED_RED}" fill-opacity="0.22" stroke="{LED_RED}" stroke-width="0.75"/><line x1="{xa:.1f}" y1="{ym:.1f}" x2="{xb:.1f}" y2="{ym:.1f}" stroke="{LED_RED}" stroke-width="1.5" stroke-dasharray="5,3"/>')
            else:
                ya, yb, xm = max(by0 + 1.0, min(gy0, gy1)), min(by0 + rh - 1.0, max(gy0, gy1)), max(bx0 + bp / 2 + 2.0, min(bx0 + rw - bp / 2 - 2.0, (gx0 + gx1) / 2.0))
                out.append(f'<rect x="{xm - bp / 2:.1f}" y="{ya:.1f}" width="{bp:.1f}" height="{max(2.0, yb - ya):.1f}" fill="{LED_RED}" fill-opacity="0.22" stroke="{LED_RED}" stroke-width="0.75"/><line x1="{xm:.1f}" y1="{ya:.1f}" x2="{xm:.1f}" y2="{yb:.1f}" stroke="{LED_RED}" stroke-width="1.5" stroke-dasharray="5,3"/>')
        elif g.kind == "back_rabbet":
            hg = max(2.2, min(4.6, g.groove_width_mm * 0.5 * smin))
            if horiz:
                xa, xb, ym = max(bx0 + 1.0, min(gx0, gx1)), min(bx0 + rw - 1.0, max(gx0, gx1)), max(by0 + hg + 2.0, min(by0 + rh - hg - 2.0, (gy0 + gy1) / 2.0))
                out.append(f'<rect x="{xa:.1f}" y="{ym - hg:.1f}" width="{max(2.0, xb - xa):.1f}" height="{hg * 2:.1f}" fill="{RABBET_BRN}" fill-opacity="0.15"/>' + "".join(f'<line x1="{xa:.1f}" y1="{yl:.1f}" x2="{xb:.1f}" y2="{yl:.1f}" stroke="{RABBET_BRN}" stroke-width="1.15" stroke-dasharray="6,3"/>' for yl in (ym - hg, ym + hg)))
            else:
                ya, yb, xm = max(by0 + 1.0, min(gy0, gy1)), min(by0 + rh - 1.0, max(gy0, gy1)), max(bx0 + hg + 2.0, min(bx0 + rw - hg - 2.0, (gx0 + gx1) / 2.0))
                out.append(f'<rect x="{xm - hg:.1f}" y="{ya:.1f}" width="{hg * 2:.1f}" height="{max(2.0, yb - ya):.1f}" fill="{RABBET_BRN}" fill-opacity="0.15"/>' + "".join(f'<line x1="{xl:.1f}" y1="{ya:.1f}" x2="{xl:.1f}" y2="{yb:.1f}" stroke="{RABBET_BRN}" stroke-width="1.15" stroke-dasharray="6,3"/>' for xl in (xm - hg, xm + hg)))


def _draw_holes_and_ticks(out: list[str], holes: list[BoardDrillHole], bx0: float, by0: float, rw: float, rh: float, l_mm: float, w_mm: float, right_banded: bool) -> None:
    px, py = (lambda xm: bx0 + (xm / l_mm) * rw), (lambda ym: by0 + rh - (ym / w_mm) * rh)  # noqa: E731
    x_joints, y_joints = [], []
    for h in holes:
        hx, hy = max(bx0 + 3.5, min(bx0 + rw - 3.5, px(h.x_mm))), max(by0 + 3.5, min(by0 + rh - 3.5, py(h.y_mm)))
        if h.kind == "hinge_cup_35":
            out.append(f'<circle cx="{hx:.1f}" cy="{hy:.1f}" r="6.0" fill="{PAPER}" fill-opacity="0.92" stroke="{GREEN}" stroke-width="1.65"/><line x1="{hx - 8.2:.1f}" y1="{hy:.1f}" x2="{hx + 8.2:.1f}" y2="{hy:.1f}" stroke="{GREEN}" stroke-width="1.15"/><line x1="{hx:.1f}" y1="{hy - 8.2:.1f}" x2="{hx:.1f}" y2="{hy + 8.2:.1f}" stroke="{GREEN}" stroke-width="1.15"/>')
        elif h.kind == "shelf_pin_5":
            out.append(f'<circle cx="{hx:.1f}" cy="{hy:.1f}" r="2.3" fill="{BLUE}"/><line x1="{hx - 3.8:.1f}" y1="{hy:.1f}" x2="{hx + 3.8:.1f}" y2="{hy:.1f}" stroke="{BLUE}" stroke-width="0.9"/><line x1="{hx:.1f}" y1="{hy - 3.8:.1f}" x2="{hx:.1f}" y2="{hy + 3.8:.1f}" stroke="{BLUE}" stroke-width="0.9"/>')
        else:
            out.append(f'<circle cx="{hx:.1f}" cy="{hy:.1f}" r="3.2" fill="{PAPER}" stroke="{BLUE}" stroke-width="1.25"/><line x1="{hx - 4.8:.1f}" y1="{hy:.1f}" x2="{hx + 4.8:.1f}" y2="{hy:.1f}" stroke="{BLUE}" stroke-width="0.95"/><line x1="{hx:.1f}" y1="{hy - 4.8:.1f}" x2="{hx:.1f}" y2="{hy + 4.8:.1f}" stroke="{BLUE}" stroke-width="0.95"/>')
        if 42.0 < h.x_mm < l_mm - 42.0:
            x_joints.append(h.x_mm)
        if 38.0 < h.y_mm < w_mm - 38.0:
            y_joints.append(h.y_mm)

    last_tx, kept_x = -999.0, 0
    for xm in sorted({round(v, 1) for v in x_joints}):
        tx = px(xm)
        if tx - last_tx >= 44.0 and bx0 + 18.0 <= tx <= bx0 + rw - 18.0 and kept_x < 5:
            out.append(f'<line x1="{tx:.1f}" y1="{by0 - 7.5:.1f}" x2="{tx:.1f}" y2="{by0 - 11.5:.1f}" stroke="{BLUE}" stroke-width="0.9"/><text x="{tx:.1f}" y="{by0 - 13.5:.1f}" fill="{BLUE}" font-size="9.5" font-weight="600" text-anchor="middle">{round(xm)}</text>')
            last_tx, kept_x = tx, kept_x + 1

    last_ty, kept_y, by_mid = 99999.0, 0, by0 + rh / 2.0
    for ym in sorted({round(v, 1) for v in y_joints}):
        ty = py(ym)
        if last_ty - ty >= 22.0 and by0 + 10.0 <= ty <= by0 + rh - 10.0 and kept_y < 3 and (not right_banded or abs(ty - by_mid) >= 13.0):
            out.append(f'<line x1="{bx0 + rw + 4.0:.1f}" y1="{ty:.1f}" x2="{bx0 + rw + 10.0:.1f}" y2="{ty:.1f}" stroke="{MUTED}" stroke-width="0.85"/><text x="{bx0 + rw + 13.0:.1f}" y="{ty + 3.2:.1f}" fill="{MUTED}" font-size="9.2" font-weight="600">{round(ym)}</text>')
            last_ty, kept_y = ty, kept_y + 1


def _draw_board_card(out: list[str], bt: MachinedBoardType, cx: float, cy: float, cw: float, ch: float) -> None:
    out.append(f'<rect x="{cx:.1f}" y="{cy:.1f}" width="{cw:.1f}" height="{ch:.1f}" rx="4" fill="{CARD_BG}" stroke="{INK}" stroke-width="1.25"/><rect x="{cx:.1f}" y="{cy:.1f}" width="{cw:.1f}" height="56" rx="4" fill="#F1ECE1" stroke="{INK}" stroke-width="1.0"/>')
    out.append(f'<rect x="{cx + 12:.1f}" y="{cy + 8:.1f}" width="52" height="22" rx="3" fill="{INK}"/><text x="{cx + 38:.1f}" y="{cy + 23.5:.1f}" fill="{PAPER}" font-size="12.8" font-weight="700" text-anchor="middle">{escape(bt.board_type_id)}</text><text x="{cx + 72:.1f}" y="{cy + 24:.1f}" fill="{INK}" font-size="14.2" font-weight="700">{escape(_clip(bt.name, 21))}</text>')
    out.append(f'<rect x="{cx + cw - 88:.1f}" y="{cy + 8:.1f}" width="76" height="22" rx="11" fill="{BLUE}"/><text x="{cx + cw - 50:.1f}" y="{cy + 23.2:.1f}" fill="{PAPER}" font-size="12.2" font-weight="700" text-anchor="middle">× {bt.quantity} 件</text>')
    sub = _clip(f"{bt.material_label} ｜ 开料 {bt.length_mm:.0f} × {bt.width_mm:.0f} × {bt.thick_mm:.0f} mm ({bt.unit_area_m2:.2f}㎡/件)", 58)
    codes = _clip(",".join(bt.part_codes[:2]) + (f"+{len(bt.part_codes) - 2}" if len(bt.part_codes) > 2 else ""), 16)
    out.append(f'<text x="{cx + 12:.1f}" y="{cy + 46:.1f}" fill="#334E68" font-size="11.2" font-weight="600">{escape(sub)}</text><text x="{cx + cw - 12:.1f}" y="{cy + 46:.1f}" fill="{MUTED}" font-size="10.4" text-anchor="end">{escape(codes)}</text>')

    max_bw, max_bh = cw - 116.0, ch - 172.0
    s = min(max_bw / max(1.0, bt.length_mm), max_bh / max(1.0, bt.width_mm))
    rw, rh = max(44.0, min(max_bw, bt.length_mm * s)), max(42.0, min(max_bh, bt.width_mm * s))
    bx0, by0 = cx + 62.0 + (max_bw - rw) / 2.0, cy + 90.0 + (max_bh - rh) / 2.0
    bx1, by1, bmx, bmy = bx0 + rw, by0 + rh, bx0 + rw / 2.0, by0 + rh / 2.0
    fill = _board_fill(bt.material, bt.role)
    out.append(f'<rect x="{bx0:.1f}" y="{by0:.1f}" width="{rw:.1f}" height="{rh:.1f}" fill="{fill}" stroke="{INK}" stroke-width="1.35"/>')
    _draw_grooves(out, bt.grooves, bx0, by0, rw, rh, bt.length_mm, bt.width_mm)

    if "glass" not in bt.material.lower():
        if bt.grain_along_length:
            alen = min(76.0, max(26.0, rw * 0.36))
            gy = bmy - 11.0 if (rh >= 60.0 and any(abs((g.y0_mm + g.y1_mm) * 0.5 - bt.width_mm * 0.5) < bt.width_mm * 0.14 for g in bt.grooves if g.kind != "flute_array")) else bmy
            out.append(f'<rect x="{bmx - alen / 2 - 4:.1f}" y="{gy - 8.5:.1f}" width="{alen + 38:.1f}" height="15" rx="2" fill="{fill}" fill-opacity="0.82"/><line x1="{bmx - alen / 2:.1f}" y1="{gy - 1.5:.1f}" x2="{bmx + alen / 2 - 6:.1f}" y2="{gy - 1.5:.1f}" stroke="#5C4430" stroke-width="1.0"/><line x1="{bmx - alen / 2:.1f}" y1="{gy + 1.5:.1f}" x2="{bmx + alen / 2 - 6:.1f}" y2="{gy + 1.5:.1f}" stroke="#5C4430" stroke-width="1.0"/><polygon points="{bmx + alen / 2:.1f},{gy:.1f} {bmx + alen / 2 - 7:.1f},{gy - 3.8:.1f} {bmx + alen / 2 - 7:.1f},{gy + 3.8:.1f}" fill="#5C4430"/><text x="{bmx + alen / 2 + 5:.1f}" y="{gy + 3.5:.1f}" fill="#5C4430" font-size="10.2" font-weight="600">顺纹</text>')
        else:
            alen = min(42.0, max(20.0, rh * 0.44))
            out.append(f'<line x1="{bmx - 1.4:.1f}" y1="{bmy + alen / 2:.1f}" x2="{bmx - 1.4:.1f}" y2="{bmy - alen / 2 + 6:.1f}" stroke="#5C4430" stroke-width="1.0"/><line x1="{bmx + 1.4:.1f}" y1="{bmy + alen / 2:.1f}" x2="{bmx + 1.4:.1f}" y2="{bmy - alen / 2 + 6:.1f}" stroke="#5C4430" stroke-width="1.0"/><polygon points="{bmx:.1f},{bmy - alen / 2:.1f} {bmx - 3.8:.1f},{bmy - alen / 2 + 7:.1f} {bmx + 3.8:.1f},{bmy - alen / 2 + 7:.1f}" fill="#5C4430"/><text x="{bmx + 6:.1f}" y="{bmy + 3.5:.1f}" fill="#5C4430" font-size="10.0" font-weight="600">顺纹</text>')

    if bt.edges.top_mm >= 1.0:
        out.append(f'<line x1="{bx0:.1f}" y1="{by0:.1f}" x2="{bx1:.1f}" y2="{by0:.1f}" stroke="{BLUE}" stroke-width="3.4"/><polygon points="{bmx:.1f},{by0 - 0.8:.1f} {bmx - 4.4:.1f},{by0 - 6.8:.1f} {bmx + 4.4:.1f},{by0 - 6.8:.1f}" fill="{BLUE}"/>')
    if bt.edges.bottom_mm >= 1.0:
        out.append(f'<line x1="{bx0:.1f}" y1="{by1:.1f}" x2="{bx1:.1f}" y2="{by1:.1f}" stroke="{BLUE}" stroke-width="3.4"/><polygon points="{bmx:.1f},{by1 + 0.8:.1f} {bmx - 4.4:.1f},{by1 + 6.8:.1f} {bmx + 4.4:.1f},{by1 + 6.8:.1f}" fill="{BLUE}"/>')
    if bt.edges.left_mm >= 1.0:
        out.append(f'<line x1="{bx0:.1f}" y1="{by0:.1f}" x2="{bx0:.1f}" y2="{by1:.1f}" stroke="{BLUE}" stroke-width="3.4"/><polygon points="{bx0 - 0.8:.1f},{bmy:.1f} {bx0 - 6.8:.1f},{bmy - 4.4:.1f} {bx0 - 6.8:.1f},{bmy + 4.4:.1f}" fill="{BLUE}"/>')
    if bt.edges.right_mm >= 1.0:
        out.append(f'<line x1="{bx1:.1f}" y1="{by0:.1f}" x2="{bx1:.1f}" y2="{by1:.1f}" stroke="{BLUE}" stroke-width="3.4"/><polygon points="{bx1 + 0.8:.1f},{bmy:.1f} {bx1 + 6.8:.1f},{bmy - 4.4:.1f} {bx1 + 6.8:.1f},{bmy + 4.4:.1f}" fill="{BLUE}"/>')

    _draw_holes_and_ticks(out, bt.holes, bx0, by0, rw, rh, bt.length_mm, bt.width_mm, bt.edges.right_mm >= 1.0)
    _dim_h(out, bx0, bx1, by1 + 23.0, f"{bt.length_mm:.0f}", ref_y=by1 + 7.5)
    _dim_v(out, bx0 - 25.0, by0, by1, f"{bt.width_mm:.0f}", ref_x=bx0 - 7.5)
    fy = cy + ch - 34.0
    out.append(f'<rect x="{cx:.1f}" y="{fy:.1f}" width="{cw:.1f}" height="34" rx="3" fill="#F4EFE6" stroke="{INK}" stroke-width="0.9"/><text x="{cx + 12:.1f}" y="{fy + 21.5:.1f}" fill="{INK}" font-size="11.2" font-weight="600">{escape(_summarize_process(bt))}</text>')


def _draw_nested_sheet_card(out: list[str], sh: NestedMasterSheet, cx: float, cy: float, cw: float, ch: float) -> None:
    hdr = f"{sh.sheet_id} ｜ {sh.material_label} ({sh.thick_mm:.0f}mm厚) — 规格 {sh.sheet_length_mm:.0f}×{sh.sheet_width_mm:.0f}mm ｜ 利用率 {sh.utilization_pct:.1f}% ({len(sh.placements)}件)"
    out.append(f'<rect x="{cx:.1f}" y="{cy:.1f}" width="{cw:.1f}" height="{ch:.1f}" rx="4" fill="{CARD_BG}" stroke="{INK}" stroke-width="1.3"/><rect x="{cx:.1f}" y="{cy:.1f}" width="{cw:.1f}" height="50" rx="4" fill="#F1ECE1" stroke="{INK}" stroke-width="1.0"/>')
    out.append(f'<text x="{cx + 16:.1f}" y="{cy + 31:.1f}" fill="{INK}" font-size="14.5" font-weight="700">{escape(hdr)}</text><rect x="{cx + cw - 152:.1f}" y="{cy + 13:.1f}" width="136" height="24" rx="12" fill="{BLUE}"/><text x="{cx + cw - 84:.1f}" y="{cy + 29.5:.1f}" fill="{PAPER}" font-size="11.8" font-weight="700" text-anchor="middle">净用 {sh.used_area_m2:.2f} ㎡</text>')

    max_sw, max_sh = cw - 104.0, ch - 124.0
    s = min(max_sw / max(1.0, sh.sheet_length_mm), max_sh / max(1.0, sh.sheet_width_mm))
    sw, sh_px, trim_px = sh.sheet_length_mm * s, sh.sheet_width_mm * s, max(3.0, sh.trim_mm * s)
    sx0, sy0 = cx + 66.0 + (max_sw - sw) / 2.0, cy + 72.0 + (max_sh - sh_px) / 2.0
    out.append(f'<rect x="{sx0:.1f}" y="{sy0:.1f}" width="{sw:.1f}" height="{sh_px:.1f}" fill="url(#wasteHatch)" stroke="{INK}" stroke-width="1.8"/><rect x="{sx0 + trim_px:.1f}" y="{sy0 + trim_px:.1f}" width="{max(2.0, sw - 2 * trim_px):.1f}" height="{max(2.0, sh_px - 2 * trim_px):.1f}" fill="none" stroke="{MUTED}" stroke-width="1.0" stroke-dasharray="6,4"/>')

    fill = _board_fill(sh.material)
    for pl in sh.placements:
        rx, ry = sx0 + pl.x_mm * s, sy0 + (sh.sheet_width_mm - pl.y_mm - pl.h_mm) * s
        rw, rh = max(1.5, pl.w_mm * s), max(1.5, pl.h_mm * s)
        out.append(f'<rect x="{rx:.1f}" y="{ry:.1f}" width="{rw:.1f}" height="{rh:.1f}" fill="{fill}" stroke="{INK}" stroke-width="1.25"/>')
        mcx, mcy, rot = rx + rw / 2.0, ry + rh / 2.0, (rh > rw * 1.35 and rw < 96.0)
        aw, ah = ((rh, rw) if rot else (rw, rh))[0] - 8.0, ((rh, rw) if rot else (rw, rh))[1] - 4.0
        xf = f"translate({mcx:.1f},{mcy:.1f}) rotate(-90)" if rot else f"translate({mcx:.1f},{mcy:.1f})"
        sz_lbl = f"{pl.w_mm:.0f}×{pl.h_mm:.0f}"
        if ah >= 42.0 and aw >= 62.0:
            top_lbl = f"{pl.board_type_id} · {_clip(pl.name, 7)}" if aw >= 136.0 else pl.board_type_id
            fs1, fs2 = min(13.2, max(8.5, aw / max(4.0, len(top_lbl) * 0.88))), min(11.2, max(8.0, aw / max(4.5, len(sz_lbl) * 0.68)))
            out.append(f'<g transform="{xf}"><text x="0" y="-5.5" fill="{INK}" font-size="{fs1:.1f}" font-weight="700" text-anchor="middle">{escape(top_lbl)}</text><text x="0" y="9.5" fill="#334E68" font-size="{fs2:.1f}" font-weight="600" text-anchor="middle">{sz_lbl}</text></g>')
            if ah >= 54.0 and "glass" not in sh.material.lower():
                if pl.grain_along_x and rw >= 44.0:
                    al, gy = min(38.0, rw * 0.32), mcy + min(19.0, rh * 0.34)
                    out.append(f'<line x1="{mcx - al / 2:.1f}" y1="{gy:.1f}" x2="{mcx + al / 2 - 4:.1f}" y2="{gy:.1f}" stroke="#6E553E" stroke-width="0.95"/><polygon points="{mcx + al / 2:.1f},{gy:.1f} {mcx + al / 2 - 5:.1f},{gy - 2.5:.1f} {mcx + al / 2 - 5:.1f},{gy + 2.5:.1f}" fill="#6E553E"/>')
                elif not pl.grain_along_x and rh >= 44.0:
                    al, gx = min(34.0, rh * 0.30), mcx + min(26.0, rw * 0.34)
                    out.append(f'<line x1="{gx:.1f}" y1="{mcy + al / 2:.1f}" x2="{gx:.1f}" y2="{mcy - al / 2 + 4:.1f}" stroke="#6E553E" stroke-width="0.95"/><polygon points="{gx:.1f},{mcy - al / 2:.1f} {gx - 2.5:.1f},{mcy - al / 2 + 5:.1f} {gx + 2.5:.1f},{mcy - al / 2 + 5:.1f}" fill="#6E553E"/>')
        elif ah >= 14.0 and aw >= 42.0:
            comb = f"{pl.board_type_id} {sz_lbl}"
            if (fs := min(11.2, ah * 0.62, aw / max(4.0, len(comb) * 0.64))) >= 6.5:
                out.append(f'<g transform="{xf}"><text x="0" y="{fs * 0.35:.1f}" fill="{INK}" font-size="{fs:.1f}" font-weight="700" text-anchor="middle">{escape(comb)}</text></g>')
        elif ah >= 9.0 and aw >= 18.0 and (fs := min(9.5, ah * 0.72, aw / max(2.2, len(pl.board_type_id) * 0.70))) >= 5.5:
            out.append(f'<g transform="{xf}"><text x="0" y="{fs * 0.35:.1f}" fill="{INK}" font-size="{fs:.1f}" font-weight="700" text-anchor="middle">{escape(pl.board_type_id)}</text></g>')

    _dim_h(out, sx0, sx0 + sw, sy0 + sh_px + 25.0, f"{sh.sheet_length_mm:.0f}", ref_y=sy0 + sh_px + 4.0)
    _dim_v(out, sx0 - 26.0, sy0, sy0 + sh_px, f"{sh.sheet_width_mm:.0f}", ref_x=sx0 - 4.0)


def _rasterize_png(svg_path: Path, render_png: bool) -> Path | None:
    if not render_png or not (rsvg := shutil.which("rsvg-convert")):
        return None
    png_path = svg_path.with_suffix(".png")
    proc = subprocess.run([rsvg, "-w", "2600", "-o", str(png_path), str(svg_path)], capture_output=True, text=True, check=False)
    if proc.returncode != 0:
        raise RuntimeError(f"rsvg-convert failed (rc={proc.returncode}) for {svg_path}: {proc.stderr.strip()}")
    return png_path


def render_panel_drawings_svg(pkg: CompiledPanelPackage, out_dir: Path, *, render_png: bool = True) -> dict[str, object]:
    """Generate Sheet A (single-part CNC machining grid) and Sheet B (1220x2440 master-sheet nesting) SVGs & PNGs."""
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    w_px, ly = 2600, 108.0

    cols_a, cw_a, ch_a, gx_a, gy_a = 4, 615.0, 348.0, 16.0, 16.0
    rows_a = max(1, math.ceil(max(1, len(pkg.board_types)) / cols_a))
    h_a = int(146 + rows_a * ch_a + (rows_a - 1) * gy_a + 44)
    meta_a = f"总开料件数 {pkg.total_cut_parts} 件 ｜ 归并板件图号 {pkg.unique_board_types} 种 ｜ 单位: mm"
    svg_a = _sheet_shell(w_px, h_a, f"木作拆单分件工艺图 · PANEL MACHINING & DRILLING SHEET — {pkg.title}", meta_a)
    svg_a.append(
        f'<line x1="52" y1="{ly:.1f}" x2="86" y2="{ly:.1f}" stroke="{BLUE}" stroke-width="3.6"/><polygon points="69,{ly - 1:.1f} 64,{ly - 7:.1f} 74,{ly - 7:.1f}" fill="{BLUE}"/><text x="95" y="{ly + 4.5:.1f}" fill="{INK}" font-size="12.2" font-weight="600">粗蓝边 = 1.0mm同色PUR封边</text>'
        f'<rect x="330" y="{ly - 5:.1f}" width="32" height="10" fill="{LED_RED}" fill-opacity="0.24" stroke="{LED_RED}" stroke-width="0.7"/><line x1="330" y1="{ly:.1f}" x2="362" y2="{ly:.1f}" stroke="{LED_RED}" stroke-width="1.6" stroke-dasharray="5,3"/><text x="372" y="{ly + 4.5:.1f}" fill="{INK}" font-size="12.2" font-weight="600">红虚槽 = LED灯槽/背板拉槽</text>'
        f'<circle cx="608" cy="{ly:.1f}" r="6" fill="{PAPER}" stroke="{GREEN}" stroke-width="1.6"/><line x1="600" y1="{ly:.1f}" x2="616" y2="{ly:.1f}" stroke="{GREEN}" stroke-width="1.1"/><line x1="608" y1="{ly - 8:.1f}" x2="608" y2="{ly + 8:.1f}" stroke="{GREEN}" stroke-width="1.1"/><text x="624" y="{ly + 4.5:.1f}" fill="{INK}" font-size="12.2" font-weight="600">绿圆⊕ = Ø35铰链杯孔</text>'
        f'<circle cx="826" cy="{ly:.1f}" r="3.2" fill="{PAPER}" stroke="{BLUE}" stroke-width="1.3"/><line x1="820" y1="{ly:.1f}" x2="832" y2="{ly:.1f}" stroke="{BLUE}" stroke-width="1.0"/><line x1="826" y1="{ly - 6:.1f}" x2="826" y2="{ly + 6:.1f}" stroke="{BLUE}" stroke-width="1.0"/><text x="840" y="{ly + 4.5:.1f}" fill="{INK}" font-size="12.2" font-weight="600">蓝十字 = 三合一连接孔/Ø5层板销孔</text>'
        f'<text x="1125" y="{ly + 4.5:.1f}" fill="#5C4430" font-size="12.2" font-weight="700">══▶ 顺纹方向</text>'
        f'<text x="2552" y="{ly + 4.5:.1f}" fill="{MUTED}" font-size="11.8" font-weight="600" text-anchor="end">图号 PM-{escape(pkg.unit_id.upper())}-01 ｜ 未注公差 ±0.5mm · 坐标基准: 板件左下角(0,0)</text>'
    )
    for idx, bt in enumerate(pkg.board_types):
        _draw_board_card(svg_a, bt, 46.0 + (idx % cols_a) * (cw_a + gx_a), 146.0 + (idx // cols_a) * (ch_a + gy_a), cw_a, ch_a)
    svg_a.append("</svg>")
    path_a = out_dir / f"{pkg.unit_id}_01_分件加工孔槽大样图.svg"
    path_a.write_text("\n".join(svg_a), encoding="utf-8")
    png_a = _rasterize_png(path_a, render_png)

    cols_b, cw_b, ch_b, gx_b, gy_b = 2, 1242.0, 696.0, 24.0, 20.0
    rows_b = max(1, math.ceil(max(1, len(pkg.nested_sheets)) / cols_b))
    h_b = int(146 + rows_b * ch_b + (rows_b - 1) * gy_b + 44)
    kerf, trim = (pkg.nested_sheets[0].kerf_mm, pkg.nested_sheets[0].trim_mm) if pkg.nested_sheets else (4.0, 5.0)
    meta_b = f"合计用板 {pkg.total_sheets} 张 ｜ 综合板材利用率 {pkg.overall_utilization_pct:.1f}% ｜ 锯缝 Kerf={kerf:.0f}mm · 四周修边 Trim={trim:.0f}mm"
    hatch_def = '<pattern id="wasteHatch" width="12" height="12" patternUnits="userSpaceOnUse" patternTransform="rotate(45)"><rect width="12" height="12" fill="#EAE6DF"/><line x1="0" y1="0" x2="0" y2="12" stroke="#B8C0CC" stroke-width="1.5"/></pattern>'
    svg_b = _sheet_shell(w_px, h_b, f"标准大板开料排版套料图 · 1220×2440 MASTER SHEET NESTING — {pkg.title}", meta_b, defs=hatch_def)
    svg_b.append(
        f'<rect x="52" y="{ly - 8:.1f}" width="22" height="15" fill="{WALNUT_TAN}" stroke="{INK}" stroke-width="1"/><text x="82" y="{ly + 4.5:.1f}" fill="{INK}" font-size="12.2" font-weight="600">胡桃木柜体板</text>'
        f'<rect x="195" y="{ly - 8:.1f}" width="22" height="15" fill="{DOOR_CHAMP}" stroke="{INK}" stroke-width="1"/><text x="225" y="{ly + 4.5:.1f}" fill="{INK}" font-size="12.2" font-weight="600">香槟门板/套框</text>'
        f'<rect x="348" y="{ly - 8:.1f}" width="22" height="15" fill="{PEARL_FILL}" stroke="{INK}" stroke-width="1"/><text x="378" y="{ly + 4.5:.1f}" fill="{INK}" font-size="12.2" font-weight="600">贝母/饰面背板</text>'
        f'<rect x="502" y="{ly - 8:.1f}" width="26" height="15" fill="url(#wasteHatch)" stroke="{INK}" stroke-width="1"/><text x="536" y="{ly + 4.5:.1f}" fill="{INK}" font-size="12.2" font-weight="600">斜纹 = 余料/废料区</text>'
        f'<rect x="690" y="{ly - 7:.1f}" width="26" height="13" fill="none" stroke="{MUTED}" stroke-width="1.1" stroke-dasharray="5,3"/><text x="724" y="{ly + 4.5:.1f}" fill="{INK}" font-size="12.2" font-weight="600">内虚框 = {trim:.0f}mm四周修边线 · 件间留 {kerf:.0f}mm 锯缝</text>'
        f'<text x="2552" y="{ly + 4.5:.1f}" fill="{MUTED}" font-size="11.8" font-weight="600" text-anchor="end">图号 PM-{escape(pkg.unit_id.upper())}-02 ｜ 同材质同厚度分张套料 · 严格顺纹排版</text>'
    )
    for idx, sh in enumerate(pkg.nested_sheets):
        _draw_nested_sheet_card(svg_b, sh, 46.0 + (idx % cols_b) * (cw_b + gx_b), 146.0 + (idx // cols_b) * (ch_b + gy_b), cw_b, ch_b)
    svg_b.append("</svg>")
    path_b = out_dir / f"{pkg.unit_id}_02_标准大板开料套料排版图.svg"
    path_b.write_text("\n".join(svg_b), encoding="utf-8")
    png_b = _rasterize_png(path_b, render_png)
    return {"ok": True, "unit_id": pkg.unit_id, "machining_svg_path": str(path_a), "machining_png_path": str(png_a) if png_a else None, "nesting_svg_path": str(path_b), "nesting_png_path": str(png_b) if png_b else None, "svg_paths": [str(path_a), str(path_b)], "png_paths": [str(p) for p in (png_a, png_b) if p is not None]}
