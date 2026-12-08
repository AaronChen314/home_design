"""Pure Shapely geometry helpers for walls, openings, rooms, and items."""

from __future__ import annotations

import math

from shapely.affinity import rotate, translate
from shapely.geometry import LineString, Point, Polygon, box

from hd.schema import Opening, SceneItem, Transform3D, Wall


def wall_unit_vectors(wall: Wall) -> tuple[float, float, float, float, float]:
    """Return (length, ux, uy, left_nx, left_ny) for a wall segment."""
    dx = wall.end[0] - wall.start[0]
    dy = wall.end[1] - wall.start[1]
    length = math.hypot(dx, dy)
    if length <= 1e-6:
        raise ValueError(f"Wall '{wall.id}' has zero length: start={wall.start}, end={wall.end}")
    ux, uy = dx / length, dy / length
    return length, ux, uy, -uy, ux


def _wall_normal_bounds(wall: Wall) -> tuple[float, float]:
    """Return (pos_left_offset, neg_right_offset) along left normal respecting Wall.flush."""
    t = wall.thickness_mm
    if wall.flush == "left":
        return (0.0, -t)
    if wall.flush == "right":
        return (t, 0.0)
    return (t / 2.0, -t / 2.0)


def wall_polygon(wall: Wall) -> Polygon:
    """Build rectangular (or custom polygon_mm) Shapely Polygon representing wall footprint."""
    if wall.polygon_mm and len(wall.polygon_mm) >= 3:
        return Polygon(wall.polygon_mm)
    length, ux, uy, nx, ny = wall_unit_vectors(wall)
    pos_n, neg_n = _wall_normal_bounds(wall)
    sx, sy = wall.start
    ex, ey = wall.end
    corners = [
        (sx + nx * pos_n, sy + ny * pos_n),
        (ex + nx * pos_n, ey + ny * pos_n),
        (ex + nx * neg_n, ey + ny * neg_n),
        (sx + nx * neg_n, sy + ny * neg_n),
    ]
    return Polygon(corners)


def item_polygon(item: SceneItem, transform: Transform3D | None = None) -> Polygon:
    """Build oriented Shapely Polygon (custom polygon_mm, circular buffer, or box) for a SceneItem."""
    if item.polygon_mm and len(item.polygon_mm) >= 3:
        base_poly = Polygon(item.polygon_mm)
        if transform is not None and item.computed_transform is not None:
            dx = transform.x_mm - item.computed_transform.x_mm
            dy = transform.y_mm - item.computed_transform.y_mm
            if abs(dx) > 1e-6 or abs(dy) > 1e-6:
                return translate(base_poly, xoff=dx, yoff=dy)
        return base_poly
    tf = transform or item.computed_transform
    if tf is None:
        raise ValueError(f"Item '{item.id}' has no computed_transform")
    if item.shape == "circle":
        return Point(tf.x_mm, tf.y_mm).buffer(item.size_mm[0] / 2.0, quad_segs=16)
    w, d, _ = item.size_mm
    rect = box(-w / 2.0, -d / 2.0, w / 2.0, d / 2.0)
    rotated = rotate(rect, tf.rot_deg, origin=(0.0, 0.0), use_radians=False)
    return translate(rotated, xoff=tf.x_mm, yoff=tf.y_mm)


def item_front_vector(rot_deg: float) -> tuple[float, float]:
    """Return unit vector of item's front (+Y in local coords) after CCW rotation."""
    rad = math.radians(rot_deg)
    return (-math.sin(rad), math.cos(rad))


def item_front_zone(item: SceneItem, clearance_mm: float) -> Polygon:
    """Build front clearance zone polygon extending `clearance_mm` from item front."""
    tf = item.computed_transform
    if tf is None:
        raise ValueError(f"Item '{item.id}' has no computed_transform")
    w, d, _ = item.size_mm
    rect = box(-w / 2.0, d / 2.0, w / 2.0, d / 2.0 + clearance_mm)
    rotated = rotate(rect, tf.rot_deg, origin=(0.0, 0.0), use_radians=False)
    return translate(rotated, xoff=tf.x_mm, yoff=tf.y_mm)


def door_swing_polygon(opening: Opening, wall: Wall, steps: int = 16) -> Polygon | None:
    """Build 90-degree door swing sector Polygon, or None if opening has no swing."""
    if opening.kind != "door" or opening.swing == "none":
        return None
    length, ux, uy, lnx, lny = wall_unit_vectors(wall)
    if opening.offset_mm + opening.width_mm > length + 1.0:
        raise ValueError(
            f"Opening '{opening.id}' exceeds length of wall '{wall.id}' "
            f"({opening.offset_mm + opening.width_mm:.1f} > {length:.1f})"
        )
    is_in = opening.swing.startswith("in_")
    is_left_hinge = opening.swing.endswith("_left")
    nx, ny = (lnx, lny) if is_in else (-lnx, -lny)
    pos_n, neg_n = _wall_normal_bounds(wall)
    face_off = pos_n if is_in else (-neg_n)

    # Hinge lies on the swing-side face of the wall
    hinge_s = opening.offset_mm if is_left_hinge else (opening.offset_mm + opening.width_mm)
    leaf_dir_s = 1.0 if is_left_hinge else -1.0
    hx = wall.start[0] + ux * hinge_s + nx * face_off
    hy = wall.start[1] + uy * hinge_s + ny * face_off

    ang_closed = math.atan2(leaf_dir_s * uy, leaf_dir_s * ux)
    ang_open = math.atan2(ny, nx)
    # Shortest 90-degree sweep from closed to open
    delta = (ang_open - ang_closed + math.pi) % (2.0 * math.pi) - math.pi
    pts = [(hx, hy)]
    for i in range(steps + 1):
        ang = ang_closed + delta * (i / steps)
        pts.append((hx + opening.width_mm * math.cos(ang), hy + opening.width_mm * math.sin(ang)))
    return Polygon(pts)


def inward_wall_normal(wall: Wall, room_poly: Polygon) -> tuple[float, float]:
    """Return unit normal of `wall` pointing into `room_poly`."""
    length, ux, uy, lnx, lny = wall_unit_vectors(wall)
    mx = (wall.start[0] + wall.end[0]) / 2.0
    my = (wall.start[1] + wall.end[1]) / 2.0
    probe = wall.thickness_mm / 2.0 + 50.0
    p_left = Point(mx + lnx * probe, my + lny * probe)
    p_right = Point(mx - lnx * probe, my - lny * probe)
    if room_poly.contains(p_left) and not room_poly.contains(p_right):
        return (lnx, lny)
    if room_poly.contains(p_right) and not room_poly.contains(p_left):
        return (-lnx, -lny)
    centroid = room_poly.centroid
    if p_left.distance(centroid) <= p_right.distance(centroid):
        return (lnx, lny)
    return (-lnx, -lny)


def line_intersection_2d(
    p1: tuple[float, float],
    d1: tuple[float, float],
    p2: tuple[float, float],
    d2: tuple[float, float],
) -> tuple[float, float] | None:
    """Intersect two infinite 2D lines P1 + t*D1 and P2 + s*D2."""
    det = d1[0] * (-d2[1]) - d1[1] * (-d2[0])
    if abs(det) < 1e-6:
        return None
    rhs_x = p2[0] - p1[0]
    rhs_y = p2[1] - p1[1]
    t = (rhs_x * (-d2[1]) - rhs_y * (-d2[0])) / det
    return (p1[0] + t * d1[0], p1[1] + t * d1[1])


def wall_centerline(wall: Wall) -> LineString:
    """Return Shapely LineString for wall centerline."""
    return LineString([wall.start, wall.end])
