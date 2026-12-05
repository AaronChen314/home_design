"""Architectural elevation marker map generator (`W01..Wn`, `SD01`, ceiling/sill/head heights)."""

from __future__ import annotations

from html import escape
from pathlib import Path

from shapely.geometry import LineString, Polygon

from hd.dwg.cad_svg import rasterize_svg_to_png
from hd.schema import BaseShell, Opening, Wall
from hd.spatial.geom import wall_polygon, wall_unit_vectors


def _cluster_openings(base: BaseShell, wall_map: dict[str, Wall]) -> list[dict[str, object]]:
    buckets: dict[tuple[str, int, int], list[tuple[Opening, LineString]]] = {}
    for op in base.openings:
        w = wall_map.get(op.wall_id)
        if w is None:
            continue
        is_main_door = op.kind == "door" and op.sill_mm == 0.0 and op.width_mm >= 1100.0
        if op.kind not in {"window", "sliding_door"} and not is_main_door:
            continue
        _, ux, uy, _, _ = wall_unit_vectors(w)
        p1 = (w.start[0] + ux * op.offset_mm, w.start[1] + uy * op.offset_mm)
        p2 = (w.start[0] + ux * (op.offset_mm + op.width_mm), w.start[1] + uy * (op.offset_mm + op.width_mm))
        buckets.setdefault((op.kind, round(op.sill_mm), round(op.height_mm)), []).append((op, LineString([p1, p2])))

    raw_groups: list[dict[str, object]] = []
    for (kind, sill, height), items in buckets.items():
        used = [False] * len(items)
        bufs = [ls.buffer(40.0) for _, ls in items]
        for i in range(len(items)):
            if used[i]:
                continue
            used[i] = True
            queue, comp = [i], [items[i]]
            while queue:
                cur = queue.pop(0)
                for j in range(len(items)):
                    if not used[j] and bufs[cur].intersects(bufs[j]):
                        used[j] = True
                        queue.append(j)
                        comp.append(items[j])
            rep = max((ls for _, ls in comp), key=lambda g: g.length).interpolate(0.5, normalized=True)
            raw_groups.append({
                "kind": kind,
                "sill_mm": sill,
                "height_mm": height,
                "top_mm": sill + height,
                "width_mm": round(sum(o.width_mm for o, _ in comp)),
                "mid_xy": [round(rep.x, 1), round(rep.y, 1)],
                "lines": [[list(ls.coords[0]), list(ls.coords[-1])] for _, ls in comp],
            })

    counters = {"window": 0, "sliding_door": 0, "door": 0}
    prefixes = {"window": "W", "sliding_door": "SD", "door": "D"}
    raw_groups.sort(key=lambda g: ({"window": 0, "sliding_door": 1, "door": 2}[str(g["kind"])], -g["mid_xy"][1], g["mid_xy"][0]))  # type: ignore[index]
    for g in raw_groups:
        k = str(g["kind"])
        counters[k] += 1
        g["id"] = f"{prefixes[k]}{counters[k]:02d}"
    return raw_groups


def _spread_pills(items: list[tuple[float, float, dict[str, object]]], is_horiz: bool, min_gap: float = 420.0) -> list[tuple[float, float, dict[str, object]]]:
    items.sort(key=lambda it: it[0] if is_horiz else it[1])
    out: list[tuple[float, float, dict[str, object]]] = []
    for px, py, g in items:
        if out:
            prev_x, prev_y, _ = out[-1]
            if is_horiz and px - prev_x < min_gap:
                px = prev_x + min_gap
            elif not is_horiz and py - prev_y < min_gap:
                py = prev_y + min_gap
        out.append((px, py, g))
    return out


def render_elevation_map(base_path: Path, out_dir: Path) -> dict[str, object]:
    """Generate architectural window/door elevation marker SVG/PNG (`W01..Wn`, ceiling height)."""
    if not base_path.exists():
        raise FileNotFoundError(f"BaseShell file not found: {base_path}")
    out_dir.mkdir(parents=True, exist_ok=True)
    base = BaseShell.model_validate_json(base_path.read_text(encoding="utf-8"))
    groups = _cluster_openings(base, {w.id: w for w in base.walls})

    xs = [p[0] for p in base.outer_boundary]
    ys = [p[1] for p in base.outer_boundary]
    min_x, max_x, min_y, max_y = min(xs), max(xs), min(ys), max(ys)
    pad_x, pad_top, pad_bot = 2600.0, 1200.0, max(1200.0, 500.0 + 210.0 * max(1, len(groups)))
    vb_x, vb_y = min_x - pad_x, min_y - pad_bot
    vb_w, vb_h = max(2000.0, max_x - min_x + 2 * pad_x), max(2000.0, max_y - min_y + pad_top + pad_bot)
    sy = lambda y: max_y - (y - min_y)  # noqa: E731

    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{vb_x:.1f} {min_y - pad_top:.1f} {vb_w:.1f} {vb_h:.1f}" width="1400" height="{max(800, int(1400 * vb_h / vb_w))}" font-family="PingFang SC,sans-serif">',
        f'<rect x="{vb_x:.1f}" y="{min_y - pad_top:.1f}" width="{vb_w:.1f}" height="{vb_h:.1f}" fill="#FFFFFF"/>',
        f'<text x="{min_x:.1f}" y="{sy(max_y) - 700:.1f}" fill="#0F172A" font-size="260" font-weight="bold">{escape(base.project_name)} | 层高 Ceiling = {round(base.ceiling_height_mm)} mm</text>',
    ]
    for r in base.rooms:
        parts.append(f'<polygon points="{" ".join(f"{px:.1f},{sy(py):.1f}" for px, py in r.polygon)}" fill="#F8FAFC" stroke="#CBD5E1" stroke-width="14"/>')
    for w in base.walls:
        pts = list(wall_polygon(w).exterior.coords)[:-1]
        parts.append(f'<polygon points="{" ".join(f"{px:.1f},{sy(py):.1f}" for px, py in pts)}" fill="#334155" stroke="#0F172A" stroke-width="10"/>')

    for g in groups:
        col = "#0284C7" if g["kind"] == "window" else "#D97706"
        for p1, p2 in g["lines"]:  # type: ignore[attr-defined]
            parts.append(f'<line x1="{p1[0]:.1f}" y1="{sy(p1[1]):.1f}" x2="{p2[0]:.1f}" y2="{sy(p2[1]):.1f}" stroke="{col}" stroke-width="95" stroke-linecap="round"/>')

    cx_m, cy_m = (min_x + max_x) / 2.0, (min_y + max_y) / 2.0
    zones: dict[str, list[tuple[float, float, dict[str, object]]]] = {"N": [], "S": [], "E": [], "W": []}
    for g in groups:
        mx, my = g["mid_xy"]  # type: ignore[misc]
        dx, dy = (mx - cx_m) / max(1.0, max_x - min_x), (my - cy_m) / max(1.0, max_y - min_y)
        if abs(dy) >= abs(dx):
            zones["N" if dy >= 0 else "S"].append((mx, max_y + 420.0 if dy >= 0 else min_y - 420.0, g))
        else:
            zones["E" if dx >= 0 else "W"].append((max_x + 1300.0 if dx >= 0 else min_x - 1300.0, my, g))

    placed = _spread_pills(zones["N"], True, 2450.0) + _spread_pills(zones["S"], True, 2450.0) + _spread_pills(zones["E"], False, 420.0) + _spread_pills(zones["W"], False, 420.0)
    for px, py, g in placed:
        mx, my = g["mid_xy"]  # type: ignore[misc]
        col = "#0284C7" if g["kind"] == "window" else "#D97706"
        lbl = f"{g['id']}: 离地 {g['sill_mm']} / 窗高 {g['height_mm']} / 顶 +{g['top_mm']}mm"
        parts.append(f'<line x1="{mx:.1f}" y1="{sy(my):.1f}" x2="{px:.1f}" y2="{sy(py):.1f}" stroke="{col}" stroke-width="14" stroke-dasharray="45,35"/>')
        parts.append(f'<rect x="{px - 1120:.1f}" y="{sy(py) - 110:.1f}" width="2240" height="220" rx="50" fill="#FFFFFF" stroke="{col}" stroke-width="18"/>')
        parts.append(f'<text x="{px:.1f}" y="{sy(py) + 38:.1f}" fill="#0F172A" font-size="105" font-weight="bold" text-anchor="middle">{escape(lbl)}</text>')

    ty = sy(min_y) + 650.0
    for idx, g in enumerate(groups):
        row = f"{g['id']} | {g['kind']} | 宽 {g['width_mm']}mm | 离地 {g['sill_mm']}mm | 高 {g['height_mm']}mm | 顶 +{g['top_mm']}mm"
        parts.append(f'<text x="{min_x:.1f}" y="{ty + idx * 190:.1f}" fill="#1E293B" font-size="135">{escape(row)}</text>')
    parts.append("</svg>")

    svg_path = out_dir / "elevation_markers.svg"
    svg_path.write_text("\n".join(parts), encoding="utf-8")
    png_path = rasterize_svg_to_png(svg_path, width_px=2200)
    return {
        "ok": True,
        "ceiling_height_mm": round(base.ceiling_height_mm),
        "window_group_count": len(groups),
        "window_groups": [{"id": g["id"], "kind": g["kind"], "width_mm": g["width_mm"], "sill_mm": g["sill_mm"], "height_mm": g["height_mm"], "top_mm": g["top_mm"]} for g in groups],
        "svg_path": str(svg_path),
        "png_path": str(png_path) if png_path else None,
    }
