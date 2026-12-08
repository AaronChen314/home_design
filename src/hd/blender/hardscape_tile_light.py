"""Parametric room downlight array and real tile layout/takeoff solver."""

from __future__ import annotations

import math

from shapely.affinity import rotate
from shapely.geometry import Point, Polygon, box

from hd.blender.build_floor import _extract_polygons, _split_hole_free
from hd.schema import RoomLightingSpec, RoomTileSpec


def _axis_positions(lo: float, hi: float, wall_off: float, spacing: float, fit: str) -> list[float]:
    start, end = lo + wall_off, hi - wall_off
    if end <= start + 10.0:
        return [round((lo + hi) / 2.0, 1)]
    span = end - start
    if fit == "even":
        count = max(2, int(round(span / spacing)) + 1)
        step = span / (count - 1)
        return [round(start + i * step, 1) for i in range(count)]
    count = max(1, int(math.floor(span / spacing)) + 1)
    used = (count - 1) * spacing
    base = lo + (hi - lo - used) / 2.0
    return [round(base + i * spacing, 1) for i in range(count)]


def compute_room_downlights(rpoly: Polygon, spec: RoomLightingSpec) -> list[list[float]]:
    """Generate parametric downlight/spot grid inside `rpoly` honoring spacing, wall offset, and fit."""
    minx, miny, maxx, maxy = rpoly.bounds
    xs = _axis_positions(minx, maxx, spec.wall_offset_mm, spec.spacing_x_mm, spec.fit)
    ys = _axis_positions(miny, maxy, spec.wall_offset_mm, spec.spacing_y_mm, spec.fit)
    safe = rpoly.buffer(-min(spec.wall_offset_mm * 0.35, 180.0), join_style=2)
    region = safe if not safe.is_empty else rpoly

    pts: list[list[float]] = []
    for y in ys:
        for x in xs:
            if region.contains(Point(x, y)):
                pts.append([x, y])
    if not pts:
        rp = rpoly.representative_point()
        pts.append([round(rp.x, 1), round(rp.y, 1)])
    return pts


def _rings(geom) -> list[list[list[float]]]:
    return [
        [[round(x, 1), round(y, 1)] for x, y in ring]
        for p in _extract_polygons(geom)
        if p.area > 400.0
        for ring in _split_hole_free(p)
    ]


def compute_room_tile_layout(inner_poly: Polygon, spec: RoomTileSpec) -> dict[str, object]:
    """Lay out real tiles (8 patterns + arbitrary angle) and count whole vs. cut pieces."""
    if inner_poly.is_empty:
        return {"tiles": [], "whole_tiles": 0, "cut_tiles": 0, "tile_area_m2": 0.0, "waste_ratio": 0.0}

    eff_angle = float(spec.angle_deg) + (45.0 if spec.pattern == "diag" else 0.0)
    origin_pt = inner_poly.centroid
    work = rotate(inner_poly, -eff_angle, origin=origin_pt, use_radians=False) if abs(eff_angle) > 1e-3 else inner_poly
    minx, miny, maxx, maxy = work.bounds

    tw, th, gap = float(spec.width_mm), float(spec.height_mm), float(spec.gap_mm)
    pitch_x, pitch_y = tw + gap, th + gap
    full_area = tw * th

    if spec.origin == "center":
        cx, cy = (minx + maxx) / 2.0, (miny + maxy) / 2.0
        x0 = cx - math.ceil((cx - minx) / pitch_x + 1) * pitch_x
        y0 = cy - math.ceil((cy - miny) / pitch_y + 1) * pitch_y
    else:
        x0, y0 = minx - pitch_x, miny - pitch_y

    nx = int(math.ceil((maxx - x0) / pitch_x)) + 2
    ny = int(math.ceil((maxy - y0) / pitch_y)) + 2
    if nx * ny > 4000:
        raise ValueError(f"Tile grid too dense ({nx}x{ny}={nx * ny} > 4000); verify RoomTileSpec dimensions")

    tiles: list[list[list[float]]] = []
    whole, cut = 0, 0
    for row in range(ny):
        gy = y0 + row * pitch_y
        if spec.pattern == "half":
            stagger = (pitch_x * 0.5) if (row % 2 == 1) else 0.0
        elif spec.pattern == "third":
            stagger = pitch_x * ((row % 3) / 3.0)
        elif spec.pattern == "random":
            stagger = pitch_x * (((row * 37) % 10) / 10.0)
        else:
            stagger = 0.0

        for col in range(nx):
            gx = x0 + col * pitch_x - stagger
            if spec.pattern in {"herring", "basket"} and ((row + col) % 2 == 1):
                raw_tile = box(gx, gy, gx + th, gy + tw)
            else:
                raw_tile = box(gx, gy, gx + tw, gy + th)
            clipped = raw_tile.intersection(work)
            if clipped.is_empty or clipped.area < 400.0:
                continue
            if clipped.area >= full_area * 0.95:
                whole += 1
            else:
                cut += 1
            final_geom = rotate(clipped, eff_angle, origin=origin_pt, use_radians=False) if abs(eff_angle) > 1e-3 else clipped
            tiles.extend(_rings(final_geom))

    net_area_m2 = round(inner_poly.area / 1_000_000.0, 2)
    gross_pieces = whole + cut * 0.65
    tile_area_m2 = round((gross_pieces * full_area) / 1_000_000.0, 2)
    waste_ratio = round(max(0.0, (tile_area_m2 / max(net_area_m2, 0.01)) - 1.0), 3)
    return {
        "tiles": tiles,
        "whole_tiles": whole,
        "cut_tiles": cut,
        "tile_area_m2": tile_area_m2,
        "waste_ratio": waste_ratio,
        "pattern": spec.pattern,
        "angle_deg": spec.angle_deg,
    }
