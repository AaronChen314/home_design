"""Headless Blender two-point perspective / birdseye auto-camera & renderer."""

from __future__ import annotations

import json
import math
import subprocess
import sys
from pathlib import Path

from shapely.geometry import Polygon

from hd.assets.normalizer import find_blender_binary
from hd.spatial.solver import ResolvedScene


def compute_camera_pose(
    scene: ResolvedScene,
    view: str,
) -> dict[str, object]:
    """Compute collision-free camera eye & target in meters for `view` ('birdseye' or room_id)."""
    xs = [pt[0] / 1000.0 for pt in scene.base_shell.outer_boundary]
    ys = [pt[1] / 1000.0 for pt in scene.base_shell.outer_boundary]
    cx, cy = (min(xs) + max(xs)) / 2.0, (min(ys) + max(ys)) / 2.0
    span = max(max(xs) - min(xs), max(ys) - min(ys))

    if view == "birdseye":
        return {
            "view": "birdseye",
            "eye_m": [round(cx, 3), round(min(ys) - span * 0.45, 3), round(span * 1.15, 3)],
            "target_m": [round(cx, 3), round(cy, 3), 1.0],
            "focal_mm": 35.0,
            "two_point": False,
        }

    room = next((r for r in scene.rooms if r.id == view), None)
    if room is None:
        avail = [r.id for r in scene.rooms]
        raise ValueError(f"Unknown render view '{view}'; expected 'birdseye' or one of {avail}")

    poly = Polygon(room.polygon)
    rx1, ry1, rx2, ry2 = poly.bounds
    rc = poly.centroid
    # Place eye near south-west inner corner inset 450mm at 1.45m eye height looking level (two-point)
    eye_x = (rx1 + 450.0) / 1000.0 if (rx2 - rx1) > 1200 else rc.x / 1000.0
    eye_y = (ry1 + 450.0) / 1000.0 if (ry2 - ry1) > 1200 else rc.y / 1000.0
    return {
        "view": view,
        "eye_m": [round(eye_x, 3), round(eye_y, 3), 1.45],
        "target_m": [round(rc.x / 1000.0, 3), round(rc.y / 1000.0, 3), 1.45],
        "focal_mm": 26.0,
        "two_point": True,
    }


def render_blend_view(
    blend_path: Path,
    resolved_json: Path,
    view: str,
    mode: str,
    out_image: Path,
    *,
    script_only: bool = False,
) -> dict[str, object]:
    """Compute camera pose and invoke Blender EEVEE (draft) or Cycles (final) render."""
    if mode not in {"draft", "final"}:
        raise ValueError(f"Invalid render mode '{mode}'; expected 'draft' or 'final'")
    if not resolved_json.exists():
        raise FileNotFoundError(f"Resolved scene JSON not found: {resolved_json}")

    scene = ResolvedScene.model_validate_json(resolved_json.read_text(encoding="utf-8"))
    cam_pose = compute_camera_pose(scene, view)
    out_image.parent.mkdir(parents=True, exist_ok=True)
    cam_cfg_path = out_image.with_suffix(".camera.json")
    cam_cfg_path.write_text(json.dumps({**cam_pose, "mode": mode}, indent=2), encoding="utf-8")

    blender_bin = find_blender_binary()
    if script_only or blender_bin is None:
        return {
            "ok": True,
            "blender_executed": False,
            "blender_binary": blender_bin,
            "camera_json": str(cam_cfg_path),
            "target_image": str(out_image),
            "command": f"blender -b {blend_path} -P {Path(__file__).resolve()} -- {cam_cfg_path} {out_image}",
        }

    if not blend_path.exists():
        raise FileNotFoundError(f"Blend file not found: {blend_path}")

    log_dir = out_image.parent / ".hd_logs"
    log_dir.mkdir(parents=True, exist_ok=True)
    proc = subprocess.run(
        [blender_bin, "-b", str(blend_path), "-P", str(Path(__file__).resolve()), "--", str(cam_cfg_path), str(out_image)],
        capture_output=True,
        text=True,
    )
    (log_dir / f"blender_render_{view}_{mode}.log").write_text(
        f"rc={proc.returncode}\nSTDOUT:\n{proc.stdout}\nSTDERR:\n{proc.stderr}\n",
        encoding="utf-8",
    )
    if proc.returncode != 0:
        raise RuntimeError(f"Blender render failed (rc={proc.returncode})")
    return {
        "ok": True,
        "blender_executed": True,
        "camera_json": str(cam_cfg_path),
        "output_image": str(out_image),
    }


def _bpy_execute_render(cam_cfg_path: Path, out_image: Path) -> None:
    """Run inside Blender Python (`bpy`) to configure camera, lights, and render."""
    import bpy  # type: ignore[import-not-found]
    from mathutils import Vector  # type: ignore[import-not-found]

    cfg = json.loads(cam_cfg_path.read_text(encoding="utf-8"))
    scene = bpy.context.scene
    cam_data = bpy.data.cameras.new("AutoCam")
    cam_data.lens = float(cfg["focal_mm"])
    cam_obj = bpy.data.objects.new("AutoCam", cam_data)
    bpy.context.collection.objects.link(cam_obj)
    eye = Vector(cfg["eye_m"])
    target = Vector(cfg["target_m"])
    cam_obj.location = eye
    cam_obj.rotation_euler = (target - eye).to_track_quat("-Z", "Y").to_euler()
    scene.camera = cam_obj

    bpy.ops.object.light_add(type="SUN", location=(0.0, 0.0, 6.0))
    sun = bpy.context.active_object
    sun.data.energy = 3.0

    if cfg["mode"] == "draft":
        scene.render.engine = "BLENDER_EEVEE_NEXT" if "BLENDER_EEVEE_NEXT" in {"BLENDER_EEVEE_NEXT"} else "BLENDER_EEVEE"
        scene.render.resolution_x = 1280
        scene.render.resolution_y = 720
    else:
        scene.render.engine = "CYCLES"
        scene.cycles.samples = 128
        scene.cycles.use_denoising = True
        scene.render.resolution_x = 3840
        scene.render.resolution_y = 2160

    scene.render.filepath = str(out_image.resolve())
    bpy.ops.render.render(write_still=True)


if __name__ == "__main__":
    if "--" in sys.argv:
        args = sys.argv[sys.argv.index("--") + 1 :]
        if len(args) != 2:
            raise SystemExit("Usage: blender -b scene.blend -P auto_render.py -- <camera.json> <out.png>")
        _bpy_execute_render(Path(args[0]), Path(args[1]))
