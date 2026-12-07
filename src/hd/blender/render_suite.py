"""Zero-script automated multi-room Clay & Cycles PBR render-suite launcher."""

from __future__ import annotations

import html
import json
import subprocess
from pathlib import Path

from shapely.geometry import Point, Polygon
from shapely.ops import unary_union

from hd.assets.normalizer import find_blender_binary
from hd.blender.auto_render import compute_camera_pose
from hd.blender.build_floor import build_floor_via_blender
from hd.blender.hardscape_prep import build_hardscape_data
from hd.blender.palettes import resolve_palette_spec
from hd.spatial.geom import wall_unit_vectors
from hd.spatial.solver import ResolvedScene, load_scene, solve_scene

BPY_SUITE_RENDER_PATH = Path(__file__).resolve().parent / "bpy_suite_render.py"
PORTAL_EXTERIOR_OFFSET_MM = 650.0
VALID_STAGES = {"clay", "pbr", "both", "cutaway"}


def _discover_hdri_path(state_path: Path) -> str | None:
    base = state_path.resolve().parent
    shared = Path(__file__).resolve().parents[3] / "textures_library" / "hdri"
    for hdir in [*(r / "assets" / "hdri" for r in [base, *list(base.parents)[:4]]), shared]:
        if hdir.is_dir():
            hdrs = sorted(hdir.glob("*.hdr")) or sorted(hdir.glob("*.exr"))
            if hdrs:
                return str(hdrs[0].resolve())
    return None


def compute_cutaway_views(scene: ResolvedScene, target_room_ids: list[str]) -> list[dict[str, object]]:
    """Compute `00_birdseye` plus opposing 44°-elevated South/North cutaway poses per room >= 2.2m²."""
    xs = [pt[0] / 1000.0 for pt in scene.base_shell.outer_boundary]
    ys = [pt[1] / 1000.0 for pt in scene.base_shell.outer_boundary]
    hcx, hcy = (min(xs) + max(xs)) / 2.0, (min(ys) + max(ys)) / 2.0
    hspan = max(max(xs) - min(xs), max(ys) - min(ys), 3.0)
    room_map = {r.id: r for r in scene.rooms}
    poses: list[dict[str, object]] = [{
        "view": "birdseye", "slug": "00_birdseye", "room_id": None, "direction": "top_down",
        "label": "Birdseye Cutaway Overview",
        "eye_m": [round(hcx, 3), round(hcy - hspan * 0.18, 3), round(hspan * 1.15, 3)],
        "target_m": [round(hcx, 3), round(hcy, 3), 0.75],
        "focal_mm": 36.0, "clip_start": 0.25, "shift_y": 0.0, "two_point": False, "hide_room_ceilings": True,
    }]
    for rid in target_room_ids:
        room = room_map.get(rid)
        poly = Polygon(room.polygon) if room is not None else Polygon()
        if room is None or poly.area < 2_200_000.0:
            continue
        rx0, ry0, rx1, ry1 = (v / 1000.0 for v in poly.bounds)
        rcx, rcy = poly.centroid.x / 1000.0, poly.centroid.y / 1000.0
        dist = max(3.0, max(rx1 - rx0, ry1 - ry0) * 1.18)
        clip_s = round(max(0.35, dist * 0.36), 3)
        for sgn, tag in ((-1.0, "south_to_north"), (1.0, "north_to_south")):
            idx = len(poses)
            poses.append({
                "view": f"{rid}_{tag}", "slug": f"{idx:02d}_{rid}_{tag}", "room_id": rid, "direction": tag,
                "label": f"{room.name} ({rid}) [{tag}]",
                "eye_m": [round(rcx, 3), round(rcy + sgn * dist * 0.72, 3), round(0.95 + dist * 0.78, 3)],
                "target_m": [round(rcx, 3), round(rcy, 3), 0.95],
                "focal_mm": 26.0, "clip_start": clip_s, "shift_y": 0.0, "two_point": False, "hide_room_ceilings": True,
            })
    return poses


def compute_window_portals(
    scene: ResolvedScene,
    offset_mm: float = PORTAL_EXTERIOR_OFFSET_MM,
) -> list[dict[str, object]]:
    """Compute `650mm` exterior-offset window portal area lights pointing inward without curtain clipping."""
    wall_map = {w.id: w for w in scene.active_walls}
    room_polys = [(r, Polygon(r.polygon)) for r in scene.rooms]
    room_by_id = {r.id: rp for r, rp in room_polys}
    rooms_union = unary_union([rp for _, rp in room_polys]) if room_polys else Polygon()
    outer_cent = Polygon(scene.base_shell.outer_boundary).centroid
    portals: list[dict[str, object]] = []

    for op in scene.active_openings:
        if op.kind not in {"window", "sliding_door"}:
            continue
        wall = wall_map.get(op.wall_id)
        if wall is None:
            continue
        _, ux, uy, nx, ny = wall_unit_vectors(wall)
        mid_mm = op.offset_mm + op.width_mm / 2.0
        wx_mm = wall.start[0] + ux * mid_mm
        wy_mm = wall.start[1] + uy * mid_mm
        wz_mm = op.sill_mm + op.height_mm / 2.0
        wpt = Point(wx_mm, wy_mm)

        tagged = [(r, room_by_id[r.id]) for r in scene.rooms if r.id in wall.room_ids]
        candidates = tagged or room_polys
        host_room, host_poly = min(candidates, key=lambda pair: pair[1].distance(wpt)) if candidates else (None, None)

        probe_d = wall.thickness_mm / 2.0 + 120.0
        q_plus = Point(wx_mm + nx * probe_d, wy_mm + ny * probe_d)
        q_minus = Point(wx_mm - nx * probe_d, wy_mm - ny * probe_d)
        plus_any = (not rooms_union.is_empty) and rooms_union.contains(q_plus)
        minus_any = (not rooms_union.is_empty) and rooms_union.contains(q_minus)
        plus_host = host_poly.contains(q_plus) if host_poly is not None else False
        minus_host = host_poly.contains(q_minus) if host_poly is not None else False

        if plus_any and not minus_any:
            sgn = -1.0
        elif minus_any and not plus_any:
            sgn = 1.0
        elif plus_host and not minus_host:
            sgn = -1.0
        elif minus_host and not plus_host:
            sgn = 1.0
        else:
            rc = host_poly.centroid if host_poly is not None else outer_cent
            sgn = 1.0 if ((wx_mm - rc.x) * nx + (wy_mm - rc.y) * ny) >= 0.0 else -1.0

        out_nx, out_ny = sgn * nx, sgn * ny
        px_mm, py_mm = wx_mm + out_nx * offset_mm, wy_mm + out_ny * offset_mm
        portals.append({
            "opening_id": op.id,
            "kind": op.kind,
            "wall_id": op.wall_id,
            "room_id": host_room.id if host_room is not None else None,
            "wall_center_mm": [round(wx_mm, 2), round(wy_mm, 2), round(wz_mm, 2)],
            "center_mm": [round(px_mm, 2), round(py_mm, 2), round(wz_mm, 2)],
            "center_m": [round(px_mm / 1000.0, 4), round(py_mm / 1000.0, 4), round(wz_mm / 1000.0, 4)],
            "outward_dir": [round(out_nx, 4), round(out_ny, 4), 0.0],
            "inward_dir": [round(-out_nx, 4), round(-out_ny, 4), 0.0],
            "offset_mm": round(offset_mm, 1),
            "width_m": round(op.width_mm / 1000.0, 4),
            "height_m": round(op.height_mm / 1000.0, 4),
            "is_exterior": not (plus_any and minus_any),
        })
    return portals


def _collect_downlights_m(scene: ResolvedScene) -> list[list[float]]:
    hs = build_hardscape_data(scene)
    spots: list[list[float]] = []
    for c in hs.get("ceilings", []):  # type: ignore[attr-defined]
        z_m = round((float(c["soffit_z_mm"]) - 25.0) / 1000.0, 4)
        for dx, dy in c.get("downlights_mm", []):
            spots.append([round(float(dx) / 1000.0, 4), round(float(dy) / 1000.0, 4), z_m])
    return spots


def _write_suite_gallery_html(gallery_path: Path, job: dict[str, object]) -> None:
    cards: list[str] = []
    for v in job.get("views", []):  # type: ignore[attr-defined]
        lbl = html.escape(str(v["label"]))
        focal = html.escape(f"{v['focal_mm']}mm")
        for st, img_str in v["outputs"].items():
            fname = html.escape(Path(str(img_str)).name)
            badge = html.escape(str(st).upper())
            cards.append(
                f'<article class="card"><a href="{fname}" target="_blank"><img src="{fname}" alt="{lbl}" loading="lazy"/></a>'
                f'<div class="meta"><span class="badge {html.escape(str(st))}">{badge}</span>'
                f'<strong>{lbl}</strong><small>{focal}</small></div></article>'
            )
    title = html.escape(f"Render Suite — {job['variant_id']} ({job['palette_name']})")
    doc = (
        f"<!DOCTYPE html><html lang='zh-CN'><head><meta charset='utf-8'/><title>{title}</title>"
        "<style>body{margin:0;padding:28px;background:#141312;color:#ece7df;font:14px/1.5 -apple-system,sans-serif}"
        "header{margin-bottom:22px;border-bottom:1px solid #2d2a26;padding-bottom:14px}h1{margin:0 0 6px;font-size:20px}"
        ".sub{color:#a89f93;font-size:13px}.grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(380px,1fr));gap:18px}"
        ".card{background:#1e1c1a;border:1px solid #2f2c28;border-radius:10px;overflow:hidden}"
        ".card img{display:block;width:100%;aspect-ratio:16/9;object-fit:cover;background:#272421}"
        ".meta{display:flex;align-items:center;gap:8px;padding:10px 14px}.meta small{margin-left:auto;color:#9a9186}"
        ".badge{padding:2px 8px;border-radius:4px;font-size:11px;font-weight:600;background:#3a352f}"
        ".badge.pbr{background:#6b5335;color:#fff4e2}.badge.clay{background:#3d4347;color:#e6ecef}.badge.cutaway{background:#3f4d43;color:#e8f2ea}</style></head>"
        f"<body><header><h1>{title}</h1>"
        f"<div class='sub'>Stage: {html.escape(str(job['stage']))} | Samples: {job['samples']} | "
        f"Views: {len(job.get('views', []))} | Exterior Portals: {len(job.get('window_portals', []))}</div></header>"  # type: ignore[arg-type]
        f"<section class='grid'>{''.join(cards)}</section></body></html>\n"
    )
    gallery_path.write_text(doc, encoding="utf-8")


def run_render_suite(
    state_path: Path,
    out_dir: Path,
    *,
    stage: str = "pbr",
    rooms: list[str] | None = None,
    samples: int = 32,
    write_gallery: bool = True,
    script_only: bool = False,
) -> dict[str, object]:
    """Generate `render_suite_job.json`, build `scene.blend` if needed, render views, and emit `suite_gallery.html`."""
    if stage not in VALID_STAGES:
        raise ValueError(f"Invalid render-suite stage '{stage}'; expected one of {sorted(VALID_STAGES)}")
    if samples < 1:
        raise ValueError(f"samples must be >= 1, got {samples}")
    if not state_path.is_file():
        raise FileNotFoundError(f"Variant state file not found: {state_path}")

    scene = solve_scene(load_scene(state_path))
    palette_spec = resolve_palette_spec(scene.variant.style, state_path)
    room_map = {r.id: r for r in scene.rooms}
    if rooms is not None:
        unknown = [r for r in rooms if r != "birdseye" and r not in room_map]
        if unknown:
            raise ValueError(f"Unknown room_ids {unknown}; available rooms: {list(room_map)}")
        target_rooms = list(dict.fromkeys(r for r in rooms if r != "birdseye"))
    else:
        target_rooms = [r.id for r in scene.rooms]

    out_dir.mkdir(parents=True, exist_ok=True)
    views: list[dict[str, object]] = []
    expected_images: list[str] = []
    if stage == "cutaway":
        for idx, pose in enumerate(compute_cutaway_views(scene, target_rooms)):
            img_p = str((out_dir / f"cutaway_{pose['slug']}.png").resolve())
            expected_images.append(img_p)
            views.append({**pose, "index": idx, "outputs": {"cutaway": img_p}})
    else:
        stages = ["clay", "pbr"] if stage == "both" else [stage]
        for idx, vid in enumerate(["birdseye", *target_rooms]):
            pose = compute_camera_pose(scene, vid)
            label = "Birdseye Overview" if vid == "birdseye" else f"{room_map[vid].name} ({vid})"
            outputs = {st: str((out_dir / f"{st}_{idx:02d}_{vid}.png").resolve()) for st in stages}
            expected_images.extend(outputs.values())
            views.append({**pose, "index": idx, "label": label, "outputs": outputs})

    portals = compute_window_portals(scene, offset_mm=PORTAL_EXTERIOR_OFFSET_MM)
    hdri_path = _discover_hdri_path(state_path)
    blend_path = out_dir / "scene.blend"
    job: dict[str, object] = {
        "variant_id": scene.variant.variant_id,
        "state_path": str(state_path.resolve()),
        "blend_path": str(blend_path.resolve()),
        "stage": stage,
        "samples": int(samples),
        "palette_name": str(palette_spec["name"]),
        "color_temp_k": int(scene.variant.style.color_temp_k),
        "hdri_path": hdri_path,
        "window_portals": portals,
        "downlights_m": _collect_downlights_m(scene),
        "views": views,
    }
    job_path = out_dir / "render_suite_job.json"
    job_path.write_text(json.dumps(job, ensure_ascii=False, indent=2), encoding="utf-8")

    gallery_path = out_dir / "suite_gallery.html" if write_gallery else None
    if gallery_path is not None:
        _write_suite_gallery_html(gallery_path, job)

    blender_bin = find_blender_binary()
    cmd_str = f"blender -b {blend_path} -P {BPY_SUITE_RENDER_PATH} -- {job_path}"
    summary: dict[str, object] = {
        "ok": True, "blender_executed": False, "stage": stage, "palette_name": palette_spec["name"],
        "view_count": len(views), "portal_count": len(portals), "job_json": str(job_path),
        "gallery_html": str(gallery_path) if gallery_path else None, "output_images": expected_images,
    }
    if script_only or blender_bin is None:
        build_floor_via_blender(state_path, blend_path, script_only=True)
        return {**summary, "command": cmd_str}

    if not blend_path.is_file() or blend_path.stat().st_mtime < state_path.stat().st_mtime:
        build_floor_via_blender(state_path, blend_path, script_only=False)

    log_dir = state_path.parent / ".hd_logs"
    log_dir.mkdir(parents=True, exist_ok=True)
    proc = subprocess.run(
        [blender_bin, "-b", "--python-exit-code", "1", str(blend_path), "-P", str(BPY_SUITE_RENDER_PATH), "--", str(job_path)],
        capture_output=True, text=True, encoding="utf-8", errors="replace",
    )
    (log_dir / "render_suite.log").write_text(f"rc={proc.returncode}\nSTDOUT:\n{proc.stdout}\nSTDERR:\n{proc.stderr}\n", encoding="utf-8")
    if proc.returncode != 0:
        raise RuntimeError(f"Blender render-suite failed (rc={proc.returncode}); see {log_dir / 'render_suite.log'}")
    return {**summary, "blender_executed": True}
