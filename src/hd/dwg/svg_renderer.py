"""Full-floor colored 2D layout SVG renderer for layout_2d.svg and layout_2d.png."""

from __future__ import annotations

from html import escape
from pathlib import Path

from shapely import snap
from shapely.geometry import LineString, MultiLineString, Polygon, box
from shapely.ops import linemerge, polylabel, unary_union

from hd.dwg.cad_svg import rasterize_svg_to_png
from hd.dwg.item_symbols import render_fused_countertops, render_item_symbol
from hd.schema import DiagnosticIssue, Opening, Wall
from hd.spatial.geom import door_swing_polygon, item_polygon, wall_polygon, wall_unit_vectors
from hd.spatial.solver import ResolvedScene

ROOM_FILLS = [
    "#FEF3C7",
    "#E0F2FE",
    "#DCFCE7",
    "#F3E8FF",
    "#FCE7F3",
    "#ECFCCB",
    "#F1F5F9",
]


def _polygon_to_path_d(poly: Polygon, sy) -> str:
    rings = [list(poly.exterior.coords)[:-1]] + [list(r.coords)[:-1] for r in poly.interiors]
    segments: list[str] = []
    for ring in rings:
        if len(ring) >= 3:
            coords = " L ".join(f"{px:.1f},{sy(py):.1f}" for px, py in ring)
            segments.append(f"M {coords} Z")
    return " ".join(segments)


def _render_fused_wall_group(
    walls: list[Wall],
    group_id: str,
    fill: str,
    stroke: str,
    sy,
) -> list[str]:
    if not walls:
        return []
    merged = unary_union([wall_polygon(w).buffer(8.0, join_style=1) for w in walls]).buffer(-8.0, join_style=1)
    if merged.is_empty:
        return []
    polys = [merged] if merged.geom_type == "Polygon" else [g for g in merged.geoms if g.geom_type == "Polygon" and not g.is_empty]
    out: list[str] = []
    for idx, poly in enumerate(polys, start=1):
        d_attr = _polygon_to_path_d(poly, sy)
        if d_attr:
            out.append(f'<path id="{group_id}_{idx}" d="{d_attr}" fill="{fill}" stroke="{stroke}" stroke-width="15" fill-rule="evenodd"/>')
    return out


def _wall_rect_pts(wall: Wall, s0: float, s1: float, n_off: float, half_t: float, sy) -> str:
    _, ux, uy, lnx, lny = wall_unit_vectors(wall)
    x0, y0 = wall.start[0] + ux * s0, wall.start[1] + uy * s0
    x1, y1 = wall.start[0] + ux * s1, wall.start[1] + uy * s1
    corners = [
        (x0 + lnx * (n_off + half_t), y0 + lny * (n_off + half_t)),
        (x1 + lnx * (n_off + half_t), y1 + lny * (n_off + half_t)),
        (x1 + lnx * (n_off - half_t), y1 + lny * (n_off - half_t)),
        (x0 + lnx * (n_off - half_t), y0 + lny * (n_off - half_t)),
    ]
    return " ".join(f"{px:.1f},{sy(py):.1f}" for px, py in corners)


def _render_fused_windows(openings: list[Opening], wall_map: dict[str, Wall], sy) -> list[str]:
    by_thick: dict[float, list[LineString]] = {}
    for op in openings:
        wall = wall_map.get(op.wall_id)
        if op.kind != "window" or wall is None:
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
        t_tag = int(round(t_mm))
        frame_u = unary_union([g.buffer(t_mm / 2.0 + 1.5, cap_style=2, join_style=2, mitre_limit=3.0) for g in lines])
        f_polys = [frame_u] if frame_u.geom_type == "Polygon" else [g for g in frame_u.geoms if g.geom_type == "Polygon" and not g.is_empty]
        for idx, poly in enumerate(f_polys, start=1):
            out.append(f'<path id="windows_frame_{t_tag}_{idx}" d="{_polygon_to_path_d(poly, sy)}" fill="#FFFFFF" stroke="#0284C7" stroke-width="14" fill-rule="evenodd"/>')
        glass_half = min(25.0, t_mm * 0.22)
        glass_u = unary_union([g.buffer(glass_half, cap_style=2, join_style=2, mitre_limit=3.0) for g in lines])
        g_polys = [glass_u] if glass_u.geom_type == "Polygon" else [g for g in glass_u.geoms if g.geom_type == "Polygon" and not g.is_empty]
        for idx, poly in enumerate(g_polys, start=1):
            out.append(f'<path id="windows_glass_{t_tag}_{idx}" d="{_polygon_to_path_d(poly, sy)}" fill="#E0F2FE" stroke="#0284C7" stroke-width="11" fill-rule="evenodd"/>')
    return out


def _render_opening(op: Opening, wall: Wall, error_ids: set[str], sy) -> list[str]:
    if op.kind == "window":
        return []
    _, ux, uy, lnx, lny = wall_unit_vectors(wall)
    s_a, s_b = op.offset_mm, op.offset_mm + op.width_mm
    if op.kind == "sliding_door":
        ht_frame = wall.thickness_mm / 2.0 + 1.5
        frame_pts = _wall_rect_pts(wall, s_a, s_b, 0.0, ht_frame, sy)
        if op.style == "folding":
            n_pan = op.panels or max(2, round(op.width_mm / 480.0))
            amp = max(75.0, wall.thickness_mm * 0.55)
            z_pts = []
            for k in range(n_pan * 2 + 1):
                sk = s_a + (op.width_mm * k) / (n_pan * 2)
                nk = 0.0 if k % 2 == 0 else amp
                z_pts.append(f"{wall.start[0] + ux * sk + lnx * nk:.1f},{sy(wall.start[1] + uy * sk + lny * nk):.1f}")
            return [
                f'<polygon id="{op.id}_frame" points="{frame_pts}" fill="#FFFFFF" stroke="#0F766E" stroke-width="14"/>',
                f'<polyline id="{op.id}_fold" points="{" ".join(z_pts)}" fill="#CCFBF1" fill-opacity="0.35" stroke="#0F766E" stroke-width="18" stroke-linejoin="round"/>',
            ]
        leaf_ht = 0.11 * wall.thickness_mm
        if op.style == "center_open" or (op.panels or 2) >= 4:
            off = 0.17 * wall.thickness_mm
            w = op.width_mm
            leaves = [
                _wall_rect_pts(wall, s_a, s_a + 0.265 * w, off, leaf_ht, sy),
                _wall_rect_pts(wall, s_a + 0.235 * w, s_a + 0.494 * w, -off, leaf_ht, sy),
                _wall_rect_pts(wall, s_a + 0.506 * w, s_b - 0.235 * w, -off, leaf_ht, sy),
                _wall_rect_pts(wall, s_b - 0.265 * w, s_b, off, leaf_ht, sy),
            ]
            return [
                f'<polygon id="{op.id}_frame" points="{frame_pts}" fill="#FFFFFF" stroke="#0284C7" stroke-width="14"/>',
                *[f'<polygon id="{op.id}_leaf{i}" points="{pts}" fill="#BAE6FD" stroke="#0284C7" stroke-width="10"/>' for i, pts in enumerate(leaves, 1)],
            ]
        l1_pts = _wall_rect_pts(wall, s_a, s_a + 0.53 * op.width_mm, 0.16 * wall.thickness_mm, leaf_ht, sy)
        l2_pts = _wall_rect_pts(wall, s_a + 0.47 * op.width_mm, s_b, -0.16 * wall.thickness_mm, leaf_ht, sy)
        return [
            f'<polygon id="{op.id}_frame" points="{frame_pts}" fill="#FFFFFF" stroke="#0284C7" stroke-width="14"/>',
            f'<polygon id="{op.id}_leaf1" points="{l1_pts}" fill="#BAE6FD" stroke="#0284C7" stroke-width="10"/>',
            f'<polygon id="{op.id}_leaf2" points="{l2_pts}" fill="#BAE6FD" stroke="#0284C7" stroke-width="10"/>',
        ]

    ht = wall.thickness_mm / 2.0 + 4.0
    cut_pts = _wall_rect_pts(wall, s_a, s_b, 0.0, ht, sy)
    out = [f'<polygon id="{op.id}_gap" points="{cut_pts}" fill="#FFFFFF" stroke="none"/>']
    swing_poly = door_swing_polygon(op, wall)
    if op.kind == "door" and swing_poly is not None:
        pts = list(swing_poly.exterior.coords)[:-1]
        col = "#DC2626" if op.id in error_ids else "#0F766E"
        fill_pts = " ".join(f"{px:.1f},{sy(py):.1f}" for px, py in pts)
        arc_pts = " ".join(f"{px:.1f},{sy(py):.1f}" for px, py in pts[1:])
        out.append(f'<polygon id="swing_{op.id}_fill" points="{fill_pts}" fill="#CCFBF1" fill-opacity="0.28" stroke="none"/>')
        out.append(f'<line id="door_leaf_{op.id}" x1="{pts[0][0]:.1f}" y1="{sy(pts[0][1]):.1f}" x2="{pts[-1][0]:.1f}" y2="{sy(pts[-1][1]):.1f}" stroke="{col}" stroke-width="34" stroke-linecap="round"/>')
        out.append(f'<polyline id="swing_{op.id}_arc" points="{arc_pts}" fill="none" stroke="{col}" stroke-width="18" stroke-dasharray="70,50"/>')
        return out

    for sx_j, sy_j in ((wall.start[0] + ux * s_a, wall.start[1] + uy * s_a), (wall.start[0] + ux * s_b, wall.start[1] + uy * s_b)):
        out.append(f'<line x1="{sx_j + lnx * ht:.1f}" y1="{sy(sy_j + lny * ht):.1f}" x2="{sx_j - lnx * ht:.1f}" y2="{sy(sy_j - lny * ht):.1f}" stroke="#64748B" stroke-width="14" stroke-dasharray="60,40"/>')
    return out


def _build_occupied_union(scene: ResolvedScene):
    geoms = []
    wall_map = {w.id: w for w in scene.active_walls}
    for op in scene.active_openings:
        wall = wall_map.get(op.wall_id)
        if wall is not None:
            sp = door_swing_polygon(op, wall)
            if sp is not None:
                geoms.append(sp)
    for obs in scene.base_shell.fixed_obstacles:
        if obs.kind == "beam":
            continue
        hw, hd = obs.width_mm / 2.0, obs.depth_mm / 2.0
        geoms.append(box(obs.center[0] - hw, obs.center[1] - hd, obs.center[0] + hw, obs.center[1] + hd))
    for item in scene.items:
        if item.computed_transform is not None:
            geoms.append(item_polygon(item))
    return unary_union(geoms) if geoms else None


def render_layout_2d_svg(scene: ResolvedScene, issues: list[DiagnosticIssue], out_svg: Path) -> Path:
    """Render colored floorplan SVG/PNG with fused walls, CAD doors/windows, and polylabel tags."""
    out_svg.parent.mkdir(parents=True, exist_ok=True)
    xs = [pt[0] for pt in scene.base_shell.outer_boundary]
    ys = [pt[1] for pt in scene.base_shell.outer_boundary]
    min_x, max_x = min(xs), max(xs)
    min_y, max_y = min(ys), max(ys)
    pad = 800.0
    vb_x, vb_y = min_x - pad, min_y - pad
    vb_w = max(1000.0, max_x - min_x + 2 * pad)
    vb_h = max(1000.0, max_y - min_y + 2 * pad + 600.0)
    sy = lambda y: max_y - (y - min_y)  # noqa: E731

    error_ids: set[str] = {it for iss in issues if iss.severity == "error" for it in iss.items}
    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{vb_x:.1f} {vb_y:.1f} {vb_w:.1f} {vb_h:.1f}" '
        f'width="1400" height="{max(800, int(1400 * vb_h / vb_w))}" style="font-family:sans-serif">',
        f'<rect x="{vb_x:.1f}" y="{vb_y:.1f}" width="{vb_w:.1f}" height="{vb_h:.1f}" fill="#FFFFFF"/>',
    ]

    # 1. Room fills + dashed open-zone dividers (where no masonry wall separates zones)
    room_polys: list[tuple[str, Polygon]] = []
    for idx, room in enumerate(scene.rooms):
        fill = ROOM_FILLS[idx % len(ROOM_FILLS)]
        p_str = " ".join(f"{px:.1f},{sy(py):.1f}" for px, py in room.polygon)
        parts.append(f'<polygon points="{p_str}" fill="{fill}" fill-opacity="0.7" stroke="none"/>')
        room_polys.append((room.name, Polygon(room.polygon)))
    if room_polys:
        rb = unary_union([p.boundary for _, p in room_polys])
        w_mask = unary_union([wall_polygon(w).buffer(35.0) for w in scene.active_walls]) if scene.active_walls else Polygon()
        open_b = rb.difference(w_mask) if not w_mask.is_empty else rb
        b_lines = [open_b] if open_b.geom_type == "LineString" else ([g for g in getattr(open_b, "geoms", []) if g.geom_type == "LineString"])
        for seg in b_lines:
            if seg.length >= 80.0:
                l_pts = " ".join(f"{px:.1f},{sy(py):.1f}" for px, py in seg.coords)
                parts.append(f'<polyline class="zone-divider" points="{l_pts}" fill="none" stroke="#475569" stroke-width="20" stroke-dasharray="120,80" stroke-linecap="round"/>')

    # 2. Fused active walls (load-bearing, new, partition) — demolished walls omitted from layout plan
    new_wall_ids = {w.id for w in scene.variant.new_walls}
    parts.extend(_render_fused_wall_group([w for w in scene.active_walls if w.load_bearing], "walls_bearing", "#111827", "#000000", sy))
    parts.extend(_render_fused_wall_group([w for w in scene.active_walls if not w.load_bearing and w.id not in new_wall_ids], "walls_part", "#6B7280", "#374151", sy))
    parts.extend(_render_fused_wall_group([w for w in scene.active_walls if not w.load_bearing and w.id in new_wall_ids], "walls_new", "#64748B", "#2563EB", sy))

    # 4. CAD door & window symbols (fused mitered windows + doors/sliding/arches)
    wall_map = {w.id: w for w in scene.active_walls}
    parts.extend(_render_fused_windows(scene.active_openings, wall_map, sy))
    for op in scene.active_openings:
        wall = wall_map.get(op.wall_id)
        if wall is not None:
            parts.extend(_render_opening(op, wall, error_ids, sy))

    # 5. Fixed obstacles (overhead beams as light dashed outlines; shafts/pipes as solid blocks)
    for obs in scene.base_shell.fixed_obstacles:
        ox, oy = obs.center[0] - obs.width_mm / 2.0, sy(obs.center[1] + obs.depth_mm / 2.0)
        if obs.kind == "beam":
            parts.append(
                f'<rect id="{obs.id}" x="{ox:.1f}" y="{oy:.1f}" width="{obs.width_mm:.1f}" height="{obs.depth_mm:.1f}" '
                f'fill="none" stroke="#94A3B8" stroke-width="18" stroke-dasharray="160,100"/>'
            )
            continue
        parts.append(
            f'<rect id="{obs.id}" x="{ox:.1f}" y="{oy:.1f}" width="{obs.width_mm:.1f}" height="{obs.depth_mm:.1f}" '
            f'fill="#475569" stroke="#0F172A" stroke-width="20"/>'
        )
        parts.append(
            f'<line x1="{ox:.1f}" y1="{oy:.1f}" x2="{ox + obs.width_mm:.1f}" y2="{oy + obs.depth_mm:.1f}" '
            f'stroke="#0F172A" stroke-width="14"/>'
        )

    # 6. Scene items with distinct architectural 2D symbols
    fused_paths, fused_ids = render_fused_countertops(scene.items, error_ids, sy)
    parts.extend(fused_paths)
    for item in sorted(scene.items, key=lambda i: i.computed_transform.z_mm if i.computed_transform else 0.0):
        parts.extend(render_item_symbol(item, item.id in error_ids, sy, suppress_rect=(item.id in fused_ids)))

    # 7. Polylabel anti-occlusion adaptive room labels
    occupied_union = _build_occupied_union(scene)
    for rname, poly in room_polys:
        area_m2 = poly.area / 1_000_000.0
        free_zone = poly.difference(occupied_union) if occupied_union is not None else poly
        if free_zone.is_empty:
            target = poly
        elif free_zone.geom_type == "Polygon":
            target = free_zone
        else:
            cands = [g for g in free_zone.geoms if g.geom_type == "Polygon" and not g.is_empty]
            target = max(cands, key=lambda g: g.area) if cands else poly
        pt = polylabel(target, tolerance=40.0)
        r_clear = target.exterior.distance(pt)
        fsize = max(95.0, min(180.0, r_clear * 0.35))
        lx, ly = pt.x, sy(pt.y) - fsize * 0.25
        parts.append(
            f'<text x="{lx:.1f}" y="{ly:.1f}" fill="#334155" font-size="{fsize:.1f}" font-weight="bold" text-anchor="middle">'
            f'<tspan x="{lx:.1f}" dy="0">{escape(rname)}</tspan>'
            f'<tspan x="{lx:.1f}" dy="{fsize * 1.15:.1f}" font-size="{fsize * 0.85:.1f}" font-weight="normal">({area_m2:.1f}m²)</tspan>'
            f'</text>'
        )

    # 8. Status banner
    err_cnt = sum(1 for i in issues if i.severity == "error")
    status_txt = f"Variant: {scene.variant.variant_id} | PASS (0 errors)" if err_cnt == 0 else f"Variant: {scene.variant.variant_id} | FAIL ({err_cnt} errors)"
    banner_col = "#15803D" if err_cnt == 0 else "#B91C1C"
    parts.append(f'<text x="{min_x:.1f}" y="{sy(min_y) + 450:.1f}" fill="{banner_col}" font-size="240" font-weight="bold">{escape(status_txt)}</text>')
    parts.append("</svg>")
    out_svg.write_text("\n".join(parts), encoding="utf-8")
    rasterize_svg_to_png(out_svg, width_px=2200)
    return out_svg
