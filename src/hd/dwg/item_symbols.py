"""Architectural CAD 2D furniture & fixture SVG symbol renderer."""

from __future__ import annotations

from html import escape

from shapely.geometry import LineString, Polygon
from shapely.ops import polylabel, unary_union

from hd.schema import SceneItem
from hd.spatial.geom import item_polygon

_CAT_COLORS = {"wardrobe": ("#FEF3C7", "#B45309"), "cabinet": ("#FEF3C7", "#B45309"), "sanitary": ("#ECFEFF", "#0891B2"), "appliance": ("#E2E8F0", "#475569")}


def _palette(category: str, is_err: bool, overlay_mode: bool) -> tuple[str, str, int, float, str, str]:
    if overlay_mode:
        return ("#F59E0B", "#FDE047", 20, 0.22, "#FEF08A", "#FDE68A")
    if is_err:
        return ("#FECACA", "#DC2626", 45, 0.88, "#0F172A", "#475569")
    fill, stroke = _CAT_COLORS.get(category, ("#DBEAFE", "#1D4ED8"))
    return (fill, stroke, 20, 0.88, "#0F172A", "#475569")


def _decor_palette(name: str, sym: str, is_err: bool, overlay_mode: bool) -> tuple[str, str, float] | None:
    if is_err and not overlay_mode:
        return None
    if "包柱" in name or "包圆柱" in name:
        return ("#F8FAFC", "#FDE047" if overlay_mode else "#334155", 0.25 if overlay_mode else 0.94)
    if "楼梯" in name or "踏)" in name:
        return ("#FEF9C3", "#FDE047" if overlay_mode else "#64748B", 0.18 if overlay_mode else 0.30)
    if sym == "feature_wall" or "背景墙" in name or "护墙" in name:
        return ("#FDE68A", "#FDE047" if overlay_mode else "#92400E", 0.26 if overlay_mode else 0.90)
    if sym in {"curtain", "sheer"} or "窗帘" in name or "纱帘" in name:
        return ("#EDE9FE", "#FDE047" if overlay_mode else "#7C3AED", 0.22 if overlay_mode else 0.78)
    if sym == "sill" or any(k in name for k in ("飘窗", "窗台", "地台")):
        return ("#F1F5F9", "#FDE047" if overlay_mode else "#475569", 0.22 if overlay_mode else 0.88)
    return None


def render_fused_countertops(items: list[SceneItem], error_ids: set[str], sy, *, sx=None, overlay_mode: bool = False) -> tuple[list[str], set[str]]:
    """Fuse grouped low countertop polygons into seamless monolithic CAD contours."""
    groups: dict[str, list[SceneItem]] = {}
    for it in items:
        if it.computed_transform is not None and it.category == "cabinet" and it.size_mm[2] <= 950.0 and it.group_id and "counter" in it.group_id:
            groups.setdefault(it.group_id, []).append(it)

    paths: list[str] = []
    fused_ids: set[str] = set()
    for gid, grp in groups.items():
        if len(grp) < 2:
            continue
        merged = unary_union([item_polygon(it).buffer(3.0, join_style=2) for it in grp]).buffer(-3.0, join_style=2)
        polys = [merged] if merged.geom_type == "Polygon" else [g for g in merged.geoms if g.geom_type == "Polygon" and not g.is_empty]
        if not polys:
            continue
        fill, stroke, _, fill_op, _, _ = _palette("cabinet", any(it.id in error_ids for it in grp), overlay_mode)
        st_op = ' stroke-opacity="0.92"' if overlay_mode else ""
        for idx, poly in enumerate(polys, start=1):
            rings = [list(poly.exterior.coords)[:-1]] + [list(r.coords)[:-1] for r in poly.interiors]
            d_str = " ".join("M " + " L ".join(f"{sx(px) if sx is not None else px:.1f},{sy(py):.1f}" for px, py in r) + " Z" for r in rings if len(r) >= 3)
            if d_str:
                paths.append(f'<path id="fused_{escape(gid)}_{idx}" d="{d_str}" fill="{fill}" fill-opacity="{fill_op}" stroke="{stroke}"{st_op} stroke-width="20" fill-rule="evenodd"/>')
        fused_ids.update(it.id for it in grp)
    return paths, fused_ids


def _draw_cabinet(item: SceneItem, sym: str, w: float, d: float, h: float, fill: str, fill_op: float, st: str, sw: int, *, suppress_rect: bool = False) -> list[str]:
    if (item.computed_transform.z_mm if item.computed_transform else 0.0) >= 1150.0:
        ins, ust, u_fl = min(16.0, w * 0.06, d * 0.08), (st if "FDE047" in st else 'stroke="#C2410C"'), (fill if "F59E0B" in fill else "#FED7AA")
        return [f'<rect x="{-w/2 + ins:.1f}" y="{-d/2 + ins:.1f}" width="{w - 2*ins:.1f}" height="{d - 2*ins:.1f}" fill="{u_fl}" fill-opacity="0.28" {ust} stroke-width="15" stroke-dasharray="48,26"/>', f'<line x1="{-w/2 + ins:.1f}" y1="{d/2 - ins:.1f}" x2="{w/2 - ins:.1f}" y2="{-d/2 + ins:.1f}" {ust} stroke-width="11" stroke-dasharray="42,26"/>']
    name, fstyle = item.name, (item.lod200.front_style if item.lod200 else "solid_doors")
    out = [] if suppress_rect else [f'<rect x="{-w/2:.1f}" y="{-d/2:.1f}" width="{w:.1f}" height="{d:.1f}" fill="{fill}" fill-opacity="{fill_op}" {st} stroke-width="{sw}"/>']
    if sym == "sink_cabinet" or "水槽" in name:
        bw, bd = min(660.0, w * 0.52), min(390.0, d * 0.66)
        return out + [f'<rect x="{-bw/2:.1f}" y="{-bd/2:.1f}" width="{bw:.1f}" height="{bd:.1f}" rx="45" ry="45" fill="none" {st} stroke-width="12"/>', f'<circle cx="0" cy="{bd * 0.18:.1f}" r="22" fill="none" {st} stroke-width="10"/>', f'<line x1="0" y1="{bd/2 + 45:.1f}" x2="0" y2="{bd/2 - 20:.1f}" {st} stroke-width="14"/>', f'<line x1="-45" y1="{bd/2 + 45:.1f}" x2="45" y2="{bd/2 + 45:.1f}" {st} stroke-width="12"/>']
    if sym == "cooktop_cabinet" or "灶" in name:
        cw, cd, r1 = min(700.0, w * 0.56), min(380.0, d * 0.64), min(105.0, min(380.0, d * 0.64) * 0.32)
        out.append(f'<rect x="{-cw/2:.1f}" y="{-cd/2:.1f}" width="{cw:.1f}" height="{cd:.1f}" rx="25" ry="25" fill="none" {st} stroke-width="12"/>')
        for bx in (-cw * 0.26, cw * 0.26):
            out.extend([f'<circle cx="{bx:.1f}" cy="0" r="{r1:.1f}" fill="none" {st} stroke-width="11"/>', f'<circle cx="{bx:.1f}" cy="0" r="{r1 * 0.45:.1f}" fill="none" {st} stroke-width="9"/>'])
        return out
    if any(k in name for k in ("转角", "包角", "窄台")):
        return out if suppress_rect else out + [f'<line x1="{-w/2:.1f}" y1="{-d/2 + 24:.1f}" x2="{w/2:.1f}" y2="{-d/2 + 24:.1f}" {st} stroke-width="12"/>']
    if any(k in name for k in ("洗护", "操作台")):
        return out + [f'<line x1="{-w/2:.1f}" y1="{-d/2 + 24:.1f}" x2="{w/2:.1f}" y2="{-d/2 + 24:.1f}" {st} stroke-width="12"/>']
    if sym == "open_shelf" or fstyle == "open_shelf" or "书柜" in name or "多宝柜" in name:
        n_divs = max(2, round(w / 450.0))
        out.append(f'<line x1="{-w/2:.1f}" y1="0" x2="{w/2:.1f}" y2="0" {st} stroke-width="9" stroke-dasharray="35,25"/>')
        return out + [f'<line x1="{-w/2 + k * (w / n_divs):.1f}" y1="{-d/2:.1f}" x2="{-w/2 + k * (w / n_divs):.1f}" y2="{d/2:.1f}" {st} stroke-width="9"/>' for k in range(1, n_divs)]
    ins = min(25.0, w * 0.08, d * 0.08)
    out.extend([f'<rect x="{-w/2 + ins:.1f}" y="{-d/2 + ins:.1f}" width="{w - 2*ins:.1f}" height="{d - 2*ins:.1f}" fill="none" {st} stroke-width="9" stroke-dasharray="45,30"/>', f'<line x1="{-w/2:.1f}" y1="{d/2:.1f}" x2="{w/2:.1f}" y2="{-d/2:.1f}" {st} stroke-width="10" stroke-dasharray="55,35"/>'])
    return out + ([f'<line x1="{-w/2:.1f}" y1="{-d/2:.1f}" x2="{w/2:.1f}" y2="{d/2:.1f}" {st} stroke-width="10" stroke-dasharray="55,35"/>'] if h > 1150.0 else [])


def _draw_shower(aid: str, sym: str, w: float, d: float, fill: str, fill_op: float, st: str) -> list[str]:
    sh_op = 0.35 if fill_op > 0.5 else fill_op
    out = [
        f'<rect x="{-w/2:.1f}" y="{-d/2:.1f}" width="{w:.1f}" height="{d:.1f}" fill="{fill}" fill-opacity="{sh_op}" {st} stroke-width="14" stroke-dasharray="60,40"/>',
        f'<circle cx="0" cy="0" r="28" fill="none" {st} stroke-width="12"/>',
        *[f'<line x1="{cx_d:.1f}" y1="{cy_d:.1f}" x2="0" y2="0" {st} stroke-width="9" stroke-dasharray="45,35"/>' for cx_d, cy_d in ((-w / 2, -d / 2), (w / 2, -d / 2), (-w / 2, d / 2), (w / 2, d / 2))],
    ]

    if sym == "shower_l" or "l_left" in aid:
        for ins in (0.0, 16.0):
            out.append(f'<polyline points="{w/2:.1f},{-d/2+ins:.1f} {-w/2+ins:.1f},{-d/2+ins:.1f} {-w/2+ins:.1f},{d/2:.1f}" fill="none" {st} stroke-width="14"/>')
        hx, tip_x, tip_y = -w / 2 + 80.0, -w / 2 + 448.0, -d / 2 + 368.0
        out.append(f'<line x1="{hx:.1f}" y1="{-d/2:.1f}" x2="{tip_x:.1f}" y2="{tip_y:.1f}" {st} stroke-width="18"/>')
        out.append(f'<path d="M {hx + 520.0:.1f},{-d/2:.1f} A 520 520 0 0 1 {tip_x:.1f},{tip_y:.1f}" fill="none" {st} stroke-width="10" stroke-dasharray="45,35"/>')
    elif sym == "shower_arc" or "arc_r" in aid or "arc" in aid:
        sgn = 1.0 if "arc_r" in aid else -1.0
        for ins in (0.0, 16.0):
            r_x, iy = sgn * (w / 2.0 - ins), -d / 2.0 + ins
            out.append(f'<path d="M {-sgn * w/2:.1f},{iy:.1f} L {sgn * (w/2 - 140):.1f},{iy:.1f} Q {r_x:.1f},{iy:.1f} {r_x:.1f},{-d/2 + 140:.1f} L {r_x:.1f},{d/2:.1f}" fill="none" {st} stroke-width="14"/>')
    else:
        out.extend(f'<line x1="{xa:.1f}" y1="{-d/2 + dy_line:.1f}" x2="{xb:.1f}" y2="{-d/2 + dy_line:.1f}" {st} stroke-width="14"/>' for xa, xb in ((-w / 2, -280.0), (280.0, w / 2)) if xb - xa > 10.0 for dy_line in (0.0, 16.0))
        tip_x, tip_y = -280.0 + 395.0, -d / 2 + 395.0
        out.append(f'<line x1="-280.0" y1="{-d/2:.1f}" x2="{tip_x:.1f}" y2="{tip_y:.1f}" {st} stroke-width="18"/>')
        out.append(f'<path d="M 280.0,{-d/2:.1f} A 560 560 0 0 1 {tip_x:.1f},{tip_y:.1f}" fill="none" {st} stroke-width="10" stroke-dasharray="45,35"/>')

    if "head_r" in aid:
        hx, hy, wx, wy, ax, ay, mx1, my1, mx2, my2 = w / 2 - 210.0, 0.0, w / 2, 0.0, w / 2 - 190.0, 0.0, w / 2 - 14.0, -90.0, w / 2 - 14.0, 90.0
    elif "head_l" in aid:
        hx, hy, wx, wy, ax, ay, mx1, my1, mx2, my2 = -w / 2 + 210.0, 0.0, -w / 2, 0.0, -w / 2 + 190.0, 0.0, -w / 2 + 14.0, -90.0, -w / 2 + 14.0, 90.0
    else:
        hx, hy, wx, wy, ax, ay, mx1, my1, mx2, my2 = 0.0, d / 2 - 210.0, 0.0, d / 2, 0.0, d / 2 - 190.0, -90.0, d / 2 - 14.0, 90.0, d / 2 - 14.0
    out.extend([f'<line x1="{mx1:.1f}" y1="{my1:.1f}" x2="{mx2:.1f}" y2="{my2:.1f}" {st} stroke-width="14"/>', f'<line x1="{wx:.1f}" y1="{wy:.1f}" x2="{ax:.1f}" y2="{ay:.1f}" {st} stroke-width="14"/>', f'<circle cx="{hx:.1f}" cy="{hy:.1f}" r="78" fill="none" {st} stroke-width="12"/>', f'<circle cx="{hx:.1f}" cy="{hy:.1f}" r="62" fill="none" {st} stroke-width="9"/>'])
    return out


def _draw_sanitary(name: str, aid: str, sym: str, w: float, d: float, fill: str, fill_op: float, st: str, sw: int) -> list[str]:
    if "马桶" in name:
        th, tw = d * 0.26, w * 0.90
        return [f'<rect x="{-tw/2:.1f}" y="{d/2 - th:.1f}" width="{tw:.1f}" height="{th:.1f}" rx="20" fill="{fill}" fill-opacity="{fill_op}" {st} stroke-width="{sw}"/>', f'<path d="M {-w*0.42:.1f},{d/2 - th:.1f} L {-w*0.42:.1f},{-d*0.15:.1f} A {w*0.42:.1f} {d*0.35:.1f} 0 0 0 {w*0.42:.1f},{-d*0.15:.1f} L {w*0.42:.1f},{d/2 - th:.1f} Z" fill="{fill}" fill-opacity="{fill_op}" {st} stroke-width="{sw}"/>', f'<ellipse cx="0" cy="{-d*0.08:.1f}" rx="{w*0.27:.1f}" ry="{d*0.23:.1f}" fill="none" {st} stroke-width="11"/>']
    if sym in {"shower_3panel", "shower_l", "shower_arc"} or "淋浴" in name:
        return _draw_shower(aid, sym, w, d, fill, fill_op, st)
    return [f'<rect x="{-w/2:.1f}" y="{-d/2:.1f}" width="{w:.1f}" height="{d:.1f}" rx="30" ry="30" fill="{fill}" fill-opacity="{fill_op}" {st} stroke-width="{sw}"/>', f'<ellipse cx="0" cy="{-d*0.04:.1f}" rx="{min(260.0, w*0.32):.1f}" ry="{min(170.0, d*0.28):.1f}" fill="none" {st} stroke-width="12"/>', f'<line x1="0" y1="{d/2:.1f}" x2="0" y2="{d/2 - min(75.0, d*0.18):.1f}" {st} stroke-width="14"/>']


def _draw_arch_decor(name: str, sym: str, w: float, d: float, fill: str, fill_op: float, st: str, sw: int) -> list[str]:
    out = [f'<rect x="{-w/2:.1f}" y="{-d/2:.1f}" width="{w:.1f}" height="{d:.1f}" fill="{fill}" fill-opacity="{fill_op}" {st} stroke-width="{sw}"/>']
    if sym == "feature_wall" or "背景墙" in name or "护墙" in name:
        fy = -d / 2.0 + min(22.0, d * 0.25)
        n_ticks = max(0, int((w - 200.0) // 160.0) + 1)
        return out + [f'<line x1="{-w/2:.1f}" y1="{fy:.1f}" x2="{w/2:.1f}" y2="{fy:.1f}" {st} stroke-width="12"/>'] + [
            f'<line x1="{-w/2 + 160.0 + k * 160.0:.1f}" y1="{-d/2:.1f}" x2="{-w/2 + 160.0 + k * 160.0:.1f}" y2="{d/2:.1f}" {st} stroke-width="8"/>'
            for k in range(n_ticks) if -w / 2.0 + 160.0 + k * 160.0 < w / 2.0 - 40.0
        ]
    if sym in {"curtain", "sheer"} or "窗帘" in name or "纱帘" in name:
        if w >= d:
            amp, step = max(8.0, d * 0.36), (w - 16.0) / 16
            segs = " ".join(f"Q {-w/2 + 8 + (i + 0.5)*step:.1f},{-amp if i % 2 == 0 else amp:.1f} {-w/2 + 8 + (i + 1)*step:.1f},0.0" for i in range(16))
            return [f'<line x1="{-w/2:.1f}" y1="{d*0.32:.1f}" x2="{w/2:.1f}" y2="{d*0.32:.1f}" {st} stroke-width="8"/>', f'<path d="M {-w/2 + 8:.1f},0.0 {segs}" fill="{fill}" fill-opacity="{fill_op}" {st} stroke-width="12"/>']
        amp, step = max(8.0, w * 0.36), (d - 16.0) / 16
        segs = " ".join(f"Q {-amp if i % 2 == 0 else amp:.1f},{-d/2 + 8 + (i + 0.5)*step:.1f} 0.0,{-d/2 + 8 + (i + 1)*step:.1f}" for i in range(16))
        return [f'<line x1="{w*0.32:.1f}" y1="{-d/2:.1f}" x2="{w*0.32:.1f}" y2="{d/2:.1f}" {st} stroke-width="8"/>', f'<path d="M 0.0,{-d/2 + 8:.1f} {segs}" fill="{fill}" fill-opacity="{fill_op}" {st} stroke-width="12"/>']
    ny = -d / 2.0 + min(30.0, d * 0.18)
    return out + [f'<line x1="{-w/2:.1f}" y1="{ny:.1f}" x2="{w/2:.1f}" y2="{ny:.1f}" {st} stroke-width="12"/>'] + [
        f'<line x1="{tx:.1f}" y1="{-d/2:.1f}" x2="{tx:.1f}" y2="{d/2:.1f}" {st} stroke-width="8" stroke-dasharray="30,25"/>' for tx in (-w * 0.25, w * 0.25)
    ]


def _render_polygon_item(item: SceneItem, sym: str, fill: str, sw: int, fill_op: float, name_col: str, st: str, sy, sx, suppress_rect: bool) -> list[str]:
    map_x = sx if sx is not None else (lambda x: x)
    pts_s = " ".join(f"{map_x(px):.1f},{sy(py):.1f}" for px, py in item.polygon_mm or [])
    parts = [f'<g id="item_{item.id}">']
    if not suppress_rect:
        parts.append(f'<polygon points="{pts_s}" fill="{fill}" fill-opacity="{fill_op}" {st} stroke-width="{sw}"/>')
    poly = Polygon(item.polygon_mm)
    minx, miny, maxx, maxy = poly.bounds
    if "楼梯" in item.name or "踏)" in item.name:
        for yt in range(int(miny + 260), int(maxy - 920), 260):
            inter = poly.intersection(LineString([(minx - 10.0, yt), (maxx + 10.0, yt)]))
            for ls in ([inter] if inter.geom_type == "LineString" else [g for g in getattr(inter, "geoms", []) if g.geom_type == "LineString"]):
                p0, p1 = list(ls.coords)[0], list(ls.coords)[-1]
                parts.append(f'<line x1="{map_x(p0[0]):.1f}" y1="{sy(p0[1]):.1f}" x2="{map_x(p1[0]):.1f}" y2="{sy(p1[1]):.1f}" {st} stroke-width="9"/>')
        for xt in range(int(minx + 920), int(maxx - 900), 260):
            inter = poly.intersection(LineString([(xt, maxy - 1100.0), (xt, maxy + 10.0)]))
            for ls in ([inter] if inter.geom_type == "LineString" else [g for g in getattr(inter, "geoms", []) if g.geom_type == "LineString"]):
                p0, p1 = list(ls.coords)[0], list(ls.coords)[-1]
                parts.append(f'<line x1="{map_x(p0[0]):.1f}" y1="{sy(p0[1]):.1f}" x2="{map_x(p1[0]):.1f}" y2="{sy(p1[1]):.1f}" {st} stroke-width="9"/>')
        sx_a, ex_a = (maxx - 440.0, minx + 440.0) if "上" in item.name else (minx + 440.0, maxx - 440.0)
        ty_a, sy0, ey1 = maxy - 460.0, miny + 180.0, miny + 240.0
        apts = f"{map_x(sx_a):.1f},{sy(sy0):.1f} {map_x(sx_a):.1f},{sy(ty_a):.1f} {map_x(ex_a):.1f},{sy(ty_a):.1f} {map_x(ex_a):.1f},{sy(ey1):.1f}"
        parts.extend([
            f'<polyline points="{apts}" fill="none" stroke="#B91C1C" stroke-width="14"/>',
            f'<circle cx="{map_x(sx_a):.1f}" cy="{sy(sy0):.1f}" r="36" fill="#FFFFFF" stroke="#B91C1C" stroke-width="14"/>',
            f'<polygon points="{map_x(ex_a):.1f},{sy(miny + 70.0):.1f} {map_x(ex_a - 75.0):.1f},{sy(ey1):.1f} {map_x(ex_a + 75.0):.1f},{sy(ey1):.1f}" fill="#B91C1C"/>',
            f'<text x="{map_x((minx + maxx) / 2.0):.1f}" y="{sy(maxy - 190.0):.1f}" fill="#991B1B" font-size="115" font-weight="bold" text-anchor="middle">{escape(item.name)}</text>',
        ])
        return parts + ["</g>"]
    if sym == "feature_wall" or "背景墙" in item.name or "护墙" in item.name:
        for k in range(int(max(0, (maxx - 40.0 - (minx + 120.0)) // 160.0 + 1))):
            xt = minx + 120.0 + k * 160.0
            if xt > maxx - 40.0:
                break
            inter = poly.intersection(LineString([(xt, miny - 10.0), (xt, maxy + 10.0)]))
            for ls in ([inter] if inter.geom_type == "LineString" else [g for g in getattr(inter, "geoms", []) if g.geom_type == "LineString"]):
                p0, p1 = list(ls.coords)[0], list(ls.coords)[-1]
                parts.append(f'<line x1="{map_x(p0[0]):.1f}" y1="{sy(p0[1]):.1f}" x2="{map_x(p1[0]):.1f}" y2="{sy(p1[1]):.1f}" {st} stroke-width="8"/>')
    if not ((maxx - minx < 140.0 or maxy - miny < 140.0) and "封板" in item.name):
        pt, tf_sz = polylabel(poly, tolerance=10.0), min(115.0, max(56.0, min(maxx - minx, maxy - miny) * 0.25))
        hw_l = min((maxx - minx) * 0.45, len(item.name) * tf_sz * 0.58)
        parts.append(f'<text x="{map_x(max(minx + hw_l, min(maxx - hw_l, pt.x))):.1f}" y="{sy(pt.y) + tf_sz * 0.32:.1f}" fill="{name_col}" font-size="{tf_sz:.1f}" font-weight="bold" text-anchor="middle">{escape(item.name)}</text>')
    return parts + ["</g>"]


def render_item_symbol(item: SceneItem, is_err: bool, sy, *, sx=None, overlay_mode: bool = False, suppress_rect: bool = False) -> list[str]:
    """Render CAD 2D architectural symbol for a SceneItem (local -Y=front, +Y=back in SVG)."""
    sym = item.symbol or ""
    fill, stroke, sw, fill_op, name_col, dim_col = _palette(item.category, is_err, overlay_mode)
    if (dp := _decor_palette(item.name, sym, is_err, overlay_mode)) is not None:
        fill, stroke, fill_op = dp
    st = f'stroke="{stroke}" stroke-opacity="0.92"' if overlay_mode else f'stroke="{stroke}"'
    if item.polygon_mm and len(item.polygon_mm) >= 3:
        return _render_polygon_item(item, sym, fill, sw, fill_op, name_col, st, sy, sx, suppress_rect)
    tf = item.computed_transform
    if tf is None:
        return []
    w, d, h = item.size_mm
    cx, cy = (sx(tf.x_mm) if sx is not None else tf.x_mm), sy(tf.y_mm)
    parts = [f'<g id="item_{item.id}" transform="translate({cx:.1f},{cy:.1f}) rotate({-tf.rot_deg:.2f})">']
    box_rect = f'<rect x="{-w/2:.1f}" y="{-d/2:.1f}" width="{w:.1f}" height="{d:.1f}" fill="{fill}" fill-opacity="{fill_op}" {st} stroke-width="{sw}"/>'

    if item.shape == "circle":
        is_cwrap = "包柱" in item.name or "包圆柱" in item.name
        parts.append(f'<circle cx="0" cy="0" r="{w/2:.1f}" fill="{fill}" fill-opacity="{fill_op}" {st} stroke-width="{26 if is_cwrap else sw}"/>')
        if is_cwrap:
            parts.append(f'<circle cx="0" cy="0" r="{max(40.0, w/2 - 42.0):.1f}" fill="none" {st} stroke-width="10"/>')
        elif item.category not in {"table", "chair"}:
            parts.append(f'<circle cx="0" cy="{-w/2 + 40.0:.1f}" r="24" fill="{stroke}"/>')
    elif sym in {"feature_wall", "curtain", "sheer", "sill"} or any(k in item.name for k in ("背景墙", "护墙", "窗帘", "纱帘")) or (any(k in item.name for k in ("飘窗", "窗台", "地台")) and item.category != "bed"):
        parts.extend(_draw_arch_decor(item.name, sym, w, d, fill, fill_op, st, sw))
    elif item.category == "wardrobe" and sym != "open_shelf" and not (item.lod200 and item.lod200.front_style == "open_shelf"):
        ins, n_hang = min(25.0, w * 0.08, d * 0.08), max(2, int((w - 120.0) // 160.0))
        step_x = (w - 100.0) / max(1, n_hang)
        parts.extend([box_rect, f'<rect x="{-w/2 + ins:.1f}" y="{-d/2 + ins:.1f}" width="{w - 2*ins:.1f}" height="{d - 2*ins:.1f}" fill="none" {st} stroke-width="9" stroke-dasharray="45,30"/>', f'<line x1="{-w/2 + 35:.1f}" y1="0" x2="{w/2 - 35:.1f}" y2="0" {st} stroke-width="12"/>', *[f'<line x1="{-w/2 + 50 + k * step_x:.1f}" y1="{-d*0.34:.1f}" x2="{-w/2 + 50 + k * step_x:.1f}" y2="{d*0.34:.1f}" {st} stroke-width="8"/>' for k in range(n_hang + 1)], f'<line x1="{-w/2:.1f}" y1="{-d/2 + 24:.1f}" x2="{w/2:.1f}" y2="{-d/2 + 24:.1f}" {st} stroke-width="14"/>'])
    elif item.category == "cabinet" or sym in {"sink_cabinet", "cooktop_cabinet", "open_shelf"} or (item.lod200 and item.lod200.front_style == "open_shelf"):
        parts.extend(_draw_cabinet(item, sym, w, d, h, fill, fill_op, st, sw, suppress_rect=suppress_rect))
    elif item.category == "sanitary" or sym in {"shower_3panel", "shower_l", "shower_arc"}:
        parts.extend(_draw_sanitary(item.name, item.asset_id or "", sym, w, d, fill, fill_op, st, sw))
    elif item.category == "appliance":
        parts.append(box_rect)
        if "洗" in item.name or "烘" in item.name:
            parts.extend([f'<line x1="{-w/2:.1f}" y1="{-d/2 + min(85.0, d * 0.14):.1f}" x2="{w/2:.1f}" y2="{-d/2 + min(85.0, d * 0.14):.1f}" {st} stroke-width="12"/>', f'<circle cx="0" cy="{d * 0.05:.1f}" r="{min(w, d) * 0.30:.1f}" fill="none" {st} stroke-width="12" stroke-dasharray="45,30"/>'])
        elif "冰箱" in item.name:
            parts.extend([f'<line x1="{-w/2:.1f}" y1="{-d/2:.1f}" x2="{w/2:.1f}" y2="{d/2:.1f}" {st} stroke-width="10" stroke-dasharray="55,35"/>', f'<line x1="{w/2:.1f}" y1="{-d/2:.1f}" x2="{-w/2:.1f}" y2="{d/2:.1f}" {st} stroke-width="10" stroke-dasharray="55,35"/>', f'<line x1="{-w/2:.1f}" y1="{-d/2 + 35:.1f}" x2="{w/2:.1f}" y2="{-d/2 + 35:.1f}" {st} stroke-width="14"/>'])
        else:
            arr_y, arr_hw = -d / 2.0 + min(130.0, d * 0.25), min(65.0, w * 0.18)
            parts.append(f'<polygon points="0,{-d/2 + 22:.1f} {-arr_hw:.1f},{arr_y:.1f} {arr_hw:.1f},{arr_y:.1f}" {st} fill="none" stroke-width="12"/>')
    elif item.category == "bed":
        parts.append(box_rect)
        if sym == "tatami" or "榻榻米" in item.name:
            parts.extend([f'<line x1="0" y1="{-d/2:.1f}" x2="0" y2="{d/2:.1f}" {st} stroke-width="11" stroke-dasharray="55,35"/>', f'<line x1="{-w/2:.1f}" y1="0" x2="{w/2:.1f}" y2="0" {st} stroke-width="11" stroke-dasharray="55,35"/>'])
        else:
            hb, pw, ph = min(130.0, d * 0.08), min(650.0, w * 0.34), min(360.0, d * 0.18)
            parts.extend([f'<rect x="{-w/2:.1f}" y="{d/2 - hb:.1f}" width="{w:.1f}" height="{hb:.1f}" fill="{stroke}" fill-opacity="0.30" {st} stroke-width="12"/>', *[f'<rect x="{px_c - pw/2:.1f}" y="{d/2 - hb - ph - 35:.1f}" width="{pw:.1f}" height="{ph:.1f}" rx="40" ry="40" fill="none" {st} stroke-width="12"/>' for px_c in (-w * 0.23, w * 0.23)], f'<path d="M {-w/2:.1f},0 Q 0,{d*0.12:.1f} {w/2:.1f},0" fill="none" {st} stroke-width="12" stroke-dasharray="60,40"/>'])
    elif item.category == "sofa":
        parts.append(box_rect)
        if d <= 480.0:
            parts.append(f'<rect x="{-w/2 + 35:.1f}" y="{-d/2 + 35:.1f}" width="{w - 70:.1f}" height="{d - 70:.1f}" fill="none" {st} stroke-width="10" stroke-dasharray="45,30"/>')
        else:
            bt, at, seats = min(160.0, d * 0.22), min(140.0, w * 0.12), (3 if w >= 1800.0 else (2 if w >= 1200.0 else 1))
            parts.extend([f'<polyline points="{-w/2 + at:.1f},{-d/2:.1f} {-w/2 + at:.1f},{d/2 - bt:.1f} {w/2 - at:.1f},{d/2 - bt:.1f} {w/2 - at:.1f},{-d/2:.1f}" fill="none" {st} stroke-width="14"/>', *[f'<line x1="{-w/2 + at + (w - 2 * at) * (k / seats):.1f}" y1="{-d/2:.1f}" x2="{-w/2 + at + (w - 2 * at) * (k / seats):.1f}" y2="{d/2 - bt:.1f}" {st} stroke-width="10"/>' for k in range(1, seats)]])
    elif item.category == "chair":
        bt = min(85.0, d * 0.20)
        parts.extend([f'<rect x="{-w/2:.1f}" y="{-d/2:.1f}" width="{w:.1f}" height="{d:.1f}" rx="45" ry="45" fill="{fill}" fill-opacity="{fill_op}" {st} stroke-width="{sw}"/>', f'<path d="M {-w*0.42:.1f},{d/2 - bt:.1f} Q 0,{d/2 + bt*0.35:.1f} {w*0.42:.1f},{d/2 - bt:.1f}" fill="none" {st} stroke-width="18"/>'])
    else:
        parts.append(box_rect)
        if sym == "screen" or "屏风" in item.name:
            parts.append(f'<polyline points="{" ".join(f"{-w/2 + 15 + (w - 30) * (k / 6):.1f},{-d*0.35 if k % 2 == 0 else d*0.35:.1f}" for k in range(7))}" fill="none" {st} stroke-width="14"/>')
        elif sym == "fireplace" or "壁炉" in item.name:
            parts.append(f'<rect x="{-w*0.29:.1f}" y="{-d/2 + 12:.1f}" width="{w*0.58:.1f}" height="{max(40.0, d*0.35):.1f}" fill="none" {st} stroke-width="12"/>')
        elif sym == "elevator" or "电梯" in item.name:
            iw, idp = max(200.0, w - 160.0), max(200.0, d - 160.0)
            parts.extend([f'<line x1="{-w/2:.1f}" y1="{-d/2:.1f}" x2="{w/2:.1f}" y2="{d/2:.1f}" stroke="{stroke}" stroke-width="8" stroke-opacity="0.28" stroke-dasharray="45,35"/>', f'<line x1="{w/2:.1f}" y1="{-d/2:.1f}" x2="{-w/2:.1f}" y2="{d/2:.1f}" stroke="{stroke}" stroke-width="8" stroke-opacity="0.28" stroke-dasharray="45,35"/>', f'<rect x="{-iw/2:.1f}" y="{-idp/2:.1f}" width="{iw:.1f}" height="{idp:.1f}" fill="none" {st} stroke-width="14"/>', f'<rect x="-400" y="{-d/2 - 12:.1f}" width="800" height="56" fill="#BAE6FD" {st} stroke-width="12"/>', f'<line x1="0" y1="{-d/2 - 12:.1f}" x2="0" y2="{-d/2 + 44:.1f}" {st} stroke-width="12"/>'])
        elif item.category != "table":
            arr_y, arr_hw = -d / 2.0 + min(130.0, d * 0.25), min(65.0, w * 0.18)
            parts.append(f'<polygon points="0,{-d/2 + 22:.1f} {-arr_hw:.1f},{arr_y:.1f} {arr_hw:.1f},{arr_y:.1f}" fill="{stroke}"/>')

    is_upper, is_low_base = (tf.z_mm >= 1150.0 and item.category == "cabinet"), (tf.z_mm < 1150.0 and item.category == "cabinet" and h <= 950.0)
    hide_txt = ((sym in {"curtain", "sheer"} or "窗帘" in item.name or "纱帘" in item.name) and min(w, d) < 220.0) or (suppress_rect and max(w, d) <= 580.0 and ("转角" in item.name or "包角" in item.name)) or (is_upper and ("顶吊柜" in item.name or "封顶柜" in item.name))
    one_line = ((sym == "sill" or any(k in item.name for k in ("飘窗", "窗台", "地台"))) and min(w, d) < 260.0) or is_upper or (is_low_base and min(w, d) < 330.0)
    if not hide_txt:
        local_trot = 90.0 if (item.shape != "circle" and d > w * 1.25) else 0.0
        local_trot += 180.0 if 90.5 < ((-tf.rot_deg + local_trot) % 360.0) < 270.5 else 0.0
        cap_sz = 76.0 if is_upper else (88.0 if (is_low_base and min(w, d) < 330.0) else 125.0)
        tf_sz = min(cap_sz, max(54.0 if one_line else 68.0, min(max(w, d) / max(4.0, len(item.name) + 0.8), min(w, d) * (0.24 if is_upper else 0.30))))
        y_off, t_col = (d * 0.22 if is_upper else (-d * (0.22 if min(w, d) < 330.0 else 0.16) if is_low_base else 0.0)), (("#9A3412" if not overlay_mode else name_col) if is_upper else name_col)
        lbl_txt, dim_txt = (f"吊:{item.name.replace('吊柜', '柜')}" if (is_upper and "吊" not in item.name[:2]) else item.name), (f"⌀{round(w)}" if item.shape == "circle" else f"{round(w)}x{round(d)}")
        parts.extend([f'<g transform="translate(0.0,{y_off:.1f}) rotate({local_trot:.1f})"><text x="0" y="{tf_sz * 0.32 if one_line else -tf_sz * 0.12:.1f}" fill="{t_col}" font-size="{tf_sz:.1f}" font-weight="bold" text-anchor="middle">{escape(lbl_txt)}</text>', *([f'<text x="0" y="{tf_sz * 0.98:.1f}" fill="{dim_col}" font-size="{tf_sz * 0.80:.1f}" text-anchor="middle">{dim_txt}</text>'] if not one_line else []), "</g>"])
    return parts + ["</g>"]
