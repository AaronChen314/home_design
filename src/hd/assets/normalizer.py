"""3D asset normalization manifest and headless Blender prep script generator."""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path


def find_blender_binary() -> str | None:
    """Locate Blender binary on PATH or standard macOS/Linux install paths."""
    found = shutil.which("blender")
    if found:
        return found
    mac_bin = Path("/Applications/Blender.app/Contents/MacOS/Blender")
    return str(mac_bin) if mac_bin.exists() else None


def parse_size_mm(raw: str) -> tuple[float, float, float]:
    """Parse 'W,D,H' string in millimeters into a validated 3-tuple."""
    parts = [p.strip() for p in raw.split(",")]
    if len(parts) != 3:
        raise ValueError(f"Expected 'W,D,H' in mm, got '{raw}'")
    w, d, h = (float(parts[0]), float(parts[1]), float(parts[2]))
    if w <= 0 or d <= 0 or h <= 0:
        raise ValueError(f"All asset dimensions must be > 0mm, got {(w, d, h)}")
    return (w, d, h)


def _render_norm_bpy_script(
    source_path: Path,
    out_glb: Path,
    size_mm: tuple[float, float, float],
    align_front_deg: float,
) -> str:
    w_m, d_m, h_m = (round(v / 1000.0, 4) for v in size_mm)
    return f'''"""Auto-generated Blender asset normalization script."""
import math
import bpy
from mathutils import Vector

bpy.ops.wm.read_factory_settings(use_empty=True)
ext = "{source_path.suffix.lower()}"
src = r"{source_path.resolve()}"
if ext in {{".glb", ".gltf"}}:
    bpy.ops.import_scene.gltf(filepath=src)
elif ext == ".obj":
    bpy.ops.wm.obj_import(filepath=src)
elif ext == ".fbx":
    bpy.ops.import_scene.fbx(filepath=src)
else:
    raise ValueError(f"Unsupported 3D asset extension for Blender import: {{ext}}")

meshes = [obj for obj in bpy.context.scene.objects if obj.type == "MESH"]
if not meshes:
    raise RuntimeError(f"No MESH objects imported from {{src}}")

bpy.ops.object.select_all(action="DESELECT")
for obj in meshes:
    obj.select_set(True)
bpy.context.view_layer.objects.active = meshes[0]
if len(meshes) > 1:
    bpy.ops.object.join()
root = bpy.context.view_layer.objects.active
root.rotation_euler[2] += math.radians({align_front_deg})
bpy.ops.object.transform_apply(location=False, rotation=True, scale=True)

bbox = [root.matrix_world @ Vector(corner) for corner in root.bound_box]
xs = [v.x for v in bbox]
ys = [v.y for v in bbox]
zs = [v.z for v in bbox]
cur_w = max(1e-6, max(xs) - min(xs))
cur_d = max(1e-6, max(ys) - min(ys))
cur_h = max(1e-6, max(zs) - min(zs))
root.scale = ({w_m} / cur_w, {d_m} / cur_d, {h_m} / cur_h)
bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)

bbox2 = [root.matrix_world @ Vector(corner) for corner in root.bound_box]
cx = (min(v.x for v in bbox2) + max(v.x for v in bbox2)) / 2.0
cy = (min(v.y for v in bbox2) + max(v.y for v in bbox2)) / 2.0
min_z = min(v.z for v in bbox2)
root.location = (root.location.x - cx, root.location.y - cy, root.location.z - min_z)
bpy.ops.object.transform_apply(location=True, rotation=False, scale=False)
bpy.ops.export_scene.gltf(filepath=r"{out_glb.resolve()}", export_format="GLB")
'''


def prep_asset(
    source_path: Path,
    asset_id: str,
    size_mm: tuple[float, float, float],
    out_dir: Path,
    align_front_deg: float = 0.0,
) -> dict[str, object]:
    """Create asset normalization manifest, Blender script, and run Blender if installed."""
    if not source_path.exists():
        raise FileNotFoundError(f"Asset source file not found: {source_path}")
    asset_dir = out_dir / asset_id
    asset_dir.mkdir(parents=True, exist_ok=True)
    out_glb = asset_dir / f"{asset_id}_norm.glb"
    script_path = asset_dir / "normalize_asset.py"
    script_path.write_text(
        _render_norm_bpy_script(source_path, out_glb, size_mm, align_front_deg),
        encoding="utf-8",
    )

    blender_bin = find_blender_binary()
    blender_executed = False
    if blender_bin and source_path.suffix.lower() in {".glb", ".gltf", ".obj", ".fbx"}:
        log_dir = out_dir / ".hd_logs"
        log_dir.mkdir(parents=True, exist_ok=True)
        proc = subprocess.run(
            [blender_bin, "-b", "-P", str(script_path)],
            capture_output=True,
            text=True,
        )
        (log_dir / f"asset_{asset_id}.log").write_text(
            f"rc={proc.returncode}\n{proc.stdout}\n{proc.stderr}\n", encoding="utf-8"
        )
        if proc.returncode != 0:
            raise RuntimeError(f"Blender asset normalization failed for '{asset_id}' (rc={proc.returncode})")
        blender_executed = True

    meta = {
        "asset_id": asset_id,
        "source_path": str(source_path.resolve()),
        "target_size_mm": list(size_mm),
        "align_front_deg": align_front_deg,
        "normalized_glb": str(out_glb),
        "script_path": str(script_path),
        "blender_executed": blender_executed,
    }
    meta_path = asset_dir / "meta.json"
    meta_path.write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    return {"ok": True, **meta, "meta_json": str(meta_path)}
