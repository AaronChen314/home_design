"""Headless Blender geometry QA gate: pure-interior bbox redline + coplanar Z-fighting detector.

Usage:
  blender -b <scene.blend> --python-exit-code 1 -P scripts/check_blend_geometry.py -- [--base base/base_shell.json] [--margin-m 0.35]
"""

from __future__ import annotations

import json
import math
import sys
from pathlib import Path

import bpy  # type: ignore[import-not-found]
from mathutils import Vector  # type: ignore[import-not-found]

DEFAULT_ARCH_PREFIXES = (
    "Wall_", "Ceiling_", "Floor_", "Counter", "Van", "Kit", "Cab_", "Din_",
    "Foyer_", "Bath_", "Study_", "TV_", "Stair_", "Beam_", "Door_", "Obs_Skirt",
)
SKIP_PREFIXES = ("_Tpl_", "GoboCanopy_", "WinPortal_")


def _parse_args(argv: list[str]) -> dict[str, object]:
    opts: dict[str, object] = {"base": None, "bounds": None, "margin_m": 0.35, "prefixes": DEFAULT_ARCH_PREFIXES}
    i = 0
    while i < len(argv):
        arg = argv[i]
        if arg == "--base" and i + 1 < len(argv):
            opts["base"] = Path(argv[i + 1])
            i += 2
        elif arg == "--bounds" and i + 1 < len(argv):
            opts["bounds"] = [float(x) for x in argv[i + 1].split(",")]
            i += 2
        elif arg == "--margin-m" and i + 1 < len(argv):
            opts["margin_m"] = float(argv[i + 1])
            i += 2
        elif arg == "--arch-prefixes" and i + 1 < len(argv):
            opts["prefixes"] = tuple(x.strip() for x in argv[i + 1].split(",") if x.strip())
            i += 2
        else:
            raise ValueError(f"Unknown or incomplete argument: {arg}")
    return opts


def _load_allowed_xy_m(opts: dict[str, object]) -> tuple[float, float, float, float] | None:
    if opts["bounds"] is not None:
        vals = list(opts["bounds"])  # type: ignore[arg-type]
        if len(vals) != 4:
            raise ValueError(f"--bounds requires X0,Y0,X1,Y1 in meters, got {vals}")
        return (vals[0], vals[1], vals[2], vals[3])
    base_p = opts["base"]
    if isinstance(base_p, Path):
        if not base_p.is_file():
            raise FileNotFoundError(f"base_shell.json not found: {base_p}")
        doc = json.loads(base_p.read_text(encoding="utf-8"))
        ob = doc.get("outer_boundary") or []
        if len(ob) >= 3:
            xs, ys = [float(p[0]) / 1000.0 for p in ob], [float(p[1]) / 1000.0 for p in ob]
            m = float(opts["margin_m"])  # type: ignore[arg-type]
            return (min(xs) - m, min(ys) - m, max(xs) + m, max(ys) + m)
    return None


def _tangent_basis(n: Vector) -> tuple[Vector, Vector]:
    ref = Vector((1.0, 0.0, 0.0)) if abs(n.x) < 0.85 else Vector((0.0, 1.0, 0.0))
    u = n.cross(ref).normalized()
    v = n.cross(u).normalized()
    return u, v


def _poly_area_2d(pts: list[tuple[float, float]]) -> float:
    if len(pts) < 3:
        return 0.0
    acc = 0.0
    for i in range(len(pts)):
        x0, y0 = pts[i]
        x1, y1 = pts[(i + 1) % len(pts)]
        acc += x0 * y1 - x1 * y0
    return abs(acc) * 0.5


def _clip_convex_2d(subject: list[tuple[float, float]], clipper: list[tuple[float, float]]) -> list[tuple[float, float]]:
    def _signed_area(p: list[tuple[float, float]]) -> float:
        return sum(p[i][0] * p[(i + 1) % len(p)][1] - p[(i + 1) % len(p)][0] * p[i][1] for i in range(len(p)))

    clip = list(reversed(clipper)) if _signed_area(clipper) < 0.0 else list(clipper)
    out = list(subject)
    for i in range(len(clip)):
        ax, ay = clip[i]
        bx, by = clip[(i + 1) % len(clip)]
        ex, ey = bx - ax, by - ay
        inp, out = out, []
        if not inp:
            break
        sx, sy = inp[-1]
        s_in = (ex * (sy - ay) - ey * (sx - ax)) >= -1e-7
        for px, py in inp:
            p_in = (ex * (py - ay) - ey * (px - ax)) >= -1e-7
            if p_in != s_in:
                dx, dy = px - sx, py - sy
                denom = ex * dy - ey * dx
                if abs(denom) > 1e-12:
                    t = (ex * (ay - sy) - ey * (ax - sx)) / denom
                    out.append((sx + t * dx, sy + t * dy))
            if p_in:
                out.append((px, py))
            sx, sy, s_in = px, py, p_in
    return out


def run_geometry_audit(opts: dict[str, object]) -> dict[str, object]:
    allowed_xy = _load_allowed_xy_m(opts)
    prefixes: tuple[str, ...] = opts["prefixes"]  # type: ignore[assignment]
    dg = bpy.context.evaluated_depsgraph_get()

    g_min = [1e9, 1e9, 1e9]
    g_max = [-1e9, -1e9, -1e9]
    outliers: list[dict[str, object]] = []
    buckets: dict[tuple[int, int, int, int], list[tuple[str, Vector, tuple[float, float, float, float], list[tuple[float, float]]]]] = {}
    mesh_count = 0

    for obj in bpy.data.objects:
        if obj.type != "MESH" or obj.hide_render or obj.name.startswith(SKIP_PREFIXES) or len(obj.data.vertices) == 0:
            continue
        mesh_count += 1
        mw = obj.matrix_world
        w_verts = [mw @ v.co for v in obj.data.vertices]
        ox0, ox1 = min(v.x for v in w_verts), max(v.x for v in w_verts)
        oy0, oy1 = min(v.y for v in w_verts), max(v.y for v in w_verts)
        oz0, oz1 = min(v.z for v in w_verts), max(v.z for v in w_verts)
        g_min = [min(g_min[0], ox0), min(g_min[1], oy0), min(g_min[2], oz0)]
        g_max = [max(g_max[0], ox1), max(g_max[1], oy1), max(g_max[2], oz1)]

        if allowed_xy is not None:
            ax0, ay0, ax1, ay1 = allowed_xy
            if ox0 < ax0 or oy0 < ay0 or ox1 > ax1 or oy1 > ay1:
                outliers.append({"object": obj.name, "xy_bbox_m": [round(ox0, 3), round(oy0, 3), round(ox1, 3), round(oy1, 3)]})

        if not obj.name.startswith(prefixes):
            continue
        ev_obj = obj.evaluated_get(dg)
        ev_mesh = ev_obj.to_mesh()
        ev_mesh.calc_loop_triangles()
        ev_verts = [mw @ v.co for v in ev_mesh.vertices]
        for tri in ev_mesh.loop_triangles:
            p0, p1, p2 = ev_verts[tri.vertices[0]], ev_verts[tri.vertices[1]], ev_verts[tri.vertices[2]]
            cross = (p1 - p0).cross(p2 - p0)
            area = cross.length * 0.5
            if area < 0.004:
                continue
            n = cross.normalized()
            d = n.dot(p0)
            u_ax, v_ax = _tangent_basis(n)
            uv = [(p0.dot(u_ax), p0.dot(v_ax)), (p1.dot(u_ax), p1.dot(v_ax)), (p2.dot(u_ax), p2.dot(v_ax))]
            bb2 = (min(q[0] for q in uv), min(q[1] for q in uv), max(q[0] for q in uv), max(q[1] for q in uv))
            key = (int(round(n.x * 50)), int(round(n.y * 50)), int(round(n.z * 50)), int(round(d / 0.0008)))
            buckets.setdefault(key, []).append((obj.name, n, d, bb2, uv))
        ev_obj.to_mesh_clear()

    pair_areas: dict[tuple[str, str], tuple[float, tuple[float, float, float], float]] = {}
    for entries in buckets.values():
        if len(entries) < 2:
            continue
        for i in range(len(entries)):
            nm_a, n_a, d_a, b_a, uv_a = entries[i]
            for j in range(i + 1, len(entries)):
                nm_b, n_b, d_b, b_b, uv_b = entries[j]
                if nm_a == nm_b or n_a.dot(n_b) < 0.998 or abs(d_a - d_b) > 0.0006:
                    continue
                if b_a[2] <= b_b[0] + 0.003 or b_b[2] <= b_a[0] + 0.003 or b_a[3] <= b_b[1] + 0.003 or b_b[3] <= b_a[1] + 0.003:
                    continue
                ov_area = _poly_area_2d(_clip_convex_2d(uv_a, uv_b))
                if ov_area >= 0.0005:
                    pk = (nm_a, nm_b) if nm_a < nm_b else (nm_b, nm_a)
                    prev = pair_areas.get(pk, (0.0, (0.0, 0.0, 0.0), 0.0))[0]
                    pair_areas[pk] = (prev + ov_area, (round(n_a.x, 3), round(n_a.y, 3), round(n_a.z, 3)), round(d_a, 4))

    conflicts = [
        {"pair": list(pk), "overlap_m2": round(val[0], 4), "normal": list(val[1])}
        for pk, val in sorted(pair_areas.items(), key=lambda kv: -kv[1][0])
        if val[0] >= 0.0015
    ]
    bbox_m = [round(g_min[0], 3), round(g_min[1], 3), round(g_min[2], 3), round(g_max[0], 3), round(g_max[1], 3), round(g_max[2], 3)] if mesh_count else []
    ok = len(outliers) == 0 and len(conflicts) == 0
    return {
        "ok": ok,
        "mesh_count": mesh_count,
        "scene_bbox_m": bbox_m,
        "exterior_outlier_count": len(outliers),
        "exterior_outliers": outliers[:6],
        "coplanar_conflict_count": len(conflicts),
        "coplanar_conflicts": conflicts[:6],
    }


if __name__ == "__main__":
    argv = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else []
    report = run_geometry_audit(_parse_args(argv))
    print(json.dumps(report, ensure_ascii=False, indent=2))
    if not report["ok"]:
        raise SystemExit(1)
