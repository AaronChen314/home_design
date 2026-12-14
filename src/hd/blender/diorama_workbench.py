"""Fast Blender Workbench architectural section-cutaway & open-box diorama suite (`--stage diorama|section`).

Dual-mode module:
- Imported from Python (`hd render-suite --stage diorama|section`): plans poses, writes `diorama_job.json`, and invokes Blender.
- Executed inside headless Blender (`blender -b scene.blend -P diorama_workbench.py -- diorama_job.json`): renders all views at ~0.3s/img.
"""

from __future__ import annotations

import json
import math
import subprocess
import sys
from pathlib import Path


def _plan_diorama_and_section_views(
    rooms_raw: list[dict[str, object]],
    outer_boundary: list[list[float]],
    ceil_h_m: float,
    out_dir: Path,
    *,
    stage: str,
    aspect: float = 1440.0 / 840.0,
) -> list[dict[str, object]]:
    """Plan deterministic zero-occlusion cross-sections, 45-deg diagonals, open-box dioramas, or 4-wall ortho sections."""
    inv_s2 = 1.0 / math.sqrt(2.0)
    views: list[dict[str, object]] = []

    if stage == "diorama":
        oxs = [float(p[0]) / 1000.0 for p in outer_boundary] or [0.0, 12.0]
        oys = [float(p[1]) / 1000.0 for p in outer_boundary] or [0.0, 12.0]
        ox0, ox1, oy0, oy1 = min(oxs), max(oxs), min(oys), max(oys)
        ocx, ocy, odx, ody = (ox0 + ox1) / 2.0, (oy0 + oy1) / 2.0, max(2.0, ox1 - ox0), max(2.0, oy1 - oy0)
        pull = max(odx, ody) * 1.15
        cross_defs = [
            ("cross_01_south_to_north", "东西大剖面1（南区看北）", [ocx, oy0 - pull, 1.45], [0.0, 1.0, 0.0], pull + ody * 0.18, pull + ody + 4.0),
            ("cross_02_mid_to_north", "东西大剖面2（中区看北）", [ocx, oy0 - pull, 1.45], [0.0, 1.0, 0.0], pull + ody * 0.58, pull + ody + 4.0),
            ("cross_03_west_to_east", "南北大剖面3（西区看东）", [ox0 - pull, ocy, 1.45], [1.0, 0.0, 0.0], pull + odx * 0.28, pull + odx + 4.0),
            ("cross_04_east_to_west", "南北大剖面4（东区看西）", [ox1 + pull, ocy, 1.45], [-1.0, 0.0, 0.0], pull + odx * 0.08, pull + odx + 4.0),
        ]
        for slug, lbl, eye, ldir, cs, ce in cross_defs:
            views.append({"slug": slug, "kind": "cross", "label": lbl, "cam_type": "PERSP", "lens_mm": 50.0, "eye_m": eye, "look_dir": ldir, "clip_start": round(cs, 3), "clip_end": round(ce, 3), "out_png": str((out_dir / f"{slug}.png").resolve())})
        diag_r = math.hypot(odx, ody) * 0.95
        for slug, lbl, ldir in (
            ("diag_00_floor_SE_to_NW", "全屋45°东南斜切看西北", [-inv_s2, inv_s2, 0.0]),
            ("diag_00_floor_NW_to_SE", "全屋45°西北斜切看东南", [inv_s2, -inv_s2, 0.0]),
        ):
            eye = [round(ocx - ldir[0] * diag_r, 3), round(ocy - ldir[1] * diag_r, 3), 1.50]
            views.append({"slug": slug, "kind": "floor_diag", "label": lbl, "cam_type": "PERSP", "lens_mm": 42.0, "eye_m": eye, "look_dir": ldir, "clip_start": round(diag_r * 0.62, 3), "clip_end": round(diag_r * 2.4, 3), "out_png": str((out_dir / f"{slug}.png").resolve())})

    for idx, room in enumerate(rooms_raw, start=1):
        rid, rname = str(room["id"]), str(room.get("name") or room["id"])
        pts = room["polygon"]  # type: ignore[index]
        xs = [float(p[0]) / 1000.0 for p in pts]  # type: ignore[union-attr]
        ys = [float(p[1]) / 1000.0 for p in pts]  # type: ignore[union-attr]
        x0, x1, y0, y1 = min(xs), max(xs), min(ys), max(ys)
        cx, cy, dx, dy = (x0 + x1) / 2.0, (y0 + y1) / 2.0, max(0.4, x1 - x0), max(0.4, y1 - y0)

        if stage == "section":
            cz = ceil_h_m / 2.0
            for dtag, ldir, eye, span_w, depth_d in (
                ("N", [0.0, 1.0, 0.0], [cx, y0 - 1.0, cz], dx, dy),
                ("S", [0.0, -1.0, 0.0], [cx, y1 + 1.0, cz], dx, dy),
                ("E", [1.0, 0.0, 0.0], [x0 - 1.0, cy, cz], dy, dx),
                ("W", [-1.0, 0.0, 0.0], [x1 + 1.0, cy, cz], dy, dx),
            ):
                cut_in = min(0.66, depth_d * 0.42)
                oscale = max(span_w + 0.42, (ceil_h_m + 0.42) * aspect)
                slug = f"sec_{idx:02d}_{rid}_{dtag}"
                views.append({"slug": slug, "room_id": rid, "kind": "section", "label": f"{rname} ({dtag})", "cam_type": "ORTHO", "ortho_scale": round(oscale, 3), "eye_m": [round(v, 3) for v in eye], "look_dir": ldir, "clip_start": round(1.0 + cut_in, 3), "clip_end": round(1.0 + depth_d + 0.35, 3), "out_png": str((out_dir / f"{slug}.png").resolve())})
            continue

        # stage == "diorama": 2 frontal open-box perspectives + 2 opposite 45-deg diagonal open-box perspectives
        eye_z = min(1.42, ceil_h_m * 0.54)
        front_specs = (
            [("A_lookE", [1.0, 0.0, 0.0], [x0, cy, eye_z], dy, dx), ("B_lookW", [-1.0, 0.0, 0.0], [x1, cy, eye_z], dy, dx)]
            if dy >= dx * 1.15
            else [("A_lookN", [0.0, 1.0, 0.0], [cx, y0, eye_z], dx, dy), ("B_lookS", [0.0, -1.0, 0.0], [cx, y1, eye_z], dx, dy)]
        )
        lens_f = 30.0
        hf_w, hf_h = 18.0 / lens_f, (18.0 / aspect) / lens_f
        for tag, ldir, anchor, span_w, depth_d in front_specs:
            dist_mid = max(((span_w + 0.50) / 2.0) / hf_w, ((ceil_h_m + 0.30) / 2.0) / hf_h, 2.8)
            pb = max(1.8, dist_mid - depth_d * 0.30)
            eye = [round(anchor[i] - ldir[i] * pb, 3) for i in range(3)]
            slug = f"box_{idx:02d}_{rid}_{tag}"
            views.append({"slug": slug, "room_id": rid, "kind": "box", "label": f"{rname} ({tag})", "cam_type": "PERSP", "lens_mm": lens_f, "eye_m": eye, "look_dir": ldir, "clip_start": round(pb + min(0.62, depth_d * 0.40), 3), "clip_end": round(pb + depth_d + 2.5, 3), "out_png": str((out_dir / f"{slug}.png").resolve())})

        half_d, proj_w = (dx + dy) * inv_s2 / 2.0, (dx + dy) * inv_s2
        lens_d = 28.0
        df_w, df_h = 18.0 / lens_d, (18.0 / aspect) / lens_d
        pb_d = max(1.6, max(((proj_w + 0.35) / 2.0) / df_w, ((ceil_h_m + 0.35) / 2.0) / df_h, 2.6) - half_d * 0.25)
        cut_d = min(min(dx, dy) * inv_s2 * 0.72 + 0.28, half_d * 0.85)
        for tag, ldir in (("D1_SE_to_NW", [-inv_s2, inv_s2, 0.0]), ("D2_NW_to_SE", [inv_s2, -inv_s2, 0.0])):
            eye = [round(cx - ldir[0] * (half_d + pb_d), 3), round(cy - ldir[1] * (half_d + pb_d), 3), round(eye_z, 3)]
            slug = f"diag_{idx:02d}_{rid}_{tag}"
            views.append({"slug": slug, "room_id": rid, "kind": "diag", "label": f"{rname} ({tag})", "cam_type": "PERSP", "lens_mm": lens_d, "eye_m": eye, "look_dir": ldir, "clip_start": round(pb_d + cut_d, 3), "clip_end": round(pb_d + half_d * 2.0 + 3.0, 3), "out_png": str((out_dir / f"{slug}.png").resolve())})
    return views


def run_diorama_workbench_suite(
    state_path: Path,
    out_dir: Path,
    *,
    stage: str = "diorama",
    rooms: list[str] | None = None,
    script_only: bool = False,
) -> dict[str, object]:
    """Run headless Blender Workbench `diorama` (cross + open-box + 45-deg) or `section` (4-wall ortho) white-model suite."""
    from hd.assets.normalizer import find_blender_binary
    from hd.blender.build_floor import build_floor_via_blender
    from hd.spatial.solver import load_scene, solve_scene

    if stage not in {"diorama", "section"}:
        raise ValueError(f"Unsupported workbench stage '{stage}'; expected 'diorama' or 'section'")
    if not state_path.is_file():
        raise FileNotFoundError(f"Variant state file not found: {state_path}")

    scene = solve_scene(load_scene(state_path))
    room_map = {r.id: r for r in scene.rooms}
    if rooms is not None:
        if unknown := [r for r in rooms if r not in room_map]:
            raise ValueError(f"Unknown room_ids {unknown}; available: {list(room_map)}")
        target = [room_map[r] for r in dict.fromkeys(rooms)]
    else:
        target = [r for r in scene.rooms if Polygon_area_m2(r.polygon) >= 1.2]

    out_dir = out_dir.resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    res_x, res_y = (1440, 840) if stage == "diorama" else (1280, 800)
    rooms_raw = [{"id": r.id, "name": r.name, "polygon": r.polygon} for r in target]
    views = _plan_diorama_and_section_views(
        rooms_raw, scene.base_shell.outer_boundary, float(scene.base_shell.ceiling_height_mm) / 1000.0,
        out_dir, stage=stage, aspect=res_x / res_y,
    )

    # Reuse existing up-to-date `scene.blend` from `out_dir` or sibling `renders_clay/` to save build time
    blend_path = out_dir / "scene.blend"
    sibling_blend = state_path.parent / "renders_clay" / "scene.blend"
    if not blend_path.is_file() and sibling_blend.is_file() and sibling_blend.stat().st_mtime >= state_path.stat().st_mtime:
        blend_path = sibling_blend

    job_path = out_dir / f"{stage}_job.json"
    job_path.write_text(json.dumps({"stage": stage, "res_x": res_x, "res_y": res_y, "views": views}, ensure_ascii=False, indent=2), encoding="utf-8")

    blender_bin = find_blender_binary()
    summary: dict[str, object] = {
        "ok": True, "engine": "blender_workbench", "stage": stage, "blender_executed": False,
        "view_count": len(views), "blend_path": str(blend_path.resolve()), "job_json": str(job_path),
        "output_images": [str(v["out_png"]) for v in views],
    }
    if script_only or blender_bin is None:
        if not blend_path.is_file():
            build_floor_via_blender(state_path, blend_path, script_only=True)
        summary["command"] = f"blender -b {blend_path} -P {Path(__file__).resolve()} -- {job_path}"
        return summary

    if not blend_path.is_file() or blend_path.stat().st_mtime < state_path.stat().st_mtime:
        build_floor_via_blender(state_path, blend_path, script_only=False)

    log_dir = state_path.parent / ".hd_logs"
    log_dir.mkdir(parents=True, exist_ok=True)
    proc = subprocess.run([blender_bin, "-b", "--python-exit-code", "1", str(blend_path), "-P", str(Path(__file__).resolve()), "--", str(job_path)], capture_output=True, text=True, encoding="utf-8", errors="replace")
    (log_dir / f"render_{stage}.log").write_text(f"rc={proc.returncode}\nSTDOUT:\n{proc.stdout}\nSTDERR:\n{proc.stderr}\n", encoding="utf-8")
    if proc.returncode != 0:
        raise RuntimeError(f"Blender Workbench '{stage}' failed (rc={proc.returncode}); see {log_dir / f'render_{stage}.log'}")
    summary["blender_executed"] = True
    return summary


def Polygon_area_m2(poly: list[list[float]]) -> float:
    """Shoelace area in m² (zero external deps inside Blender runtime)."""
    if len(poly) < 3:
        return 0.0
    s = sum(poly[i][0] * poly[(i + 1) % len(poly)][1] - poly[(i + 1) % len(poly)][0] * poly[i][1] for i in range(len(poly)))
    return abs(s) * 0.5 / 1e6


def _run_inside_blender(job_path: Path) -> None:
    import bpy
    from mathutils import Vector

    job = json.loads(job_path.read_text(encoding="utf-8"))
    scene = bpy.context.scene
    scene.render.engine = "BLENDER_WORKBENCH"
    scene.render.resolution_x, scene.render.resolution_y, scene.render.resolution_percentage = int(job["res_x"]), int(job["res_y"]), 100
    scene.render.image_settings.file_format, scene.render.image_settings.color_mode = "PNG", "RGB"

    sh = scene.display.shading
    sh.light, sh.studio_light, sh.color_type, sh.single_color = "STUDIO", "Default", "SINGLE", (0.90, 0.88, 0.85)
    sh.show_cavity, sh.cavity_type = True, "BOTH"
    sh.cavity_ridge_factor, sh.cavity_valley_factor = 0.88, 1.18
    sh.curvature_ridge_factor, sh.curvature_valley_factor = 0.68, 0.88
    sh.show_shadows, sh.shadow_intensity = True, 0.27
    sh.show_object_outline, sh.object_outline_color, sh.show_backface_culling = True, (0.16, 0.15, 0.14), False
    if scene.world is None:
        scene.world = bpy.data.worlds.new("WorkbenchClayWorld")
    scene.world.color = (0.95, 0.95, 0.94)
    scene.view_settings.view_transform, scene.view_settings.exposure = "Standard", 0.0

    for obj in bpy.data.objects:
        nm = obj.name
        if nm.startswith(("GoboCanopy", "WinPortal", "Portal", "Backdrop")) or any(k in nm for k in ("Glass", "WindowGlass", "Shower_Glass")):
            obj.hide_render = True
        elif nm.startswith("Ceiling"):
            obj.hide_render = False

    cam_obj = scene.camera or bpy.data.objects.new("WorkbenchCam", bpy.data.cameras.new("WorkbenchCam"))
    if cam_obj.name not in scene.collection.objects:
        scene.collection.objects.link(cam_obj)
    scene.camera = cam_obj
    cam = cam_obj.data
    cam.sensor_width, cam.shift_x, cam.shift_y = 36.0, 0.0, 0.0

    for v in job["views"]:
        cam.type = str(v["cam_type"])
        if cam.type == "ORTHO":
            cam.ortho_scale = float(v["ortho_scale"])
        else:
            cam.lens = float(v["lens_mm"])
        cam_obj.location = Vector(v["eye_m"])
        cam_obj.rotation_euler = Vector(v["look_dir"]).to_track_quat("-Z", "Y").to_euler()
        cam.clip_start, cam.clip_end = float(v["clip_start"]), float(v["clip_end"])
        scene.render.filepath = str(v["out_png"])
        bpy.ops.render.render(write_still=True)


if __name__ == "__main__":
    argv = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else sys.argv[1:]
    _run_inside_blender(Path(argv[0]))
