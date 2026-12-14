"""Zero-script automated multi-room Clay & Cycles PBR render-suite launcher."""
from __future__ import annotations

import html
import json
import math
import subprocess
from pathlib import Path

from shapely.geometry import Point, Polygon
from shapely.ops import polylabel, unary_union

from hd.assets.normalizer import find_blender_binary
from hd.blender.auto_render import VALID_CAMERA_STYLES, compute_camera_pose, compute_room_camera_poses
from hd.blender.presentation_shots import compute_presentation_views
from hd.blender.build_floor import build_floor_via_blender
from hd.blender.diorama_workbench import run_diorama_workbench_suite
from hd.blender.inroom_workbench import run_inroom_workbench_suite
from hd.blender.hardscape_prep import build_hardscape_data
from hd.blender.palettes import resolve_palette_spec
from hd.blender.sculta_floor import run_sculta_floor_clay
from hd.spatial.geom import wall_unit_vectors
from hd.spatial.solver import ResolvedScene, load_scene, solve_scene

BPY_SUITE_RENDER_PATH = Path(__file__).resolve().parent / "bpy_suite_render.py"
PORTAL_EXTERIOR_OFFSET_MM = 650.0
VALID_STAGES = {"clay", "pbr", "both", "cutaway", "diorama", "section", "inroom"}


def _asset_search_dirs(state_path: Path, sub: str) -> list[Path]:
    base, shared = state_path.resolve().parent, Path(__file__).resolve().parents[3] / "textures_library" / sub
    return [*(r / "assets" / sub for r in [base, *list(base.parents)[:4]]), shared]


def _discover_hdri_path(state_path: Path) -> str | None:
    for hdir in _asset_search_dirs(state_path, "hdri"):
        if hdir.is_dir() and (hdrs := sorted(hdir.glob("*.hdr")) or sorted(hdir.glob("*.exr"))): return str(hdrs[0].resolve())
    return None


def _discover_ies_path(state_path: Path, filename: str) -> str | None:
    for idir in _asset_search_dirs(state_path, "ies"):
        if (idir / filename).is_file(): return str((idir / filename).resolve())
    return None


def compute_cutaway_views(scene: ResolvedScene, target_room_ids: list[str]) -> list[dict[str, object]]:
    """Compute `00_birdseye` plus opposing 44°-elevated South/North cutaway poses per room >= 2.2m²."""
    xs, ys = [pt[0] / 1000.0 for pt in scene.base_shell.outer_boundary], [pt[1] / 1000.0 for pt in scene.base_shell.outer_boundary]
    hcx, hcy, hspan = (min(xs) + max(xs)) / 2.0, (min(ys) + max(ys)) / 2.0, max(max(xs) - min(xs), max(ys) - min(ys), 3.0)
    room_map = {r.id: r for r in scene.rooms}
    poses: list[dict[str, object]] = [{"view": "birdseye", "slug": "00_birdseye", "room_id": None, "direction": "top_down", "label": "Birdseye Cutaway Overview", "eye_m": [round(hcx, 3), round(hcy - hspan * 0.18, 3), round(hspan * 1.15, 3)], "target_m": [round(hcx, 3), round(hcy, 3), 0.75], "focal_mm": 36.0, "clip_start": 0.25, "shift_y": 0.0, "two_point": False, "hide_room_ceilings": True}]
    for rid in target_room_ids:
        room = room_map.get(rid)
        poly = Polygon(room.polygon) if room is not None else Polygon()
        if room is None or poly.area < 2_200_000.0: continue
        rx0, ry0, rx1, ry1 = (v / 1000.0 for v in poly.bounds)
        rcx, rcy, dist = poly.centroid.x / 1000.0, poly.centroid.y / 1000.0, max(3.0, max(rx1 - rx0, ry1 - ry0) * 1.18)
        clip_s = round(max(0.35, dist * 0.36), 3)
        for sgn, tag in ((-1.0, "south_to_north"), (1.0, "north_to_south")):
            idx = len(poses)
            poses.append({"view": f"{rid}_{tag}", "slug": f"{idx:02d}_{rid}_{tag}", "room_id": rid, "direction": tag, "label": f"{room.name} ({rid}) [{tag}]", "eye_m": [round(rcx, 3), round(rcy + sgn * dist * 0.72, 3), round(0.95 + dist * 0.78, 3)], "target_m": [round(rcx, 3), round(rcy, 3), 0.95], "focal_mm": 26.0, "clip_start": clip_s, "shift_y": 0.0, "two_point": False, "hide_room_ceilings": True})
    return poses


def compute_window_portals(scene: ResolvedScene, offset_mm: float = PORTAL_EXTERIOR_OFFSET_MM) -> list[dict[str, object]]:
    """Compute `650mm` exterior-offset window portal area lights pointing inward without curtain clipping."""
    wall_map, room_polys = {w.id: w for w in scene.active_walls}, [(r, Polygon(r.polygon)) for r in scene.rooms]
    room_by_id, rooms_union = {r.id: rp for r, rp in room_polys}, (unary_union([rp for _, rp in room_polys]) if room_polys else Polygon())
    outer_cent, portals = Polygon(scene.base_shell.outer_boundary).centroid, []
    for op in scene.active_openings:
        if op.kind not in {"window", "sliding_door"} or op.wall_id not in wall_map: continue
        wall = wall_map[op.wall_id]
        _, ux, uy, nx, ny = wall_unit_vectors(wall)
        mid_mm = op.offset_mm + op.width_mm / 2.0
        wx_mm, wy_mm, wz_mm = wall.start[0] + ux * mid_mm, wall.start[1] + uy * mid_mm, op.sill_mm + op.height_mm / 2.0
        candidates = [(r, room_by_id[r.id]) for r in scene.rooms if r.id in wall.room_ids] or room_polys
        host_room, host_poly = min(candidates, key=lambda pair: pair[1].distance(Point(wx_mm, wy_mm))) if candidates else (None, None)
        probe_d = wall.thickness_mm / 2.0 + 120.0
        q_plus, q_minus = Point(wx_mm + nx * probe_d, wy_mm + ny * probe_d), Point(wx_mm - nx * probe_d, wy_mm - ny * probe_d)
        plus_any, minus_any = (not rooms_union.is_empty) and rooms_union.contains(q_plus), (not rooms_union.is_empty) and rooms_union.contains(q_minus)
        plus_host, minus_host = (host_poly.contains(q_plus) if host_poly is not None else False), (host_poly.contains(q_minus) if host_poly is not None else False)
        if (plus_any and not minus_any) or (not (plus_any ^ minus_any) and plus_host and not minus_host): sgn = -1.0
        elif (minus_any and not plus_any) or (not (plus_any ^ minus_any) and minus_host and not plus_host): sgn = 1.0
        else:
            rc = host_poly.centroid if host_poly is not None else outer_cent
            sgn = 1.0 if ((wx_mm - rc.x) * nx + (wy_mm - rc.y) * ny) >= 0.0 else -1.0
        out_nx, out_ny = sgn * nx, sgn * ny
        px_mm, py_mm = wx_mm + out_nx * offset_mm, wy_mm + out_ny * offset_mm
        portals.append({"opening_id": op.id, "kind": op.kind, "wall_id": op.wall_id, "room_id": host_room.id if host_room is not None else None, "wall_center_mm": [round(wx_mm, 2), round(wy_mm, 2), round(wz_mm, 2)], "center_mm": [round(px_mm, 2), round(py_mm, 2), round(wz_mm, 2)], "center_m": [round(px_mm / 1000.0, 4), round(py_mm / 1000.0, 4), round(wz_mm / 1000.0, 4)], "outward_dir": [round(out_nx, 4), round(out_ny, 4), 0.0], "inward_dir": [round(-out_nx, 4), round(-out_ny, 4), 0.0], "offset_mm": round(offset_mm, 1), "width_m": round(op.width_mm / 1000.0, 4), "height_m": round(op.height_mm / 1000.0, 4), "is_exterior": not (plus_any and minus_any)})
    return portals


def _collect_cabinet_wash_lights_m(scene: ResolvedScene) -> list[list[float]]:
    """Extract `[x_m, y_m, z_m]` interior wash points (~95mm in front of cabinet back panels)."""
    lights: list[list[float]] = []
    for it in scene.items:
        if it.computed_transform is None: continue
        tf, (w, d, h) = it.computed_transform, (float(v) / 1000.0 for v in it.size_mm)
        px, py, pz, rz = tf.x_mm / 1000.0, tf.y_mm / 1000.0, tf.z_mm / 1000.0, math.radians(float(tf.rot_deg))
        c, s, sym, nm, lod = math.cos(rz), math.sin(rz), str(it.symbol or ""), it.name, it.lod200
        fstyle, toe = (lod.front_style if lod is not None else "solid_doors"), ((lod.toe_kick_mm / 1000.0) if lod is not None else 0.085)
        ly, n_x = min(d / 2.0 - 0.035, -d / 2.0 + 0.11), max(1, min(3, int(round(w / 0.56))))
        xs_span = [0.0] if n_x == 1 else ([-w * 0.28, w * 0.28] if n_x == 2 else [-w * 0.30, 0.0, w * 0.30])
        local_pts: list[tuple[float, float, float]] = []

        if lod is not None and lod.bays:
            z_cur = toe if (tf.z_mm < 500.0 and toe >= 0.01) else 0.0
            def_bh = max(0.12, (h - z_cur) / len(lod.bays))
            for bay in lod.bays:
                bh = (bay.height_mm / 1000.0) if bay.height_mm else def_bh
                if bay.kind == "open_niche": local_pts.extend((lx, ly, z_cur + bh - 0.045) for lx in xs_span)
                elif bay.kind == "upper_doors" and bay.backlit and z_cur > 0.35: local_pts.extend((lx, ly, z_cur - 0.035) for lx in xs_span)
                z_cur += bh
        elif sym in {"wall_cabinet", "hood_wall_cab", "study_wall_cab"} or (it.category in {"cabinet", "wardrobe"} and tf.z_mm >= 1150.0):
            if sym == "study_wall_cab": local_pts.extend((lx, ly, min(0.36, h * 0.35) - 0.042) for lx in xs_span)
            local_pts.extend((lx, ly, (0.08 if sym == "hood_wall_cab" else 0.0) - 0.035) for lx in xs_span)
        elif sym == "tatami_wardrobe": local_pts.append((w * 0.16, ly, 0.84))
        elif "西厨" in nm and h >= 2.0 and w >= 2.0:
            col_l, col_r = min(0.56, w * 0.21), min(0.60, w * 0.225)
            nw, nx = max(0.6, w - col_l - col_r), -w / 2.0 + col_l + max(0.6, w - col_l - col_r) / 2.0
            local_pts.extend((nx + sgn * nw * 0.24, ly, 1.59) for sgn in (-1.0, 1.0))
        elif fstyle == "middle_open" and h >= 1.8:
            z_low, z_hi = 0.85, min(h - 0.45, 1.58)
            for tz in (z_hi - 0.038, (z_low + z_hi) / 2.0 - 0.038): local_pts.extend((lx, ly, tz) for lx in xs_span[:2])
        elif sym == "open_shelf" or fstyle in {"open_shelf", "curio_grid"} or "书柜" in nm or "多宝" in nm:
            is_curio = fstyle == "curio_grid" or "多宝" in nm
            sh_z0 = toe + ((0.56 if is_curio else 0.66) if h >= 1.6 else 0.0)
            n_sh = 4 if ((not is_curio) and ("主书柜" in nm or w >= 1.8)) else max(2, int((h - sh_z0) / (0.35 if is_curio else 0.38)))
            step_h = (h - sh_z0) / n_sh
            for kt in sorted({n_sh, max(1, n_sh // 2)}): local_pts.extend((lx, ly, min(h - 0.014, sh_z0 + kt * step_h) - 0.038) for lx in xs_span)

        for lx, ly_p, lz in local_pts:
            if pz + lz > 0.25: lights.append([round(px + lx * c - ly_p * s, 4), round(py + lx * s + ly_p * c, 4), round(pz + lz, 4)])
    return lights


def _collect_downlights_and_bath_features(scene: ResolvedScene, cab_lights: list[list[float]]) -> tuple[list[list[float]], list[list[float]], int]:
    """Collect ceiling downlights, add 2850K bathroom vanity pin-spots & 2~3 2750K travertine wall-washers."""
    ceils = build_hardscape_data(scene).get("ceilings", [])  # type: ignore[attr-defined]
    dls = [[round(float(dx) / 1000.0, 4), round(float(dy) / 1000.0, 4), round((float(c["soffit_z_mm"]) - 25.0) / 1000.0, 4)] for c in ceils for dx, dy in c.get("downlights_mm", [])]
    sof_map, def_sof = {str(c["room_id"]): float(c["soffit_z_mm"]) / 1000.0 for c in ceils}, (float(scene.base_shell.ceiling_height_mm) - 350.0) / 1000.0
    bath_polys = {r.id: Polygon(r.polygon) for r in scene.rooms if "卫" in r.name}
    bath_centers = [[round((pt := polylabel(rp, tolerance=40.0)).x / 1000.0, 3), round(pt.y / 1000.0, 3)] for rp in bath_polys.values()]
    added_wash = 0
    for rid, bpoly in bath_polys.items():
        sof_z, r_wash = sof_map.get(rid, def_sof), []
        for it in [x for x in scene.items if x.computed_transform is not None and x.room_id == rid]:
            tf, (w, d, _) = it.computed_transform, (float(v) / 1000.0 for v in it.size_mm)
            px, py, rz = tf.x_mm / 1000.0, tf.y_mm / 1000.0, math.radians(float(tf.rot_deg))  # type: ignore[union-attr]
            c, s, nm, sym = math.cos(rz), math.sin(rz), it.name, str(it.symbol or "")
            is_shw = "淋浴" in nm or sym.startswith("shower")
            is_wc = (not is_shw) and ("马桶" in nm or (it.category == "sanitary" and max(w, d) <= 0.85))
            if (not is_shw and not is_wc) and (any(k in nm for k in ("浴室柜", "台盆", "洗漱")) or it.category == "sanitary"):
                ly_f = min(0.14, d * 0.22)
                vx, vy = px - ly_f * s, py + ly_f * c
                if bpoly.contains(Point(vx * 1000.0, vy * 1000.0)) and all(math.hypot(vx - dx, vy - dy) >= 0.45 for dx, dy, _ in dls):
                    dls.append([round(vx, 4), round(vy, 4), round(sof_z - 0.03, 4)])
            elif is_shw:
                ly_b = -d / 2.0 + 0.22
                lpts = [(-w * 0.25, ly_b), (w * 0.25, ly_b)] if w >= 1.25 else [(0.0, ly_b)]
                if w < 1.25:
                    sides = [(lx, 0.0, px + lx * c, py + lx * s) for lx in (-w / 2.0 + 0.22, w / 2.0 - 0.22)]
                    lx_s, ly_s, wx_s, wy_s = min(sides, key=lambda q: bpoly.exterior.distance(Point(q[2] * 1000.0, q[3] * 1000.0)))
                    if bpoly.exterior.distance(Point(wx_s * 1000.0, wy_s * 1000.0)) <= 280.0: lpts.append((lx_s, ly_s))
                r_wash.extend((px + lx * c - ly * s, py + lx * s + ly * c) for lx, ly in lpts)
            elif is_wc:
                r_wash.append((px - (-d / 2.0 + 0.22) * s, py + (-d / 2.0 + 0.22) * c))
        for wx, wy in r_wash[:3]:
            if bpoly.contains(Point(wx * 1000.0, wy * 1000.0)) and all(math.hypot(wx - cx, wy - cy) >= 0.30 for cx, cy, _ in cab_lights):
                cab_lights.append([round(wx, 4), round(wy, 4), round(sof_z - 0.04, 4)])
                added_wash += 1
    return dls, bath_centers, added_wash


def _collect_sconce_and_fireplace_lights_m(scene: ResolvedScene) -> tuple[list[list[float]], list[list[float]]]:
    sconces, hearths = [], []
    for it in scene.items:
        if it.computed_transform is None or it.category != "bed" or str(it.symbol or "") == "tatami": continue
        tf, w, d = it.computed_transform, float(it.size_mm[0]) / 1000.0, float(it.size_mm[1]) / 1000.0
        px, py, pz, rz = tf.x_mm / 1000.0, tf.y_mm / 1000.0, tf.z_mm / 1000.0, math.radians(float(tf.rot_deg))
        c, s, ly, lz = math.cos(rz), math.sin(rz), -d / 2.0 + 0.105, (1.54 if "master" in it.id else 1.48)
        for sgn in (-1.0, 1.0): sconces.append([round(px + sgn * (w / 2.0 + 0.32) * c - ly * s, 4), round(py + sgn * (w / 2.0 + 0.32) * s + ly * c, 4), round(pz + lz, 4)])
    return sconces, hearths


def _write_suite_gallery_html(gallery_path: Path, job: dict[str, object]) -> None:
    cards = []
    for v in job.get("views", []):  # type: ignore[attr-defined]
        abadge = f'<span class="badge angle">{html.escape(str(ab))}</span>' if (ab := v.get("angle_badge")) else ""
        az_s = f" · {v['azimuth_deg']}°" if v.get("azimuth_deg") is not None and v.get("view") != "birdseye" else ""
        for st, img_s in v["outputs"].items():
            fn = html.escape(Path(str(img_s)).name)
            cards.append(f'<article class="card"><a href="{fn}" target="_blank"><img src="{fn}" alt="{html.escape(str(v["label"]))}" loading="lazy"/></a><div class="meta"><span class="badge {html.escape(str(st))}">{html.escape(str(st).upper())}</span>{abadge}<strong>{html.escape(str(v["label"]))}</strong><small>{html.escape(str(v["focal_mm"]))}mm{html.escape(az_s)}</small></div></article>')
    title = html.escape(f"Render Suite — {job['variant_id']} ({job['palette_name']})")
    doc = (
        f"<!DOCTYPE html><html lang='zh-CN'><head><meta charset='utf-8'/><title>{title}</title>"
        "<style>body{margin:0;padding:28px;background:#141312;color:#ece7df;font:14px/1.5 -apple-system,sans-serif}header{margin-bottom:22px;border-bottom:1px solid #2d2a26;padding-bottom:14px}h1{margin:0 0 6px;font-size:20px}"
        ".sub{color:#a89f93;font-size:13px}.grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(380px,1fr));gap:18px}.card{background:#1e1c1a;border:1px solid #2f2c28;border-radius:10px;overflow:hidden}"
        ".card img{display:block;width:100%;aspect-ratio:16/9;object-fit:cover;background:#272421}.meta{display:flex;align-items:center;gap:8px;padding:10px 14px;flex-wrap:wrap}.meta small{margin-left:auto;color:#9a9186}"
        ".badge{padding:2px 8px;border-radius:4px;font-size:11px;font-weight:600;background:#3a352f}.badge.pbr{background:#6b5335;color:#fff4e2}.badge.clay{background:#3d4347;color:#e6ecef}.badge.cutaway{background:#3f4d43;color:#e8f2ea}.badge.angle{background:#2d3d35;color:#d6efe2}</style></head>"
        f"<body><header><h1>{title}</h1><div class='sub'>Stage: {html.escape(str(job['stage']))} | Samples: {job['samples']} | Camera: {html.escape(str(job.get('camera_style', 'auto')))} ({job.get('angles_per_room', 1)}x/room) | Views: {len(job.get('views', []))} | Exterior Portals: {len(job.get('window_portals', []))}</div></header><section class='grid'>{''.join(cards)}</section></body></html>\n"  # type: ignore[arg-type]
    )
    gallery_path.write_text(doc, encoding="utf-8")


def run_render_suite(state_path: Path, out_dir: Path, *, stage: str = "pbr", rooms: list[str] | None = None, samples: int = 32, camera_style: str = "auto", angles_per_room: int = 1, write_gallery: bool = True, script_only: bool = False, engine: str = "auto") -> dict[str, object]:
    """Generate `render_suite_job.json`, build Sculta white-model or `scene.blend`, render views, and emit gallery."""
    if stage not in VALID_STAGES: raise ValueError(f"Invalid render-suite stage '{stage}'; expected one of {sorted(VALID_STAGES)}")
    if engine not in {"auto", "sculta", "blender"}: raise ValueError(f"Invalid engine '{engine}'; expected 'auto', 'sculta', or 'blender'")
    if stage in {"diorama", "section", "inroom"}:
        if engine == "sculta":
            raise ValueError(f"Stage '{stage}' requires Blender Workbench section-clipping cameras; use engine='auto' or 'blender'")
        return run_inroom_workbench_suite(state_path, out_dir, rooms=rooms, script_only=script_only) if stage == "inroom" else run_diorama_workbench_suite(state_path, out_dir, stage=stage, rooms=rooms, script_only=script_only)
    if engine == "sculta" and stage not in {"clay", "cutaway"}: raise ValueError(f"Sculta engine supports early white-model stages ('clay'/'cutaway'), got stage='{stage}'; use engine='blender' for PBR")
    if camera_style not in VALID_CAMERA_STYLES: raise ValueError(f"Invalid camera_style '{camera_style}'; expected one of {list(VALID_CAMERA_STYLES)}")
    if not (1 <= angles_per_room <= 3): raise ValueError(f"angles_per_room must be in 1..3, got {angles_per_room}")
    if samples < 1: raise ValueError(f"samples must be >= 1, got {samples}")
    if not state_path.is_file(): raise FileNotFoundError(f"Variant state file not found: {state_path}")

    scene = solve_scene(load_scene(state_path))
    palette_spec, room_map = resolve_palette_spec(scene.variant.style, state_path), {r.id: r for r in scene.rooms}
    if rooms is not None:
        if unknown := [r for r in rooms if r != "birdseye" and r not in room_map]: raise ValueError(f"Unknown room_ids {unknown}; available rooms: {list(room_map)}")
        target_rooms = list(dict.fromkeys(r for r in rooms if r != "birdseye"))
    else: target_rooms = [r.id for r in scene.rooms]

    out_dir.mkdir(parents=True, exist_ok=True)
    views, expected_images = [], []
    if stage == "cutaway":
        for idx, pose in enumerate(compute_cutaway_views(scene, target_rooms)):
            img_p = str((out_dir / f"cutaway_{pose['slug']}.png").resolve())
            expected_images.append(img_p)
            views.append({**pose, "index": idx, "outputs": {"cutaway": img_p}})
    else:
        stages = ["clay", "pbr"] if stage == "both" else [stage]
        if camera_style == "presentation":
            for k, pose in enumerate(compute_presentation_views(scene, target_rooms, angles_per_room=angles_per_room), start=1):
                role = str(pose.get("shot_role", f"v{k}"))
                outputs = {st: str((out_dir / f"{st}_{k:02d}_{pose['view']}_{role}.png").resolve()) for st in stages}
                expected_images.extend(outputs.values())
                views.append({**pose, "index": len(views), "is_windowless_wet": ("卫" in room_map[str(pose["view"])].name), "outputs": outputs})
        else:
            for idx, vid in enumerate(["birdseye", *target_rooms]):
                if vid == "birdseye" or angles_per_room == 1:
                    pose = compute_camera_pose(scene, vid, angle=camera_style)
                    base_lbl = "Birdseye Overview" if vid == "birdseye" else f"{room_map[vid].name} ({vid})"
                    lbl = base_lbl if (vid == "birdseye" or camera_style == "auto") else f"{base_lbl} · {camera_style}"
                    badge = "OVERVIEW" if vid == "birdseye" else (camera_style.upper() if camera_style != "auto" else "")
                    outputs = {st: str((out_dir / f"{st}_{idx:02d}_{vid}.png").resolve()) for st in stages}
                    expected_images.extend(outputs.values())
                    views.append({**pose, "index": len(views), "label": lbl, "angle_badge": badge, "is_windowless_wet": (vid != "birdseye" and "卫" in room_map[vid].name), "outputs": outputs})
                else:
                    for k, pose in enumerate(compute_room_camera_poses(scene, vid, count=angles_per_room, style=camera_style), start=1):
                        pst = str(pose.get("camera_style", camera_style))
                        outputs = {st: str((out_dir / f"{st}_{idx:02d}_{vid}_v{k}.png").resolve()) for st in stages}
                        expected_images.extend(outputs.values())
                        views.append({**pose, "index": len(views), "angle_index": k, "label": f"{room_map[vid].name} ({vid}) · V{k}", "angle_badge": f"V{k} · {pst.upper()}", "is_windowless_wet": ("卫" in room_map[vid].name), "outputs": outputs})

    portals, blend_path = compute_window_portals(scene, offset_mm=PORTAL_EXTERIOR_OFFSET_MM), out_dir / "scene.blend"
    cab_lights = _collect_cabinet_wash_lights_m(scene)
    downlights, bath_centers, bath_washer_count = _collect_downlights_and_bath_features(scene, cab_lights)
    sconce_lights, fireplace_lights = _collect_sconce_and_fireplace_lights_m(scene)
    job: dict[str, object] = {
        "variant_id": scene.variant.variant_id, "state_path": str(state_path.resolve()), "blend_path": str(blend_path.resolve()), "stage": stage, "samples": int(samples),
        "camera_style": camera_style, "angles_per_room": int(angles_per_room), "palette_name": str(palette_spec["name"]), "color_temp_k": int(scene.variant.style.color_temp_k),
        "hdri_path": _discover_hdri_path(state_path), "ies_downlight_path": _discover_ies_path(state_path, "downlight_cob_38deg.ies"),
        "ies_cabinet_path": _discover_ies_path(state_path, "cabinet_washer_fan.ies"), "ies_sconce_path": _discover_ies_path(state_path, "sconce_updown_wash.ies"),
        "window_portals": portals, "downlights_m": downlights, "cabinet_lights_m": cab_lights, "bath_centers_m": bath_centers,
        "bath_washer_count": bath_washer_count, "sconce_lights_m": sconce_lights, "fireplace_lights_m": fireplace_lights, "views": views,
    }
    job_path = out_dir / "render_suite_job.json"
    job_path.write_text(json.dumps(job, ensure_ascii=False, indent=2), encoding="utf-8")
    gallery_path = out_dir / "suite_gallery.html" if write_gallery else None
    if gallery_path is not None: _write_suite_gallery_html(gallery_path, job)

    blender_bin = find_blender_binary()
    summary: dict[str, object] = {"ok": True, "engine": engine, "blender_executed": False, "stage": stage, "camera_style": camera_style, "angles_per_room": angles_per_room, "palette_name": palette_spec["name"], "view_count": len(views), "portal_count": len(portals), "fireplace_light_count": len(fireplace_lights), "job_json": str(job_path), "gallery_html": str(gallery_path) if gallery_path else None, "output_images": expected_images}
    if engine == "sculta":
        _, _, sc_res = run_sculta_floor_clay(state_path, out_dir, rooms=target_rooms, include_ceilings=False, script_only=script_only)
        return {**summary, "sculta_executed": sc_res["sculta_executed"], "floor_sculta": sc_res["floor_sculta"], "room_sculta_scripts": sc_res["room_sculta_scripts"], "glb_path": sc_res["glb_path"], "output_images": sc_res["output_images"], "commands": sc_res["commands"]}
    if script_only or blender_bin is None:
        build_floor_via_blender(state_path, blend_path, script_only=True)
        return {**summary, "command": f"blender -b {blend_path} -P {BPY_SUITE_RENDER_PATH} -- {job_path}"}
    if not blend_path.is_file() or blend_path.stat().st_mtime < state_path.stat().st_mtime:
        build_floor_via_blender(state_path, blend_path, script_only=False)

    log_dir = state_path.parent / ".hd_logs"
    log_dir.mkdir(parents=True, exist_ok=True)
    proc = subprocess.run([blender_bin, "-b", "--python-exit-code", "1", str(blend_path), "-P", str(BPY_SUITE_RENDER_PATH), "--", str(job_path)], capture_output=True, text=True, encoding="utf-8", errors="replace")
    (log_dir / "render_suite.log").write_text(f"rc={proc.returncode}\nSTDOUT:\n{proc.stdout}\nSTDERR:\n{proc.stderr}\n", encoding="utf-8")
    if proc.returncode != 0: raise RuntimeError(f"Blender render-suite failed (rc={proc.returncode}); see {log_dir / 'render_suite.log'}")
    return {**summary, "blender_executed": True}
