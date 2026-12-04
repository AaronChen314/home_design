"""Full-floor colored 2D layout SVG renderer for layout_2d.svg."""

from __future__ import annotations

import math
from html import escape
from pathlib import Path

from shapely.geometry import Polygon

from hd.dwg.cad_svg import rasterize_svg_to_png
from hd.schema import DiagnosticIssue
from hd.spatial.geom import door_swing_polygon, item_front_vector, wall_polygon, wall_unit_vectors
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


def render_layout_2d_svg(
    scene: ResolvedScene,
    issues: list[DiagnosticIssue],
    out_svg: Path,
) -> Path:
    """Render colored floorplan SVG distinguishing wall types, doors, furniture, and errors."""
    out_svg.parent.mkdir(parents=True, exist_ok=True)
    xs = [pt[0] for pt in scene.base_shell.outer_boundary]
    ys = [pt[1] for pt in scene.base_shell.outer_boundary]
    min_x, max_x = min(xs), max(xs)
    min_y, max_y = min(ys), max(ys)
    pad = 800.0
    vb_x, vb_y = min_x - pad, min_y - pad
    vb_w = max(1000.0, max_x - min_x + 2 * pad)
    vb_h = max(1000.0, max_y - min_y + 2 * pad + 600.0)

    def sy(y: float) -> float:
        return max_y - (y - min_y)

    error_ids: set[str] = set()
    for iss in issues:
        if iss.severity == "error":
            error_ids.update(iss.items)

    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{vb_x:.1f} {vb_y:.1f} {vb_w:.1f} {vb_h:.1f}" '
        f'width="1400" height="{max(800, int(1400 * vb_h / vb_w))}" style="background:#FFFFFF;font-family:sans-serif">'
    ]

    # Rooms
    for idx, room in enumerate(scene.rooms):
        fill = ROOM_FILLS[idx % len(ROOM_FILLS)]
        p_str = " ".join(f"{px:.1f},{sy(py):.1f}" for px, py in room.polygon)
        poly = Polygon(room.polygon)
        area_m2 = poly.area / 1_000_000.0
        c = poly.centroid
        parts.append(f'<polygon points="{p_str}" fill="{fill}" fill-opacity="0.7" stroke="#CBD5E1" stroke-width="15"/>')
        parts.append(
            f'<text x="{c.x:.1f}" y="{sy(c.y):.1f}" fill="#334155" font-size="190" font-weight="bold" text-anchor="middle">'
            f'{escape(room.name)} ({area_m2:.1f}m²)</text>'
        )

    # Demolished walls (red dashed)
    for wall in scene.demolished_walls:
        wpoly = wall_polygon(wall)
        pts = list(wpoly.exterior.coords)[:-1]
        p_str = " ".join(f"{px:.1f},{sy(py):.1f}" for px, py in pts)
        stroke = "#DC2626"
        parts.append(
            f'<polygon id="demo_{wall.id}" points="{p_str}" fill="#FEE2E2" fill-opacity="0.6" '
            f'stroke="{stroke}" stroke-width="30" stroke-dasharray="140,90"/>'
        )

    # Active walls
    new_wall_ids = {w.id for w in scene.variant.new_walls}
    for wall in scene.active_walls:
        wpoly = wall_polygon(wall)
        pts = list(wpoly.exterior.coords)[:-1]
        p_str = " ".join(f"{px:.1f},{sy(py):.1f}" for px, py in pts)
        if wall.load_bearing:
            fill, stroke = "#111827", "#000000"
        elif wall.id in new_wall_ids:
            fill, stroke = "#64748B", "#2563EB"
        else:
            fill, stroke = "#6B7280", "#374151"
        parts.append(f'<polygon id="wall_{wall.id}" points="{p_str}" fill="{fill}" stroke="{stroke}" stroke-width="15"/>')

    # Openings (windows + doors + swing arcs)
    wall_map = {w.id: w for w in scene.active_walls}
    for op in scene.active_openings:
        wall = wall_map.get(op.wall_id)
        if wall is None:
            continue
        _, ux, uy, _, _ = wall_unit_vectors(wall)
        sx1 = wall.start[0] + ux * op.offset_mm
        sy1 = wall.start[1] + uy * op.offset_mm
        sx2 = wall.start[0] + ux * (op.offset_mm + op.width_mm)
        sy2 = wall.start[1] + uy * (op.offset_mm + op.width_mm)
        if op.kind == "window":
            parts.append(
                f'<line id="{op.id}" x1="{sx1:.1f}" y1="{sy(sy1):.1f}" x2="{sx2:.1f}" y2="{sy(sy2):.1f}" '
                f'stroke="#38BDF8" stroke-width="90"/>'
            )
        else:
            parts.append(
                f'<line id="{op.id}_gap" x1="{sx1:.1f}" y1="{sy(sy1):.1f}" x2="{sx2:.1f}" y2="{sy(sy2):.1f}" '
                f'stroke="#FFFFFF" stroke-width="{wall.thickness_mm + 20:.1f}"/>'
            )
            swing_poly = door_swing_polygon(op, wall)
            if swing_poly is not None:
                pts = list(swing_poly.exterior.coords)[:-1]
                p_str = " ".join(f"{px:.1f},{sy(py):.1f}" for px, py in pts)
                stroke_col = "#DC2626" if op.id in error_ids else "#0D9488"
                parts.append(
                    f'<polygon id="swing_{op.id}" points="{p_str}" fill="#CCFBF1" fill-opacity="0.35" '
                    f'stroke="{stroke_col}" stroke-width="25" stroke-dasharray="80,60"/>'
                )

    # Fixed obstacles
    for obs in scene.base_shell.fixed_obstacles:
        ox = obs.center[0] - obs.width_mm / 2.0
        oy = sy(obs.center[1] + obs.depth_mm / 2.0)
        parts.append(
            f'<rect id="{obs.id}" x="{ox:.1f}" y="{oy:.1f}" width="{obs.width_mm:.1f}" height="{obs.depth_mm:.1f}" '
            f'fill="#475569" stroke="#0F172A" stroke-width="20"/>'
        )

    # Scene items with front direction arrow
    for item in scene.items:
        tf = item.computed_transform
        if tf is None:
            continue
        w, d, _ = item.size_mm
        is_err = item.id in error_ids
        fill = "#FECACA" if is_err else ("#FDE68A" if item.category in {"wardrobe", "cabinet"} else "#DBEAFE")
        stroke = "#DC2626" if is_err else "#1D4ED8"
        sw = 45 if is_err else 20

        # Transform around item center in SVG coords (note SVG Y is inverted, so CCW in CAD = CW in SVG -> -rot_deg)
        cx, cy = tf.x_mm, sy(tf.y_mm)
        parts.append(f'<g id="item_{item.id}" transform="translate({cx:.1f},{cy:.1f}) rotate({-tf.rot_deg:.2f})">')
        parts.append(
            f'<rect x="{-w/2:.1f}" y="{-d/2:.1f}" width="{w:.1f}" height="{d:.1f}" '
            f'fill="{fill}" fill-opacity="0.88" stroke="{stroke}" stroke-width="{sw}"/>'
        )
        # Front direction arrow pointing -Y in SVG (= +Y in CAD local coords)
        arr_y = -d / 2.0 + min(140.0, d * 0.25)
        parts.append(
            f'<polygon points="0,{-d/2 + 25:.1f} -70,{arr_y:.1f} 70,{arr_y:.1f}" fill="{stroke}"/>'
        )
        parts.append(
            f'<text x="0" y="20" fill="#0F172A" font-size="130" font-weight="bold" text-anchor="middle">'
            f'{escape(item.name)}</text>'
        )
        parts.append(
            f'<text x="0" y="160" fill="#475569" font-size="105" text-anchor="middle">'
            f'{round(w)}x{round(d)}</text>'
        )
        parts.append("</g>")

    # Status banner at bottom
    err_cnt = sum(1 for i in issues if i.severity == "error")
    status_txt = (
        f"Variant: {scene.variant.variant_id} | PASS (0 errors)"
        if err_cnt == 0
        else f"Variant: {scene.variant.variant_id} | FAIL ({err_cnt} errors)"
    )
    banner_col = "#15803D" if err_cnt == 0 else "#B91C1C"
    parts.append(
        f'<text x="{min_x:.1f}" y="{sy(min_y) + 450:.1f}" fill="{banner_col}" font-size="240" font-weight="bold">'
        f'{escape(status_txt)}</text>'
    )
    parts.append("</svg>")
    out_svg.write_text("\n".join(parts), encoding="utf-8")
    rasterize_svg_to_png(out_svg, width_px=2200)
    return out_svg
