"""Full-frame inside-room human eye-level Blender Workbench suite (`--stage inroom`).

Stands at human eye height (`z=1.42m`, 20-22mm architectural 2-point perspective) and automatically peels/hides
only obstructing back walls, attached trims/switches/rails, and camera-side adjacent-room meshes (zero slicing!).
"""

from __future__ import annotations

import json
import re
import subprocess
import sys
from pathlib import Path


def _poly_area_m2(poly: list[list[float]]) -> float:
    if len(poly) < 3:
        return 0.0
    s = sum(poly[i][0] * poly[(i + 1) % len(poly)][1] - poly[(i + 1) % len(poly)][0] * poly[i][1] for i in range(len(poly)))
    return abs(s) * 0.5 / 1e6


def plan_inroom_views(rooms_raw: list[dict[str, object]], out_dir: Path, ceil_h_m: float = 2.7) -> list[dict[str, object]]:
    """Plan 2 natural full-frame human eye-level perspectives per room (no white borders, no sliced furniture)."""
    views: list[dict[str, object]] = []
    eye_z = min(1.42, ceil_h_m * 0.54)
    for idx, room in enumerate(rooms_raw, start=1):
        rid, rname = str(room["id"]), str(room.get("name") or room["id"])
        poly = [[round(float(p[0]) / 1000.0, 4), round(float(p[1]) / 1000.0, 4)] for p in room["polygon"]]  # type: ignore[union-attr]
        xs, ys = [p[0] for p in poly], [p[1] for p in poly]
        x0, x1, y0, y1 = min(xs), max(xs), min(ys), max(ys)
        cx, cy, dx, dy = (x0 + x1) / 2.0, (y0 + y1) / 2.0, max(0.5, x1 - x0), max(0.5, y1 - y0)

        if min(dx, dy) < 2.2:
            if dy >= dx:
                shots = [
                    ("V1_walk", [cx, y0 - 0.75, eye_z], [cx + 0.10, y1, eye_z], 20.0),
                    ("V2_wide", [x0 - 1.35, cy - 0.30, eye_z], [x1, cy + 0.20, eye_z], 20.0),
                ]
            else:
                shots = [
                    ("V1_walk", [x0 - 0.75, cy, eye_z], [x1, cy + 0.10, eye_z], 20.0),
                    ("V2_wide", [cx - 0.30, y0 - 1.35, eye_z], [cx + 0.20, y1, eye_z], 20.0),
                ]
        else:
            d1x, d1y = cx - (x0 + 0.25), cy - (y0 + 0.25)
            l1 = (d1x * d1x + d1y * d1y) ** 0.5 or 1.0
            d2x, d2y = cx - (x1 - 0.25), cy - (y1 - 0.25)
            l2 = (d2x * d2x + d2y * d2y) ** 0.5 or 1.0
            shots = [
                ("V1_cornerA", [x0 + 0.25 - d1x / l1 * 0.65, y0 + 0.25 - d1y / l1 * 0.65, eye_z], [cx, cy, eye_z], 21.0),
                ("V2_cornerB", [x1 - 0.25 - d2x / l2 * 0.65, y1 - 0.25 - d2y / l2 * 0.65, eye_z], [cx, cy, eye_z], 21.0),
            ]
        for tag, eye, tgt, lens in shots:
            slug = f"in_{idx:02d}_{rid}_{tag}"
            views.append({
                "slug": slug, "room_id": rid, "label": f"{rname} ({tag})", "kind": "inroom",
                "eye_m": [round(v, 3) for v in eye], "target_m": [round(v, 3) for v in tgt], "lens_mm": lens,
                "room_poly_m": poly, "room_bbox_m": [round(x0, 3), round(y0, 3), round(x1, 3), round(y1, 3)],
                "out_png": str((out_dir / f"{slug}.png").resolve()),
            })
    return views


def run_inroom_workbench_suite(state_path: Path, out_dir: Path, *, rooms: list[str] | None = None, script_only: bool = False) -> dict[str, object]:
    """Run headless Blender Workbench `inroom` full-frame eye-level suite with automatic back-wall obstruction hiding."""
    from hd.assets.normalizer import find_blender_binary
    from hd.blender.build_floor import build_floor_via_blender
    from hd.spatial.solver import load_scene, solve_scene

    if not state_path.is_file():
        raise FileNotFoundError(f"Variant state file not found: {state_path}")
    scene = solve_scene(load_scene(state_path))
    room_map = {r.id: r for r in scene.rooms}
    if rooms is not None:
        if unknown := [r for r in rooms if r not in room_map]:
            raise ValueError(f"Unknown room_ids {unknown}; available: {list(room_map)}")
        target = [room_map[r] for r in dict.fromkeys(rooms)]
    else:
        target = [r for r in scene.rooms if _poly_area_m2(r.polygon) >= 1.2]

    out_dir = out_dir.resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    rooms_raw = [{"id": r.id, "name": r.name, "polygon": r.polygon} for r in target]
    views = plan_inroom_views(rooms_raw, out_dir, float(scene.base_shell.ceiling_height_mm) / 1000.0)

    blend_path = out_dir / "scene.blend"
    sibling = state_path.parent / "renders_clay" / "scene.blend"
    if not blend_path.is_file() and sibling.is_file() and sibling.stat().st_mtime >= state_path.stat().st_mtime:
        blend_path = sibling

    job_path = out_dir / "inroom_job.json"
    job_path.write_text(json.dumps({"stage": "inroom", "res_x": 1440, "res_y": 900, "views": views}, ensure_ascii=False, indent=2), encoding="utf-8")

    blender_bin = find_blender_binary()
    summary: dict[str, object] = {
        "ok": True, "engine": "blender_workbench", "stage": "inroom", "blender_executed": False,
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
    (log_dir / "render_inroom.log").write_text(f"rc={proc.returncode}\nSTDOUT:\n{proc.stdout}\nSTDERR:\n{proc.stderr}\n", encoding="utf-8")
    if proc.returncode != 0:
        raise RuntimeError(f"Blender Workbench 'inroom' failed (rc={proc.returncode}); see {log_dir / 'render_inroom.log'}")
    summary["blender_executed"] = True
    return summary


def _pt_in_poly_xy(x: float, y: float, poly: list[list[float]]) -> bool:
    inside, n = False, len(poly)
    for i in range(n):
        x1, y1 = poly[i]
        x2, y2 = poly[(i + 1) % n]
        if ((y1 > y) != (y2 > y)) and (x < (x2 - x1) * (y - y1) / (y2 - y1 + 1e-12) + x1):
            inside = not inside
    return inside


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
    sh.cavity_ridge_factor, sh.cavity_valley_factor = 0.85, 1.15
    sh.curvature_ridge_factor, sh.curvature_valley_factor = 0.65, 0.85
    sh.show_shadows, sh.shadow_intensity = True, 0.25
    sh.show_object_outline, sh.object_outline_color, sh.show_backface_culling = True, (0.18, 0.17, 0.16), False
    if scene.world is None:
        scene.world = bpy.data.worlds.new("InRoomWorld")
    scene.world.color = (0.94, 0.94, 0.93)
    scene.view_settings.view_transform, scene.view_settings.exposure = "Standard", 0.0

    id_re = re.compile(r"(?:it|op)_[A-Za-z0-9_]+")
    base_hidden: set[str] = set()
    obj_bboxes: dict[str, tuple[float, float, float, float]] = {}
    for obj in bpy.data.objects:
        nm = obj.name
        if nm.startswith(("GoboCanopy", "WinPortal", "Portal", "Backdrop")) or any(k in nm for k in ("Glass", "WindowGlass", "Shower_Glass")):
            obj.hide_render = obj.hide_viewport = True
            base_hidden.add(nm)
        elif obj.type == "MESH":
            wpts = [obj.matrix_world @ Vector(c) for c in obj.bound_box]
            obj_bboxes[nm] = (min(p.x for p in wpts), min(p.y for p in wpts), max(p.x for p in wpts), max(p.y for p in wpts))

    cam_obj = scene.camera or bpy.data.objects.new("InRoomCam", bpy.data.cameras.new("InRoomCam"))
    if cam_obj.name not in scene.collection.objects:
        scene.collection.objects.link(cam_obj)
    scene.camera = cam_obj
    cam = cam_obj.data
    cam.type, cam.sensor_width, cam.shift_x, cam.shift_y, cam.clip_start, cam.clip_end = "PERSP", 36.0, 0.0, 0.0, 0.05, 30.0

    for v in job["views"]:
        eye, tgt = Vector(v["eye_m"]), Vector(v["target_m"])
        fwd = (tgt - eye)
        fwd.z = 0.0
        fwd.normalize()
        right, up = fwd.cross(Vector((0.0, 0.0, 1.0))).normalized(), Vector((0.0, 0.0, 1.0))
        poly, (x0, y0, x1, y1) = v["room_poly_m"], v["room_bbox_m"]
        e2, f2 = Vector((eye.x, eye.y)), Vector((fwd.x, fwd.y))
        room_enter_d = min((Vector((p[0], p[1])) - e2).dot(f2) for p in poly)

        hidden: set[object] = set()
        for obj in bpy.data.objects:
            if obj.name in base_hidden or obj.type != "MESH":
                continue
            obj.hide_render = obj.hide_viewport = False
            if obj.name.startswith(("Ceiling", "Floor")):
                continue
            bx0, by0, bx1, by1 = obj_bboxes[obj.name]
            ocx, ocy = (bx0 + bx1) / 2.0, (by0 + by1) / 2.0
            c_proj = (Vector((ocx, ocy)) - e2).dot(f2)
            # Pre-hide any non-room object sitting on the camera side BEFORE entering the room polygon
            if c_proj <= max(0.20, room_enter_d + 0.10) and not _pt_in_poly_xy(ocx, ocy, poly):
                obj.hide_render = obj.hide_viewport = True
                hidden.add(obj)

        for _ in range(6):
            bpy.context.view_layer.update()
            deps = bpy.context.evaluated_depsgraph_get()
            to_hide: set[object] = set()
            for u in (-0.82, -0.55, -0.28, 0.0, 0.28, 0.55, 0.82):
                for vv in (-0.38, -0.19, 0.0, 0.19, 0.36):
                    hit, loc, _, _, obj, _ = scene.ray_cast(deps, eye, (fwd + right * u + up * vv).normalized(), distance=8.0)
                    if not hit or obj is None or obj.name in base_hidden or obj.name.startswith(("Ceiling", "Floor")):
                        continue
                    in_inner = _pt_in_poly_xy(loc.x, loc.y, poly) and (x0 + 0.16 < loc.x < x1 - 0.16) and (y0 + 0.16 < loc.y < y1 - 0.16)
                    if not in_inner and (loc - eye).length < 2.3:
                        to_hide.add(obj)
            if not to_hide:
                break
            for obj in to_hide:
                obj.hide_render = obj.hide_viewport = True
                hidden.add(obj)

        # Cascade-hide all sibling parts of any hidden item/opening (rails/handles/jambs) + switches/frames on hidden walls
        hidden_ids = {m.group(0) for o in hidden if (m := id_re.search(o.name))}
        wall_boxes = [obj_bboxes[o.name] for o in hidden if o.name.startswith("Wall") and o.name in obj_bboxes]
        for obj in bpy.data.objects:
            if obj.name in base_hidden or obj.type != "MESH" or obj.hide_render or obj.name.startswith(("Ceiling", "Floor")):
                continue
            m = id_re.search(obj.name)
            if m and m.group(0) in hidden_ids:
                obj.hide_render = obj.hide_viewport = True
                continue
            if obj.name.startswith(("Obs_Win", "Obs_Door", "Switch", "Socket", "Curtain", "Sheer", "Skirt", "Baseboard")):
                bx0, by0, bx1, by1 = obj_bboxes[obj.name]
                if any(bx1 >= wx0 - 0.15 and bx0 <= wx1 + 0.15 and by1 >= wy0 - 0.15 and by0 <= wy1 + 0.15 for wx0, wy0, wx1, wy1 in wall_boxes):
                    obj.hide_render = obj.hide_viewport = True

        cam_obj.location = eye
        cam_obj.rotation_euler = fwd.to_track_quat("-Z", "Y").to_euler()
        cam.lens = float(v["lens_mm"])
        scene.render.filepath = str(v["out_png"])
        bpy.ops.render.render(write_still=True)


if __name__ == "__main__":
    argv = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else sys.argv[1:]
    _run_inside_blender(Path(argv[0]))
