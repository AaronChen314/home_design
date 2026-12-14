"""Headless Blender full-floor build launcher (`.venv` side -> pure `bpy_runner.py`)."""

from __future__ import annotations

import json
import math
import subprocess
from pathlib import Path

from shapely import snap
from shapely.geometry import LineString, MultiLineString, Polygon
from shapely.ops import clip_by_rect, linemerge, unary_union

from hd.assets.normalizer import find_blender_binary
from hd.spatial.geom import wall_polygon, wall_unit_vectors
from hd.spatial.solver import ResolvedScene, load_scene, solve_scene

BPY_RUNNER_PATH = Path(__file__).resolve().parent / "bpy_runner.py"


def _extract_polygons(geom) -> list[Polygon]:
    if geom.is_empty:
        return []
    if geom.geom_type == "Polygon":
        return [geom]
    if hasattr(geom, "geoms"):
        out: list[Polygon] = []
        for g in geom.geoms:
            out.extend(_extract_polygons(g))
        return out
    return []


def _split_hole_free(poly: Polygon, depth: int = 0) -> list[list[tuple[float, float]]]:
    """Recursively clip polygon along interior holes until every piece has zero interiors."""
    if not poly.interiors or depth >= 8:
        coords = list(poly.exterior.coords)[:-1]
        return [coords] if len(coords) >= 3 else []
    minx, miny, maxx, maxy = poly.bounds
    hole_c = Polygon(poly.interiors[0]).centroid
    if (maxx - minx) >= (maxy - miny):
        halves = [
            clip_by_rect(poly, minx - 10.0, miny - 10.0, hole_c.x, maxy + 10.0),
            clip_by_rect(poly, hole_c.x, miny - 10.0, maxx + 10.0, maxy + 10.0),
        ]
    else:
        halves = [
            clip_by_rect(poly, minx - 10.0, miny - 10.0, maxx + 10.0, hole_c.y),
            clip_by_rect(poly, minx - 10.0, hole_c.y, maxx + 10.0, maxy + 10.0),
        ]
    out: list[list[tuple[float, float]]] = []
    for half in halves:
        for p in _extract_polygons(half):
            if p.area > 1.0:
                out.extend(_split_hole_free(p, depth + 1))
    return out


def _slice_poly_to_shells(poly: Polygon, z_min_mm: float, height_mm: float, strip_mm: float) -> list[dict[str, object]]:
    """Slice a polygon along X strips and split holes so every piece is a simple exterior ring."""
    if poly.area <= 1.0 or height_mm <= 0.5:
        return []
    out: list[dict[str, object]] = []
    minx, miny, maxx, maxy = poly.bounds
    n_strips = max(1, int(math.ceil((maxx - minx) / strip_mm)))
    for idx in range(n_strips):
        x0 = minx + idx * strip_mm - (10.0 if idx == 0 else 0.0)
        x1 = minx + (idx + 1) * strip_mm + (10.0 if idx == n_strips - 1 else 0.0)
        clipped = clip_by_rect(poly, x0, miny - 10.0, x1, maxy + 10.0)
        for piece in _extract_polygons(clipped):
            if piece.area <= 1.0:
                continue
            for ring in _split_hole_free(piece):
                out.append(
                    {
                        "z_min_mm": round(z_min_mm, 1),
                        "height_mm": round(height_mm, 1),
                        "outer": [[round(px, 2), round(py, 2)] for px, py in ring],
                    }
                )
    return out


def _merge_centerlines(segs: list[LineString]) -> list[LineString]:
    if len(segs) <= 1:
        return segs
    ml = MultiLineString(segs)
    snapped = snap(ml, ml, 2.0)
    merged = snapped if snapped.geom_type == "LineString" else linemerge(snapped)
    if merged.geom_type == "LineString":
        return [merged]
    return [g for g in merged.geoms if g.geom_type == "LineString"]


def _collect_opening_cuts_and_glass(
    scene: ResolvedScene,
    strip_mm: float = 1500.0,
) -> tuple[list[tuple[float, float, Polygon]], list[dict[str, object]]]:
    """Build 2D mitered opening cut polygons with Z intervals plus continuous window glass shells."""
    wall_map = {w.id: w for w in scene.active_walls}
    glazed_groups: dict[tuple[float, float, float], list[LineString]] = {}
    cuts: list[tuple[float, float, Polygon]] = []

    for op in scene.active_openings:
        wall = wall_map.get(op.wall_id)
        if wall is None:
            continue
        _, ux, uy, _, _ = wall_unit_vectors(wall)
        p1 = (wall.start[0] + ux * op.offset_mm, wall.start[1] + uy * op.offset_mm)
        p2 = (wall.start[0] + ux * (op.offset_mm + op.width_mm), wall.start[1] + uy * (op.offset_mm + op.width_mm))
        seg = LineString([p1, p2])
        if op.kind in {"window", "sliding_door"}:
            key = (round(wall.thickness_mm, 1), round(op.sill_mm, 1), round(op.height_mm, 1))
            glazed_groups.setdefault(key, []).append(seg)
        else:
            cut_poly = seg.buffer(wall.thickness_mm / 2.0 + 15.0, cap_style=2, join_style=2, mitre_limit=3.5)
            for poly in _extract_polygons(cut_poly):
                cuts.append((round(op.sill_mm, 1), round(op.sill_mm + op.height_mm, 1), poly))

    glass_shells: list[dict[str, object]] = []
    for (t_mm, sill_mm, h_mm), segs in sorted(glazed_groups.items()):
        lines = _merge_centerlines(segs)
        if not lines:
            continue
        cut_u = unary_union([g.buffer(t_mm / 2.0 + 15.0, cap_style=2, join_style=2, mitre_limit=3.5) for g in lines])
        for poly in _extract_polygons(cut_u):
            cuts.append((sill_mm, round(sill_mm + h_mm, 1), poly))
        glass_u = unary_union([g.buffer(12.0, cap_style=2, join_style=2, mitre_limit=3.5) for g in lines])
        for poly in _extract_polygons(glass_u):
            glass_shells.extend(_slice_poly_to_shells(poly, sill_mm, h_mm, strip_mm))

    return cuts, glass_shells


def _is_exterior_wall(wall, outer_ring) -> bool:
    if outer_ring is None:
        return bool(wall.load_bearing)
    return float(wall_polygon(wall).centroid.distance(outer_ring)) <= float(wall.thickness_mm) + 160.0


def build_fused_wall_data(
    scene: ResolvedScene,
    strip_mm: float = 1500.0,
) -> tuple[list[dict[str, object]], list[dict[str, object]]]:
    """Compute 2.5D Z-band hole-free wall shells partitioned per `wall_id` and continuous glass shells."""
    if not scene.active_walls:
        return [], []
    cuts, glass_shells = _collect_opening_cuts_and_glass(scene, strip_mm=strip_mm)
    z_breaks = sorted(
        {
            0.0,
            *(round(w.height_mm, 1) for w in scene.active_walls),
            *(round(z, 1) for z0, z1, _ in cuts for z in (z0, z1)),
        }
    )
    ob = scene.base_shell.outer_boundary
    outer_ring = Polygon(ob).exterior if len(ob) >= 3 else None
    wall_entries = sorted(
        [
            (w.id, _is_exterior_wall(w, outer_ring), round(w.height_mm, 1), wall_polygon(w))
            for w in scene.active_walls
        ],
        key=lambda t: (0 if t[1] else 1, t[0]),
    )
    shells: list[dict[str, object]] = []
    for za, zb in zip(z_breaks, z_breaks[1:]):
        if zb - za <= 0.5:
            continue
        band_walls = [(wid, is_ext, wp) for wid, is_ext, h_mm, wp in wall_entries if h_mm > za + 0.5]
        if not band_walls:
            continue
        fused = unary_union([wp.buffer(2.0, join_style=2) for _, _, wp in band_walls]).buffer(-2.0, join_style=2)
        band_cuts = [cp for z0, z1, cp in cuts if z0 <= za + 0.5 and z1 >= zb - 0.5]
        if band_cuts:
            fused = fused.difference(unary_union(band_cuts))
        rem = fused
        for wid, is_ext, wp in band_walls:
            if rem.is_empty or rem.area <= 1.0:
                break
            terr = wp.buffer(8.0, join_style=2)
            piece = rem.intersection(terr)
            rem = rem.difference(terr)
            for poly in _extract_polygons(piece):
                for sh in _slice_poly_to_shells(poly, za, zb - za, strip_mm):
                    sh["wall_id"], sh["is_exterior"] = wid, is_ext
                    shells.append(sh)
        for poly in _extract_polygons(rem):
            if poly.area > 1.0:
                wid0, ext0, _ = min(band_walls, key=lambda t: poly.distance(t[2]))
                for sh in _slice_poly_to_shells(poly, za, zb - za, strip_mm):
                    sh["wall_id"], sh["is_exterior"] = wid0, ext0
                    shells.append(sh)
    return shells, glass_shells


def build_fused_wall_shells(scene: ResolvedScene, strip_mm: float = 1500.0) -> list[dict[str, object]]:
    """Fuse walls across Z-bands with Shapely opening cuts and return hole-free simple polygons."""
    shells, _ = build_fused_wall_data(scene, strip_mm=strip_mm)
    return shells


def _attach_asset_paths(payload: dict[str, object], state_path: Path) -> int:
    """Resolve `asset_glb_path` on items whose `asset_id` exists in variant or project `assets/`."""
    st_dir = state_path.resolve().parent
    search_roots = [st_dir / "assets", st_dir.parent.parent / "assets", Path.cwd() / "assets"]
    matched = 0
    for it in payload.get("items", []):  # type: ignore[attr-defined]
        aid = str(it.get("asset_id") or "").strip()
        if not aid:
            continue
        for root in search_roots:
            cand = root / aid / f"{aid}_norm.glb"
            if cand.exists():
                it["asset_glb_path"] = str(cand.resolve())
                matched += 1
                break
    return matched


def build_floor_via_blender(
    state_path: Path,
    out_blend: Path,
    *,
    script_only: bool = False,
) -> dict[str, object]:
    """Resolve scene JSON, pre-fuse wall/glass shells in `.venv`, and invoke `bpy_runner.py build`."""
    scene = solve_scene(load_scene(state_path))
    out_blend.parent.mkdir(parents=True, exist_ok=True)
    resolved_json = out_blend.with_suffix(".resolved.json")
    payload = scene.model_dump(mode="json")
    wall_shells, glass_shells = build_fused_wall_data(scene)
    payload["fused_wall_shells"] = wall_shells
    payload["window_glass_shells"] = glass_shells
    from hd.blender.hardscape_prep import build_hardscape_data
    from hd.blender.palettes import resolve_palette_spec

    payload["hardscape"] = build_hardscape_data(scene)
    payload["palette_spec"] = resolve_palette_spec(scene.variant.style, state_path)
    asset_mesh_count = _attach_asset_paths(payload, state_path)
    resolved_json.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")

    blender_bin = find_blender_binary()
    if script_only or blender_bin is None:
        return {
            "ok": True,
            "blender_executed": False,
            "blender_binary": blender_bin,
            "resolved_scene_json": str(resolved_json),
            "target_blend": str(out_blend),
            "command": f"blender -b -P {BPY_RUNNER_PATH} -- build {resolved_json} {out_blend}",
        }

    log_dir = state_path.parent / ".hd_logs"
    log_dir.mkdir(parents=True, exist_ok=True)
    proc = subprocess.run(
        [blender_bin, "-b", "--python-exit-code", "1", "-P", str(BPY_RUNNER_PATH), "--", "build", str(resolved_json), str(out_blend)],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    (log_dir / "blender_build.log").write_text(
        f"rc={proc.returncode}\nSTDOUT:\n{proc.stdout}\nSTDERR:\n{proc.stderr}\n",
        encoding="utf-8",
    )
    if proc.returncode != 0:
        raise RuntimeError(f"Blender build failed (rc={proc.returncode}); see {log_dir / 'blender_build.log'}")
    return {
        "ok": True,
        "blender_executed": True,
        "resolved_scene_json": str(resolved_json),
        "blend_path": str(out_blend),
        "wall_count": len(scene.active_walls),
        "wall_shell_pieces": len(payload["fused_wall_shells"]),
        "item_count": len(scene.items),
        "asset_mesh_count": asset_mesh_count,
    }
