"""Deterministic 3D-adjacency CNC machining feature extractor and 1220x2440mm master-sheet nesting optimizer."""

from __future__ import annotations

from typing import Literal, NamedTuple

from hd.millwork.panel_spec import BoardDrillHole, BoardGroove, CompiledPanelPackage, EdgeBandFlags, MachinedBoardType, NestedMasterSheet, PlacedNestRect
from hd.millwork.presets_living import _FINISH_LABELS
from hd.millwork.spec import CompiledMillwork, PanelPart

Axis3D = Literal["X", "Y", "Z"]
_WOOD_GRAINS = {"walnut", "oak", "ash", "teak", "cherry"}
_Board2D = NamedTuple("_Board2D", [
    ("part", PanelPart), ("t_axis", Axis3D), ("x_axis", Axis3D), ("y_axis", Axis3D),
    ("bounds", tuple[float, float, float, float, float, float]),
    ("length_mm", float), ("width_mm", float), ("thick_mm", float), ("grain_along_length", bool), ("mod_cx", float),
])


def _box6(p: PanelPart) -> tuple[float, float, float, float, float, float]:
    cx, cy, cz = p.center_mm
    sx, sy, sz = p.size_mm
    return (cx - sx / 2.0, cx + sx / 2.0, cy - sy / 2.0, cy + sy / 2.0, cz - sz / 2.0, cz + sz / 2.0)


def _ov(a0: float, a1: float, b0: float, b1: float) -> float:
    return min(a1, b1) - max(a0, b0)


def _project_2d(part: PanelPart, mod_centers: dict[str, float]) -> _Board2D:
    sx, sy, sz = part.size_mm
    axes: list[tuple[Axis3D, float]] = [("X", sx), ("Y", sy), ("Z", sz)]
    t_axis, thick = axes[min(range(3), key=lambda i: (axes[i][1], 1 if axes[i][0] == part.grain_axis else 0))]
    if t_axis == "Z":
        x_ax, y_ax, ln, wd = ("Y", "X", sy, sx) if part.grain_axis == "Y" else ("X", "Y", sx, sy)
    elif t_axis == "X":
        x_ax, y_ax, ln, wd = ("Y", "Z", sy, sz) if part.grain_axis == "Y" else ("Z", "Y", sz, sy)
    else:
        x_len = part.grain_axis == "X" or (sx > 1210.0 >= sz) or (part.grain_axis != "Z" and sx >= sz)
        x_ax, y_ax, ln, wd = ("X", "Z", sx, sz) if x_len else ("Z", "X", sz, sx)
    return _Board2D(
        part, t_axis, x_ax, y_ax, _box6(part), round(ln, 1), round(wd, 1), round(thick, 1),
        part.grain_axis != "NONE", mod_centers.get(part.module_id, part.center_mm[0]),
    )


def _pt2d(b: _Board2D, x3: float, y3: float, z3: float) -> tuple[float, float]:
    x0, _, y0, _, z0, _ = b.bounds
    loc = {"X": x3 - x0, "Y": y3 - y0, "Z": z3 - z0}
    return (round(loc[b.x_axis], 1), round(loc[b.y_axis], 1))


def _x_face(b: _Board2D, other_cx: float) -> Literal["front_top", "back_bottom"]:
    cx = b.part.center_mm[0]
    if b.part.role == "carcass" and cx > b.mod_cx + 50.0:
        return "front_top" if other_cx < cx else "back_bottom"
    return "front_top" if (cx < b.mod_cx - 50.0 and other_cx > cx) or (cx >= b.mod_cx - 50.0 and other_cx < cx) else "back_bottom"


def _deduce_edges(b: _Board2D) -> EdgeBandFlags:
    p = b.part
    if p.material == "glass" or p.role == "glass_shelf":
        return EdgeBandFlags(code="四边机磨亮光倒角(免封边)")
    if p.role == "door_front":
        return EdgeBandFlags(top_mm=1.0, bottom_mm=1.0, left_mm=1.0, right_mm=1.0, code="四边1.0mm同色PUR精封边")
    presets = {
        "4S": EdgeBandFlags(top_mm=1.0, bottom_mm=0.6, left_mm=0.6, right_mm=0.6, code="1前1.0+3暗0.6mm同色PUR封边"),
        "1L2W": EdgeBandFlags(top_mm=1.0, left_mm=1.0, right_mm=1.0, code="1长2宽1.0mm同色PUR封边"),
        "2L": EdgeBandFlags(top_mm=1.0, bottom_mm=0.6, code="双长边(前1.0/后0.6mm)PUR封边"),
    }
    if p.edge_band in presets:
        return presets[p.edge_band]
    if p.edge_band == "1L":
        if b.t_axis == "Y" and p.role == "wrap_trim" and p.center_mm[2] > 1800.0 and b.width_mm >= 25.0:
            return EdgeBandFlags(bottom_mm=1.0, code="下露长边1.0mm同色PUR厚封边")
        return EdgeBandFlags(top_mm=1.0, code="前长边1.0mm同色PUR厚封边")
    return EdgeBandFlags(code="免封边(隐蔽结构边)")


def _deduce_grooves(b: _Board2D, all_parts: list[PanelPart], back_void_mm: float) -> list[BoardGroove]:
    p, out = b.part, []
    bx0, bx1, by0, by1, bz0, bz1 = b.bounds
    if b.t_axis == "Z" and p.role in {"shelf", "carcass"}:
        for q in (pt for pt in all_parts if pt.role == "led_channel"):
            qx0, qx1, _, _, _, qz1 = _box6(q)
            if _ov(bx0, bx1, qx0, qx1) >= 40.0 and by0 <= q.center_mm[1] <= by1 and abs(qz1 - bz0) <= 15.0:
                x0_2, y_2 = _pt2d(b, max(bx0, qx0), q.center_mm[1], bz0)
                x1_2, _ = _pt2d(b, min(bx1, qx1), q.center_mm[1], bz0)
                gw, gd, fd = round(q.size_mm[1], 1), round(q.size_mm[2], 1), round(b.width_mm - y_2, 1)
                out.append(BoardGroove(kind="led_slot", face="back_bottom", x0_mm=min(x0_2, x1_2), y0_mm=y_2, x1_mm=max(x0_2, x1_2), y1_mm=y_2, groove_width_mm=gw, groove_depth_mm=gd, label=f"底面铣3000K灯带铝槽 {gw:g}×{gd:g}mm (距前沿{fd:g}mm)"))

    if b.t_axis == "X" and p.role == "carcass" and b.thick_mm <= 30.0:
        rabbets: dict[tuple[str, float, float], tuple[float, float]] = {}
        for q in (pt for pt in all_parts if pt.role == "back_panel"):
            qx0, qx1, qy0, qy1, qz0, qz1 = _box6(q)
            if min(abs(bx1 - qx0), abs(bx0 - qx1)) <= 3.0 and _ov(by0, by1, qy0, qy1) >= 4.0 and _ov(bz0, bz1, qz0, qz1) >= 30.0:
                lx0, ly = _pt2d(b, bx0, q.center_mm[1], max(bz0, qz0))
                lx1, _ = _pt2d(b, bx0, q.center_mm[1], min(bz1, qz1))
                key = (_x_face(b, q.center_mm[0]), ly, round(q.size_mm[1], 1))
                lo, hi = rabbets.get(key, (min(lx0, lx1), max(lx0, lx1)))
                rabbets[key] = (min(lo, lx0, lx1), max(hi, lx0, lx1))
        for (fc, ly, bt_mm), (rx0, rx1) in rabbets.items():
            gw = round(bt_mm + 0.5, 1)
            out.append(BoardGroove(kind="back_rabbet", face="front_top" if fc == "front_top" else "back_bottom", x0_mm=rx0, y0_mm=ly, x1_mm=rx1, y1_mm=ly, groove_width_mm=gw, groove_depth_mm=8.0, label=f"内侧铣{bt_mm:g}mm背板拉槽 {gw:g}×8mm (前移{back_void_mm:g}mm防潮腔)"))

    if p.role == "door_front":
        fl = [_box6(q) for q in all_parts if q.role == "flute_slat" and _ov(bx0, bx1, *_box6(q)[:2]) >= 4.0 and _ov(bz0, bz1, *_box6(q)[4:]) >= 20.0 and abs(q.center_mm[1] - by1) <= 12.0]
        if fl:
            p0 = _pt2d(b, max(bx0, min(f[0] for f in fl)), by1, max(bz0, min(f[4] for f in fl)))
            p1 = _pt2d(b, min(bx1, max(f[1] for f in fl)), by1, min(bz1, max(f[5] for f in fl)))
            out.append(BoardGroove(kind="flute_array", face="front_top", x0_mm=min(p0[0], p1[0]), y0_mm=min(p0[1], p1[1]), x1_mm=max(p0[0], p1[0]), y1_mm=max(p0[1], p1[1]), groove_width_mm=22.0, groove_depth_mm=7.0, label="正面CNC铣半圆格栅阵列 R11@22mm"))
    return sorted(out, key=lambda g: (g.kind, g.face, round(g.y0_mm, 1), round(g.x0_mm, 1)))


def _is_adj_shelf(sh: _Board2D, all_parts: list[PanelPart], side_y1: float) -> bool:
    if sh.part.role == "glass_shelf":
        return True
    if sh.part.role != "shelf" or sh.t_axis != "Z":
        return False
    sx0, sx1, _, sy1, sz0, sz1 = sh.bounds
    if side_y1 - sy1 >= 15.0:
        return True
    has_led = any(q.role == "led_channel" and _ov(sx0, sx1, *_box6(q)[:2]) >= 40.0 and abs(_box6(q)[5] - sz0) <= 15.0 for q in all_parts)
    has_div = any(q.role == "divider" and _ov(sx0, sx1, *_box6(q)[:2]) >= 10.0 and min(abs(_box6(q)[5] - sz0), abs(_box6(q)[4] - sz1)) <= 3.0 for q in all_parts)
    return not (has_led or has_div)


def _deduce_holes(b: _Board2D, all_parts: list[PanelPart], flat_2d: list[_Board2D]) -> list[BoardDrillHole]:
    p, raw = b.part, []
    bx0, bx1, by0, by1, bz0, bz1 = b.bounds
    if p.role == "door_front":
        hngs = [q for q in all_parts if q.role == "hinge_hw" and bx0 - 5.0 <= q.center_mm[0] <= bx1 + 5.0 and bz0 <= q.center_mm[2] <= bz1 and abs(_box6(q)[3] - by0) <= 18.0]
        pts = [((bx0 + 22.5) if h.center_mm[0] < p.center_mm[0] else (bx1 - 22.5), h.center_mm[2]) for h in hngs] or [(bx0 + 22.5, bz0 + 85.0), (bx0 + 22.5, bz1 - 85.0)]
        for sx3, sz3 in pts:
            hx, hy = _pt2d(b, sx3, by0, sz3)
            raw.append(BoardDrillHole(kind="hinge_cup_35", face="back_bottom", x_mm=hx, y_mm=hy, diam_mm=35.0, depth_mm=13.0, label="Ø35×13铰链杯孔"))

    if b.t_axis == "X" and p.role == "carcass" and b.thick_mm <= 30.0:
        for h in (q for q in all_parts if q.role == "hinge_hw"):
            hx0, hx1, hy0, hy1, _, _ = _box6(h)
            if min(abs(bx1 - hx0), abs(bx0 - hx1)) <= 3.0 and _ov(by0, by1, hy0, hy1) >= 15.0 and bz0 <= h.center_mm[2] <= bz1:
                px, py = _pt2d(b, bx0, by1 - 37.0, h.center_mm[2])
                raw.append(BoardDrillHole(kind="hinge_base", face=_x_face(b, h.center_mm[0]), x_mm=px, y_mm=py, diam_mm=5.0, depth_mm=12.0, label="Ø5×12铰链底座孔"))
        for sh in flat_2d:
            sx0, sx1, sy0, sy1, sz0, sz1 = sh.bounds
            if sh.t_axis != "Z" or sh.part.role not in {"shelf", "glass_shelf", "carcass", "ledge"}:
                continue
            if min(abs(bx1 - sx0), abs(bx0 - sx1)) > 3.0 or _ov(by0, by1, sy0, sy1) < 80.0 or _ov(bz0, bz1, sz0, sz1) < 5.0:
                continue
            fc = _x_face(b, sh.part.center_mm[0])
            if _is_adj_shelf(sh, all_parts, by1):
                oy0, oy1 = max(by0, sy0), min(by1, sy1)
                for dz in ((0.0,) if sh.part.role == "glass_shelf" else (-32.0, 0.0, 32.0)):
                    if bz0 + 12.0 <= sz0 + dz <= bz1 - 12.0:
                        for y3 in (oy0 + 50.0, oy1 - 37.0):
                            px, py = _pt2d(b, bx0, y3, sz0 + dz)
                            raw.append(BoardDrillHole(kind="shelf_pin_5", face=fc, x_mm=px, y_mm=py, diam_mm=5.0, depth_mm=10.0, label="Ø5×10层板销孔"))
            else:
                for y3 in (by0 + 60.0, by1 - 50.0):
                    px, py = _pt2d(b, bx0, y3, sh.part.center_mm[2])
                    raw.append(BoardDrillHole(kind="cam_dowel", face=fc, x_mm=px, y_mm=py, diam_mm=8.0, depth_mm=12.0, label="三合一层板连接孔"))

    if b.t_axis == "Z" and p.role in {"shelf", "carcass", "ledge"}:
        for dv in (d for d in flat_2d if d.t_axis == "X" and d.part.role in {"divider", "carcass"}):
            _, _, dy0, dy1, dz0, dz1 = dv.bounds
            t_bot, t_top = abs(dz1 - bz0) <= 3.0, abs(dz0 - bz1) <= 3.0
            if (t_bot or t_top) and bx0 + 5.0 <= dv.part.center_mm[0] <= bx1 - 5.0 and _ov(by0, by1, dy0, dy1) >= 80.0:
                h_fc: Literal["front_top", "back_bottom"] = "back_bottom" if t_bot else "front_top"
                for y3 in (max(by0, dy0) + 50.0, min(by1, dy1) - 65.0):
                    px, py = _pt2d(b, dv.part.center_mm[0], y3, bz0)
                    raw.append(BoardDrillHole(kind="cam_dowel", face=h_fc, x_mm=px, y_mm=py, diam_mm=8.0, depth_mm=15.0, label=f"立隔板连接孔 X={round(px)}mm"))

    if b.t_axis == "X" and p.role in {"divider", "carcass"} and b.x_axis == "Z":
        for sh in (s for s in flat_2d if s.t_axis == "Z" and s.part.role in {"shelf", "carcass", "ledge"}):
            sx0, sx1, sy0, sy1, sz0, sz1 = sh.bounds
            if sx0 + 5.0 <= p.center_mm[0] <= sx1 - 5.0 and _ov(by0, by1, sy0, sy1) >= 80.0:
                for z_end, hit in ((bz0, abs(bz0 - sz1) <= 3.0), (bz1, abs(bz1 - sz0) <= 3.0)):
                    if hit:
                        for y3 in (max(by0, sy0) + 50.0, min(by1, sy1) - 65.0):
                            px, py = _pt2d(b, bx0, y3, z_end)
                            raw.append(BoardDrillHole(kind="cam_dowel", face="edge", x_mm=px, y_mm=py, diam_mm=8.0, depth_mm=25.0, label="端面连接孔 Ø8×25"))

    uniq: dict[tuple[str, str, float, float, float], BoardDrillHole] = {}
    for h_i in raw:
        uniq.setdefault((h_i.kind, h_i.face, round(h_i.x_mm, 1), round(h_i.y_mm, 1), round(h_i.diam_mm, 1)), h_i)
    return [uniq[k] for k in sorted(uniq)]


def _nest_master_sheets(board_types: list[MachinedBoardType]) -> list[NestedMasterSheet]:
    groups: dict[tuple[str, float], list[tuple[MachinedBoardType, str]]] = {}
    for bt in board_types:
        if bt.material != "glass" and bt.role != "glass_shelf":
            for code in bt.part_codes:
                groups.setdefault((bt.material, round(bt.thick_mm, 1)), []).append((bt, code))

    sheets: list[NestedMasterSheet] = []
    trim, kerf = 5.0, 4.0
    for material, thick_mm in sorted(groups, key=lambda k: (k[0], -k[1])):
        rot_ok = lambda bt: not (bt.material in _WOOD_GRAINS and bt.grain_along_length)
        items = sorted(groups[(material, thick_mm)], key=lambda it: (-(it[0].width_mm if not rot_ok(it[0]) else min(it[0].length_mm, it[0].width_mm)), -(it[0].length_mm if not rot_ok(it[0]) else max(it[0].length_mm, it[0].width_mm)), it[1]))
        rx = max(bt.length_mm if not rot_ok(bt) else max(bt.length_mm, bt.width_mm) for bt, _ in items)
        ry = max(bt.width_mm if not rot_ok(bt) else min(bt.length_mm, bt.width_mm) for bt, _ in items)
        s_len = 2440.0 if rx <= 2430.0 else 2745.0 if rx <= 2735.0 else round(rx + 20.0, 1)
        s_wid = 1220.0 if ry <= 1210.0 else 1830.0 if ry <= 1820.0 else round(ry + 20.0, 1)
        u_len, u_wid = s_len - 2.0 * trim, s_wid - 2.0 * trim
        bins: list[tuple[list[tuple[float, float, float, float]], list[PlacedNestRect]]] = []

        for bt, code in items:
            opts = [(bt.length_mm, bt.width_mm, False)] + ([(bt.width_mm, bt.length_mm, True)] if rot_ok(bt) and abs(bt.length_mm - bt.width_mm) > 1e-3 else [])
            best: tuple[tuple[float, float, float, float, int], int, int, float, float, bool] | None = None
            for b_i, (f_rects, _) in enumerate(bins):
                for r_i, (fx, fy, fw, fh) in enumerate(f_rects):
                    for w, h, rot in opts:
                        if w <= fw + 1e-6 and h <= fh + 1e-6:
                            sc = (min(fw - w, fh - h), (fw * fh) - (w * h), fy, fx, b_i)
                            if best is None or sc < best[0]:
                                best = (sc, b_i, r_i, w, h, rot)
            if best is None:
                w, h, rot = next((ow, oh, orot) for ow, oh, orot in opts if ow <= u_len + 1e-6 and oh <= u_wid + 1e-6)
                bins.append(([(trim, trim, u_len, u_wid)], []))
                b_i, r_i = len(bins) - 1, 0
            else:
                _, b_i, r_i, w, h, rot = best

            f_rects, placed = bins[b_i]
            fx, fy, fw, fh = f_rects.pop(r_i)
            placed.append(PlacedNestRect(board_type_id=bt.board_type_id, part_code=code, name=bt.name, x_mm=round(fx, 1), y_mm=round(fy, 1), w_mm=round(w, 1), h_mm=round(h, 1), rotated_90=rot, grain_along_x=(not rot) if bt.grain_along_length else False))
            rw, rh = fw - w - kerf, fh - h - kerf
            splits = [(fx + w + kerf, fy, rw, h), (fx, fy + h + kerf, fw, rh)] if fw * max(0.0, rh) >= max(0.0, rw) * fh else [(fx + w + kerf, fy, rw, fh), (fx, fy + h + kerf, w, rh)]
            f_rects.extend((cx, cy, cw, ch) for cx, cy, cw, ch in splits if cw >= 12.0 and ch >= 12.0)

        for _, placed in bins:
            used = sum(r.w_mm * r.h_mm for r in placed)
            sheets.append(NestedMasterSheet(sheet_id=f"S{len(sheets) + 1:02d}", material=material, material_label=_FINISH_LABELS.get(material, material), thick_mm=thick_mm, sheet_length_mm=s_len, sheet_width_mm=s_wid, trim_mm=trim, kerf_mm=kerf, utilization_pct=round((used / (s_len * s_wid)) * 100.0, 1), used_area_m2=round(used / 1_000_000.0, 4), placements=placed))
    return sheets


def _clean_name(names: list[str]) -> str:
    if len(set(names)) <= 1:
        return names[0]
    n0 = names[0][1:] if names[0].startswith(("左", "右")) else names[0]
    n0 = n0[:-3] if n0.endswith(("(L)", "(R)")) else n0
    return n0.replace("底座左纵撑", "底座纵撑").rstrip("0123456789-") or names[0]


def compile_panel_package(compiled: CompiledMillwork) -> CompiledPanelPackage:
    """Extract deduplicated CNC single-board drawings and 1220x2440 master-sheet nesting from a CompiledMillwork unit."""
    mod_centers = {mid: (x0 + x1) / 2.0 for mid, x0, x1 in compiled.module_spans_x_mm}
    mod_labels = {m.id: m.name for m in compiled.spec.modules} | {"WRAP": "外包收口框"}
    flat_2d = [_project_2d(p, mod_centers) for p in compiled.parts if p.include_in_cutlist and p.cyl_axis is None]

    buckets: dict[tuple[object, ...], list[tuple[_Board2D, EdgeBandFlags, list[BoardGroove], list[BoardDrillHole]]]] = {}
    for b in flat_2d:
        ed, gr, hl = _deduce_edges(b), _deduce_grooves(b, compiled.parts, compiled.spec.back_void_mm), _deduce_holes(b, compiled.parts, flat_2d)
        g_sig = tuple((g.kind, g.face, round(g.x0_mm, 1), round(g.y0_mm, 1), round(g.x1_mm, 1), round(g.y1_mm, 1), round(g.groove_width_mm, 1), round(g.groove_depth_mm, 1)) for g in gr)
        h_sig = tuple((h.kind, h.face, round(h.x_mm, 1), round(h.y_mm, 1), round(h.diam_mm, 1), round(h.depth_mm, 1)) for h in hl)
        sig = (b.part.role, b.part.material, b.length_mm, b.width_mm, b.thick_mm, b.grain_along_length, (ed.top_mm, ed.bottom_mm, ed.left_mm, ed.right_mm, ed.code), g_sig, h_sig)
        buckets.setdefault(sig, []).append((b, ed, gr, hl))

    groups = sorted(buckets.values(), key=lambda g: (g[0][0].part.material, -g[0][0].thick_mm, -g[0][0].length_mm, -g[0][0].width_mm, g[0][0].part.role, g[0][0].part.code))
    board_types = [
        MachinedBoardType(
            board_type_id=f"B{idx:02d}", part_codes=[it[0].part.code for it in grp], quantity=len(grp),
            name=_clean_name([it[0].part.name for it in grp]), module_names=list(dict.fromkeys(mod_labels.get(it[0].part.module_id, it[0].part.module_id) for it in grp)),
            role=grp[0][0].part.role, material=grp[0][0].part.material, material_label=_FINISH_LABELS.get(grp[0][0].part.material, grp[0][0].part.material),
            length_mm=grp[0][0].length_mm, width_mm=grp[0][0].width_mm, thick_mm=grp[0][0].thick_mm, grain_along_length=grp[0][0].grain_along_length,
            unit_area_m2=round((grp[0][0].length_mm * grp[0][0].width_mm) / 1_000_000.0, 4), total_area_m2=round(((grp[0][0].length_mm * grp[0][0].width_mm) / 1_000_000.0) * len(grp), 4),
            edges=grp[0][1], grooves=grp[0][2], holes=grp[0][3],
        ) for idx, grp in enumerate(groups, start=1)
    ]

    nested_sheets = _nest_master_sheets(board_types)
    tot_used = sum(r.w_mm * r.h_mm for s in nested_sheets for r in s.placements)
    tot_raw = sum(s.sheet_length_mm * s.sheet_width_mm for s in nested_sheets)
    return CompiledPanelPackage(
        unit_id=compiled.spec.unit_id, title=compiled.spec.title, overall_mm=compiled.spec.overall_mm,
        total_cut_parts=len(flat_2d), unique_board_types=len(board_types), total_sheets=len(nested_sheets),
        overall_utilization_pct=round((tot_used / tot_raw) * 100.0, 1) if tot_raw > 0 else 0.0,
        board_types=board_types, nested_sheets=nested_sheets,
    )
