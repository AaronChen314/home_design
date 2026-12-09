"""1:1 coordinate-locked semi-transparent alpha overlay renderer for CAD vs JSON verification."""

from __future__ import annotations

from html import escape
from pathlib import Path

from shapely import snap
from shapely.geometry import LineString, MultiLineString, Polygon, box
from shapely.ops import linemerge, polylabel, unary_union

from hd.dwg.cad_svg import build_layer_style_table, extract_cad_geometry, rasterize_svg_to_png
from hd.dwg.converter import ensure_dxf
from hd.dwg.diff_svg import render_unmodeled_diff
from hd.dwg.item_symbols import render_fused_countertops, render_item_symbol
from hd.dwg.parser import _compute_geometry_anchor
from hd.dwg.splitter import cluster_modelspace_sheets
from hd.schema import BaseShell, FixedObstacle, Opening, RoomPoly, SceneItem, Wall
from hd.spatial.geom import door_swing_polygon, wall_polygon, wall_unit_vectors
from hd.spatial.solver import load_scene, solve_scene

FURN_TOKENS = ("家具", "厨", "洁", "窗帘", "FURN")


def _classify_stroke(layer: str, *, include_items: bool) -> tuple[str, float, float]:
    up = layer.upper()
    if "墙" in layer or "WALL" in up:
        return ("#00F5FF", 0.92, 18.0)
    if ("门" in layer or "窗" in layer or "DOOR" in up or "WIND" in up) and "窗帘" not in layer:
        return ("#34D399", 0.92, 14.0)
    if include_items and any(tok in up for tok in FURN_TOKENS):
        return ("#38BDF8", 0.88, 13.0)
    return ("#475569", 0.40, 9.0)


def _obs_box(obs: FixedObstacle) -> Polygon:
    return box(obs.center[0] - obs.width_mm / 2.0, obs.center[1] - obs.depth_mm / 2.0, obs.center[0] + obs.width_mm / 2.0, obs.center[1] + obs.depth_mm / 2.0)


def _compute_metrics(
    geom: dict[str, object], outer_poly: Polygon, walls: list[Wall], obstacles: list[FixedObstacle], rooms: list[RoomPoly],
) -> dict[str, object]:
    clip_box = outer_poly.buffer(500.0)
    hatch_polys: list[Polygon] = []
    tiny_symbol_hatches = 0
    for _, loops in geom["hatches"]:  # type: ignore[attr-defined]
        for pts in loops:
            if len(pts) >= 3:
                p = Polygon(pts).buffer(0.0)
                if not p.is_empty and p.area >= 20_000.0:
                    hatch_polys.append(p)
                elif not p.is_empty and p.area > 1.0:
                    tiny_symbol_hatches += 1
    hatch_union = unary_union(hatch_polys).intersection(clip_box) if hatch_polys else Polygon()
    obs_polys = [_obs_box(o) for o in obstacles if o.kind != "beam"]
    wall_polys = [wall_polygon(w) for w in walls]
    struct_union = unary_union(wall_polys + obs_polys).buffer(15.0) if (wall_polys or obs_polys) else Polygon()

    cad_hatch_m2 = round(hatch_union.area / 1_000_000.0, 2)
    recall = round(hatch_union.intersection(struct_union).area / hatch_union.area, 4) if hatch_union.area > 1.0 else None
    shell_parts = [Polygon(r.polygon).buffer(0.0) for r in rooms] + wall_polys + obs_polys
    shell_union = unary_union(shell_parts) if shell_parts else Polygon()
    coverage = round(shell_union.intersection(outer_poly).area / outer_poly.area, 4) if outer_poly.area > 1.0 else None
    return {
        "cad_hatch_area_m2": cad_hatch_m2,
        "tiny_symbol_hatch_count": tiny_symbol_hatches,
        "wall_hatch_recall": recall,
        "shell_coverage_ratio": coverage,
    }


def _render_fused_overlay_windows(openings: list[Opening], wall_map: dict[str, Wall], sx, sy) -> list[str]:
    by_thick: dict[float, list[LineString]] = {}
    for op in openings:
        wall = wall_map.get(op.wall_id)
        if op.kind not in {"window", "sliding_door"} or wall is None:
            continue
        _, ux, uy, _, _ = wall_unit_vectors(wall)
        p1 = (wall.start[0] + ux * op.offset_mm, wall.start[1] + uy * op.offset_mm)
        p2 = (wall.start[0] + ux * (op.offset_mm + op.width_mm), wall.start[1] + uy * (op.offset_mm + op.width_mm))
        by_thick.setdefault(round(wall.thickness_mm, 1), []).append(LineString([p1, p2]))

    out: list[str] = []
    for t_mm, segs in sorted(by_thick.items()):
        if len(segs) == 1:
            lines = segs
        else:
            ml = MultiLineString(segs)
            snapped = snap(ml, ml, 2.0)
            merged = snapped if snapped.geom_type == "LineString" else linemerge(snapped)
            lines = [merged] if merged.geom_type == "LineString" else [g for g in merged.geoms if g.geom_type == "LineString"]
        if not lines:
            continue
        u = unary_union([g.buffer(t_mm / 2.0, cap_style=2, join_style=2, mitre_limit=3.0) for g in lines])
        polys = [u] if u.geom_type == "Polygon" else [g for g in u.geoms if g.geom_type == "Polygon" and not g.is_empty]
        for poly in polys:
            rings = [list(poly.exterior.coords)[:-1]] + [list(r.coords)[:-1] for r in poly.interiors]
            d_str = " ".join("M " + " L ".join(f"{sx(px):.1f},{sy(py):.1f}" for px, py in r) + " Z" for r in rings if len(r) >= 3)
            if d_str:
                out.append(f'<path d="{d_str}" fill="#E879F9" fill-opacity="0.25" stroke="#E879F9" stroke-width="20" fill-rule="evenodd"/>')
    return out


def _render_overlay_svg(
    geom: dict[str, object], viewport: tuple[float, float, float, float], out_svg: Path, *,
    rooms: list[RoomPoly], walls: list[Wall], openings: list[Opening],
    obstacles: list[FixedObstacle], items: list[SceneItem], include_items: bool, png_width: int,
) -> tuple[Path, Path | None]:
    vx0, vy0, vx1, vy1 = viewport
    vb_w, vb_h = max(500.0, vx1 - vx0), max(500.0, vy1 - vy0)
    sx = lambda x: x - vx0  # noqa: E731
    sy = lambda y: vy1 - y  # noqa: E731

    out = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {vb_w:.1f} {vb_h:.1f}" '
        f'width="{png_width}" height="{max(500, int(png_width * vb_h / vb_w))}" '
        'font-family="PingFang SC,Heiti SC,Microsoft YaHei,sans-serif">',
        f'<rect x="0" y="0" width="{vb_w:.1f}" height="{vb_h:.1f}" fill="#090D16"/>',
    ]

    # Bottom CAD truth layer
    for _, loops in geom["hatches"]:  # type: ignore[attr-defined]
        d_str = " ".join("M " + " L ".join(f"{sx(px):.1f},{sy(py):.1f}" for px, py in pts) + " Z" for pts in loops)
        out.append(f'<path d="{d_str}" fill="#06B6D4" fill-opacity="0.35" fill-rule="evenodd" stroke="none"/>')

    for lay, _, dash, pts, closed in geom["strokes"]:  # type: ignore[attr-defined]
        col, op, sw = _classify_stroke(str(lay), include_items=include_items)
        p_str = " ".join(f"{sx(px):.1f},{sy(py):.1f}" for px, py in pts)
        tag = "polygon" if closed else "polyline"
        out.append(
            f'<{tag} points="{p_str}" fill="none" stroke="{col}" stroke-opacity="{op}" '
            f'stroke-width="{sw}" stroke-linejoin="round"{dash}/>'
        )

    # Top JSON recognition layer
    for room in rooms:
        p_str = " ".join(f"{sx(px):.1f},{sy(py):.1f}" for px, py in room.polygon)
        out.append(f'<polygon points="{p_str}" fill="none" stroke="#FACC15" stroke-width="18" stroke-dasharray="140,90"/>')
        pt = polylabel(Polygon(room.polygon), tolerance=40.0)
        out.append(f'<text x="{sx(pt.x):.1f}" y="{sy(pt.y):.1f}" fill="#FACC15" font-size="180" font-weight="bold" text-anchor="middle">{escape(room.name)}</text>')

    for wall in walls:
        pts = list(wall_polygon(wall).exterior.coords)[:-1]
        p_str = " ".join(f"{sx(px):.1f},{sy(py):.1f}" for px, py in pts)
        fill, stroke = ("#EF4444", "#FCA5A5") if wall.load_bearing else ("#F97316", "#FDBA74")
        out.append(f'<polygon points="{p_str}" fill="{fill}" fill-opacity="0.45" stroke="{stroke}" stroke-width="14"/>')
        mx, my = (wall.start[0] + wall.end[0]) / 2.0, (wall.start[1] + wall.end[1]) / 2.0
        out.append(f'<text x="{sx(mx):.1f}" y="{sy(my):.1f}" fill="#FFFFFF" font-size="105" text-anchor="middle">{escape(wall.id)}</text>')

    wall_map = {w.id: w for w in walls}
    out.extend(_render_fused_overlay_windows(openings, wall_map, sx, sy))
    for op in openings:
        wall = wall_map.get(op.wall_id)
        if wall is None or op.kind in {"window", "sliding_door"}:
            continue
        _, ux, uy, lnx, lny = wall_unit_vectors(wall)
        sx1, sy1 = wall.start[0] + ux * op.offset_mm, wall.start[1] + uy * op.offset_mm
        sx2, sy2 = wall.start[0] + ux * (op.offset_mm + op.width_mm), wall.start[1] + uy * (op.offset_mm + op.width_mm)
        ht = wall.thickness_mm / 2.0 + 4.0
        box_pts = " ".join(
            f"{sx(px):.1f},{sy(py):.1f}"
            for px, py in [(sx1 + lnx * ht, sy1 + lny * ht), (sx2 + lnx * ht, sy2 + lny * ht), (sx2 - lnx * ht, sy2 - lny * ht), (sx1 - lnx * ht, sy1 - lny * ht)]
        )
        if op.kind == "door" and (sp := door_swing_polygon(op, wall)) is not None:
            pts = list(sp.exterior.coords)[:-1]
            arc_pts = " ".join(f"{sx(px):.1f},{sy(py):.1f}" for px, py in pts[1:])
            out.append(f'<line x1="{sx(pts[0][0]):.1f}" y1="{sy(pts[0][1]):.1f}" x2="{sx(pts[-1][0]):.1f}" y2="{sy(pts[-1][1]):.1f}" stroke="#22C55E" stroke-width="30" stroke-linecap="round"/>')
            out.append(f'<polyline points="{arc_pts}" fill="none" stroke="#4ADE80" stroke-width="18" stroke-dasharray="70,50"/>')
        else:
            out.append(f'<polygon points="{box_pts}" fill="none" stroke="#4ADE80" stroke-width="18" stroke-dasharray="60,40"/>')

    for obs in obstacles:
        ox, oy = sx(obs.center[0] - obs.width_mm / 2.0), sy(obs.center[1] + obs.depth_mm / 2.0)
        if obs.kind == "beam":
            out.append(f'<rect x="{ox:.1f}" y="{oy:.1f}" width="{obs.width_mm:.1f}" height="{obs.depth_mm:.1f}" fill="none" stroke="#C084FC" stroke-width="16" stroke-dasharray="140,90"/>')
        else:
            out.append(f'<rect x="{ox:.1f}" y="{oy:.1f}" width="{obs.width_mm:.1f}" height="{obs.depth_mm:.1f}" fill="#A855F7" fill-opacity="0.45" stroke="#D8B4FE" stroke-width="18"/>')

    if include_items:
        fused_paths, fused_ids = render_fused_countertops(items, set(), sy, sx=sx, overlay_mode=True)
        out.extend(fused_paths)
        for it in items:
            out.extend(render_item_symbol(it, False, sy, sx=sx, overlay_mode=True, suppress_rect=(it.id in fused_ids)))

    out.append("</svg>")
    out_svg.write_text("\n".join(out), encoding="utf-8")
    return out_svg, rasterize_svg_to_png(out_svg, width_px=png_width)


def render_alpha_overlay(
    input_path: Path,
    sheet_id: str,
    base_path: Path,
    out_dir: Path,
    state_path: Path | None = None,
    gap_mm: float = 2000.0,
) -> dict[str, object]:
    """Render 1:1 CAD-vs-JSON alpha overlays (base, optional layout, and 4 quadrants)."""
    if not base_path.exists():
        raise FileNotFoundError(f"BaseShell file not found: {base_path}")
    out_dir.mkdir(parents=True, exist_ok=True)
    base = BaseShell.model_validate_json(base_path.read_text(encoding="utf-8"))

    if state_path is not None:
        scene = solve_scene(load_scene(state_path))
        walls, openings, rooms, items = scene.active_walls, scene.active_openings, scene.rooms, scene.items
    else:
        walls, openings, rooms, items = base.walls, base.openings, base.rooms, []

    dxf_path, converter_used, conv_warning = ensure_dxf(input_path, out_dir / "_converted", out_dir / ".hd_logs")
    doc, islands = cluster_modelspace_sheets(dxf_path, gap_mm=gap_mm)
    match = next(((isl, ents) for isl, ents in islands if isl.sheet_id == sheet_id), None)
    if match is None:
        raise ValueError(f"Unknown sheet_id '{sheet_id}' in {input_path}; available={[i.sheet_id for i, _ in islands]}")
    island, ents = match

    layer_info = build_layer_style_table(doc)
    ax, ay = _compute_geometry_anchor(ents, doc, layer_info, (island.min_x, island.min_y))
    geom = extract_cad_geometry(ents, doc, layer_info, offset_xy=(ax, ay))

    outer_poly = Polygon(base.outer_boundary)
    min_x, min_y, max_x, max_y = outer_poly.bounds
    mid_x, mid_y = (min_x + max_x) / 2.0, (min_y + max_y) / 2.0
    full_vp = (min_x - 1000.0, min_y - 1000.0, max_x + 1000.0, max_y + 1000.0)

    base_svg, base_png = _render_overlay_svg(
        geom, full_vp, out_dir / "base_overlay.svg",
        rooms=base.rooms, walls=base.walls, openings=base.openings, obstacles=base.fixed_obstacles, items=[], include_items=False, png_width=2400,
    )
    layout_svg: Path | None = None
    layout_png: Path | None = None
    unmodeled_audit: dict[str, object] | None = None
    if state_path is not None:
        layout_svg, layout_png = _render_overlay_svg(
            geom, full_vp, out_dir / "layout_overlay.svg",
            rooms=rooms, walls=walls, openings=openings, obstacles=base.fixed_obstacles, items=items, include_items=True, png_width=2400,
        )
        unmodeled_audit = render_unmodeled_diff(geom, scene, out_dir / "unmodeled_diff.svg")

    quad_boxes = {
        "q1_nw": (min_x - 1000.0, mid_y - 600.0, mid_x + 600.0, max_y + 1000.0),
        "q2_ne": (mid_x - 600.0, mid_y - 600.0, max_x + 1000.0, max_y + 1000.0),
        "q3_sw": (min_x - 1000.0, min_y - 1000.0, mid_x + 600.0, mid_y + 600.0),
        "q4_se": (mid_x - 600.0, min_y - 1000.0, max_x + 1000.0, mid_y + 600.0),
    }
    quadrants: dict[str, str] = {}
    for qname, qvp in quad_boxes.items():
        qsvg, qpng = _render_overlay_svg(
            geom, qvp, out_dir / f"{qname}.svg",
            rooms=rooms, walls=walls, openings=openings, obstacles=base.fixed_obstacles, items=items, include_items=(state_path is not None), png_width=2200,
        )
        quadrants[qname] = str(qpng or qsvg)

    metrics = _compute_metrics(geom, outer_poly, walls, base.fixed_obstacles, rooms)
    return {
        "ok": True, "sheet_id": sheet_id, "converter_used": converter_used, "converter_warning": conv_warning,
        "anchor_raw_mm": [round(ax, 2), round(ay, 2)], "metrics": metrics,
        "base_overlay_svg": str(base_svg), "base_overlay_png": str(base_png) if base_png else None,
        "layout_overlay_svg": str(layout_svg) if layout_svg else None,
        "layout_overlay_png": str(layout_png) if layout_png else None,
        "unmodeled_audit": unmodeled_audit, "quadrants": quadrants,
    }
