"""Deterministic spatial placement math helpers for walls, openings, corners, and items."""

from __future__ import annotations

import math

from shapely.geometry import Polygon

from hd.schema import Opening, SceneItem, Transform3D, Wall
from hd.spatial.geom import (
    inward_wall_normal,
    item_front_vector,
    line_intersection_2d,
    wall_unit_vectors,
)

ITEM_RELATIVE_MODES = {"in_front_of", "beside_left", "beside_right", "behind", "on_top_of"}


def wall_rot_deg(nx: float, ny: float) -> float:
    return round(math.degrees(math.atan2(-nx, ny)) % 360.0, 3)


def solve_against_wall(
    item: SceneItem,
    wall: Wall,
    room_poly: Polygon,
    *,
    force_center: bool = False,
) -> Transform3D:
    length, ux, uy, _, _ = wall_unit_vectors(wall)
    nx, ny = inward_wall_normal(wall, room_poly)
    w, d, _ = item.size_mm
    p = item.placement
    if force_center or p.align == "center":
        s = length / 2.0 + p.offset_mm
    elif p.align == "start":
        s = w / 2.0 + p.offset_mm
    else:
        s = length - w / 2.0 - p.offset_mm

    dist = wall.thickness_mm / 2.0 + d / 2.0 + p.gap_mm
    x = wall.start[0] + ux * s + nx * dist
    y = wall.start[1] + uy * s + ny * dist
    return Transform3D(x_mm=round(x, 2), y_mm=round(y, 2), z_mm=0.0, rot_deg=wall_rot_deg(nx, ny))


def solve_in_opening(
    item: SceneItem,
    opening: Opening,
    wall: Wall,
    room_poly: Polygon,
) -> Transform3D:
    """Place an item (e.g. recessed curtain or sill cushion) inside a wall opening's niche."""
    _, ux, uy, _, _ = wall_unit_vectors(wall)
    nx, ny = inward_wall_normal(wall, room_poly)
    w, d, _ = item.size_mm
    p = item.placement
    if p.align == "start":
        s = opening.offset_mm + w / 2.0 + p.offset_mm
    elif p.align == "end":
        s = opening.offset_mm + opening.width_mm - w / 2.0 - p.offset_mm
    else:
        s = opening.offset_mm + opening.width_mm / 2.0 + p.offset_mm

    n_off = max(0.0, wall.thickness_mm / 2.0 - d / 2.0 - 20.0) - p.gap_mm
    x = wall.start[0] + ux * s + nx * n_off
    y = wall.start[1] + uy * s + ny * n_off
    z = opening.sill_mm + 2.0 if opening.sill_mm > 0.0 else 0.0
    rot_deg = round((wall_rot_deg(nx, ny) + p.rot_deg) % 360.0, 3)
    return Transform3D(x_mm=round(x, 2), y_mm=round(y, 2), z_mm=round(z, 2), rot_deg=rot_deg)


def solve_corner(
    item: SceneItem,
    w1: Wall,
    w2: Wall,
    room_poly: Polygon,
) -> Transform3D:
    _, u1x, u1y, _, _ = wall_unit_vectors(w1)
    _, u2x, u2y, _, _ = wall_unit_vectors(w2)
    n1x, n1y = inward_wall_normal(w1, room_poly)
    n2x, n2y = inward_wall_normal(w2, room_poly)
    w, d, _ = item.size_mm
    p = item.placement

    off1 = w1.thickness_mm / 2.0 + d / 2.0 + p.gap_mm
    off2 = w2.thickness_mm / 2.0 + w / 2.0 + p.offset_mm
    p1 = (w1.start[0] + n1x * off1, w1.start[1] + n1y * off1)
    p2 = (w2.start[0] + n2x * off2, w2.start[1] + n2y * off2)
    pt = line_intersection_2d(p1, (u1x, u1y), p2, (u2x, u2y))
    if pt is None:
        raise ValueError(
            f"Item '{item.id}' corner placement failed: walls '{w1.id}' and '{w2.id}' are parallel"
        )
    return Transform3D(x_mm=round(pt[0], 2), y_mm=round(pt[1], 2), z_mm=0.0, rot_deg=wall_rot_deg(n1x, n1y))


def solve_relative_to_item(item: SceneItem, target: SceneItem) -> Transform3D:
    ttf = target.computed_transform
    assert ttf is not None
    fx, fy = item_front_vector(ttf.rot_deg)
    rx, ry = (fy, -fx)
    lx, ly = (-fy, fx)
    bx, by = (-fx, -fy)
    tw, td, th = target.size_mm
    iw, id_, _ = item.size_mm
    p = item.placement
    z_mm = 0.0

    if p.mode == "on_top_of":
        x = ttf.x_mm + rx * p.offset_mm + fx * p.gap_mm
        y = ttf.y_mm + ry * p.offset_mm + fy * p.gap_mm
        surface_h = min(th * 0.56, 565.0) if (target.category == "bed" and target.symbol != "tatami") else th
        z_mm = round(ttf.z_mm + surface_h, 2)
    elif p.mode == "in_front_of":
        dist = td / 2.0 + id_ / 2.0 + p.gap_mm
        x, y = ttf.x_mm + fx * dist + rx * p.offset_mm, ttf.y_mm + fy * dist + ry * p.offset_mm
    elif p.mode == "behind":
        dist = td / 2.0 + id_ / 2.0 + p.gap_mm
        x, y = ttf.x_mm + bx * dist + rx * p.offset_mm, ttf.y_mm + by * dist + ry * p.offset_mm
    elif p.mode == "beside_right":
        dist_lr, back_align = tw / 2.0 + iw / 2.0 + p.gap_mm, (id_ - td) / 2.0 + p.offset_mm
        x, y = ttf.x_mm + rx * dist_lr + fx * back_align, ttf.y_mm + ry * dist_lr + fy * back_align
    elif p.mode == "beside_left":
        dist_lr, back_align = tw / 2.0 + iw / 2.0 + p.gap_mm, (id_ - td) / 2.0 + p.offset_mm
        x, y = ttf.x_mm + lx * dist_lr + fx * back_align, ttf.y_mm + ly * dist_lr + fy * back_align
    else:
        raise ValueError(f"Unsupported item-relative placement mode '{p.mode}' on item '{item.id}'")

    return Transform3D(
        x_mm=round(x, 2),
        y_mm=round(y, 2),
        z_mm=z_mm,
        rot_deg=round((ttf.rot_deg + p.rot_deg) % 360.0, 3),
    )
