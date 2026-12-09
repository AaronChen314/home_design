"""Zero-blindspot unmodeled CAD stroke diff renderer against solved scene geometry."""

from __future__ import annotations

from html import escape
from pathlib import Path

from shapely.geometry import LineString, Polygon, box
from shapely.ops import unary_union

from hd.dwg.cad_svg import rasterize_svg_to_png
from hd.spatial.geom import door_swing_polygon, item_polygon, wall_polygon
from hd.spatial.solver import ResolvedScene

SKIP_DIFF_TOKENS = ("标注", "DIM", "图框", "中心线", "AXIS")


def _diff_stroke_color(layer: str) -> str:
    if "窗帘" in layer:
        return "#A855F7"
    if any(k in layer for k in ("洁具", "上水", "下水")):
        return "#00F5FF"
    return "#FF007F"


def render_unmodeled_diff(geom: dict[str, object], scene: ResolvedScene, out_svg: Path) -> dict[str, object]:
    """Highlight CAD strokes not covered by modeled walls, obstacles, doors, or items."""
    out_svg.parent.mkdir(parents=True, exist_ok=True)
    wall_map = {w.id: w for w in scene.active_walls}
    cov_parts = [wall_polygon(w).buffer(8.0) for w in scene.active_walls]
    cov_parts.extend(
        box(o.center[0] - o.width_mm / 2.0, o.center[1] - o.depth_mm / 2.0, o.center[0] + o.width_mm / 2.0, o.center[1] + o.depth_mm / 2.0).buffer(8.0)
        for o in scene.base_shell.fixed_obstacles
        if o.kind != "beam"
    )
    for op in scene.active_openings:
        w = wall_map.get(op.wall_id)
        if w is not None and (sp := door_swing_polygon(op, w)) is not None:
            cov_parts.append(sp.buffer(25.0))
    cov_parts.extend(item_polygon(it).buffer(6.0) for it in scene.items if it.computed_transform is not None)
    covered = unary_union(cov_parts) if cov_parts else Polygon()

    outer_clip = Polygon(scene.base_shell.outer_boundary).buffer(800.0)
    vx0, vy0, vx1, vy1 = outer_clip.bounds
    vb_w, vb_h = max(1000.0, vx1 - vx0), max(1000.0, vy1 - vy0)
    sx = lambda x: x - vx0  # noqa: E731
    sy = lambda y: vy1 - y  # noqa: E731

    room_polys = [(r.name, Polygon(r.polygon).buffer(250.0)) for r in scene.rooms]
    counts: dict[str, int] = {}
    unmod_svg: list[str] = []

    for lay, _, _, pts, closed in geom["strokes"]:  # type: ignore[attr-defined]
        lay_s = str(lay)
        if any(tok in lay_s.upper() for tok in SKIP_DIFF_TOKENS) or len(pts) < 2:
            continue
        coords = list(pts) + ([pts[0]] if closed else [])
        ls = LineString(coords)
        if ls.length < 40.0 or not ls.intersects(outer_clip):
            continue
        uncov = ls.difference(covered).length if not covered.is_empty else ls.length
        if uncov < 60.0 or (uncov / ls.length) <= 0.25:
            continue
        col = _diff_stroke_color(lay_s)
        p_str = " ".join(f"{sx(px):.1f},{sy(py):.1f}" for px, py in coords)
        unmod_svg.append(f'<polyline points="{p_str}" fill="none" stroke="{col}" stroke-width="20" stroke-linecap="round"/>')
        mid = ls.interpolate(0.5, normalized=True)
        rname = next((rn for rn, rp in room_polys if rp.contains(mid)), "其他")
        counts[rname] = counts.get(rname, 0) + 1

    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {vb_w:.1f} {vb_h:.1f}" width="2400" height="{max(500, int(2400 * vb_h / vb_w))}" font-family="sans-serif">',
        f'<rect x="0" y="0" width="{vb_w:.1f}" height="{vb_h:.1f}" fill="#090D16"/>',
    ]
    for w in scene.active_walls:
        p_str = " ".join(f"{sx(px):.1f},{sy(py):.1f}" for px, py in list(wall_polygon(w).exterior.coords)[:-1])
        parts.append(f'<polygon points="{p_str}" fill="#1E293B" stroke="#334155" stroke-width="10"/>')
    for it in scene.items:
        if it.computed_transform is not None:
            p_str = " ".join(f"{sx(px):.1f},{sy(py):.1f}" for px, py in list(item_polygon(it).exterior.coords)[:-1])
            parts.append(f'<polygon points="{p_str}" fill="#0F172A" fill-opacity="0.7" stroke="#334155" stroke-width="8"/>')
    parts.extend(unmod_svg)
    parts.append(f'<text x="80" y="220" fill="#F8FAFC" font-size="140" font-weight="bold">{escape(f"Unmodeled CAD Strokes: {len(unmod_svg)}")}</text>')
    parts.append("</svg>")
    out_svg.write_text("\n".join(parts), encoding="utf-8")
    png_path = rasterize_svg_to_png(out_svg, width_px=2400)
    return {
        "unmodeled_stroke_count": len(unmod_svg),
        "unmodeled_by_room": counts,
        "unmodeled_diff_svg": str(out_svg),
        "unmodeled_diff_png": str(png_path) if png_path else None,
    }
