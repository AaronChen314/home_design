"""Headless Blender full-floor builder (`blender -b -P build_floor.py -- scene.json out.blend`)."""

from __future__ import annotations

import json
import math
import subprocess
import sys
from pathlib import Path

from hd.assets.normalizer import find_blender_binary
from hd.spatial.solver import ResolvedScene, load_scene, solve_scene


def build_floor_via_blender(
    state_path: Path,
    out_blend: Path,
    *,
    script_only: bool = False,
) -> dict[str, object]:
    """Resolve scene JSON and invoke headless Blender to build walls, openings, and LOD200 items."""
    scene = solve_scene(load_scene(state_path))
    out_blend.parent.mkdir(parents=True, exist_ok=True)
    resolved_json = out_blend.with_suffix(".resolved.json")
    resolved_json.write_text(scene.model_dump_json(indent=2), encoding="utf-8")

    blender_bin = find_blender_binary()
    if script_only or blender_bin is None:
        return {
            "ok": True,
            "blender_executed": False,
            "blender_binary": blender_bin,
            "resolved_scene_json": str(resolved_json),
            "target_blend": str(out_blend),
            "command": f"blender -b -P {Path(__file__).resolve()} -- {resolved_json} {out_blend}",
        }

    log_dir = state_path.parent / ".hd_logs"
    log_dir.mkdir(parents=True, exist_ok=True)
    proc = subprocess.run(
        [blender_bin, "-b", "-P", str(Path(__file__).resolve()), "--", str(resolved_json), str(out_blend)],
        capture_output=True,
        text=True,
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
        "item_count": len(scene.items),
    }


def _hex_to_rgba(hex_color: str) -> tuple[float, float, float, float]:
    clean = hex_color.lstrip("#")
    if len(clean) != 6:
        return (0.9, 0.88, 0.84, 1.0)
    r = int(clean[0:2], 16) / 255.0
    g = int(clean[2:4], 16) / 255.0
    b = int(clean[4:6], 16) / 255.0
    return (r, g, b, 1.0)


def _bpy_execute_build(resolved_json: Path, out_blend: Path) -> None:
    """Run inside Blender Python (`bpy`) to construct the entire floor scene."""
    import bpy  # type: ignore[import-not-found]
    import bmesh  # type: ignore[import-not-found]

    data = json.loads(resolved_json.read_text(encoding="utf-8"))
    scene_model = ResolvedScene.model_validate(data)
    bpy.ops.wm.read_factory_settings(use_empty=True)

    wall_mat = bpy.data.materials.new("WallMat")
    wall_mat.use_nodes = True
    wall_mat.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = _hex_to_rgba(
        scene_model.variant.style.wall_color
    )
    floor_mat = bpy.data.materials.new("FloorMat")
    floor_mat.use_nodes = True
    floor_mat.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (0.68, 0.54, 0.38, 1.0)
    cab_mat = bpy.data.materials.new("CabinetWood")
    cab_mat.use_nodes = True
    cab_mat.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (0.42, 0.27, 0.16, 1.0)

    # Floor slab from outer_boundary
    mesh = bpy.data.meshes.new("FloorSlab")
    bm = bmesh.new()
    verts = [bm.verts.new((pt[0] / 1000.0, pt[1] / 1000.0, 0.0)) for pt in scene_model.base_shell.outer_boundary]
    bm.faces.new(verts)
    bm.to_mesh(mesh)
    bm.free()
    floor_obj = bpy.data.objects.new("FloorSlab", mesh)
    floor_obj.data.materials.append(floor_mat)
    bpy.context.collection.objects.link(floor_obj)

    # Build walls and cut openings via boolean modifiers
    openings_by_wall: dict[str, list[dict[str, object]]] = {}
    for op in data["active_openings"]:
        openings_by_wall.setdefault(op["wall_id"], []).append(op)

    for wall in scene_model.active_walls:
        dx = (wall.end[0] - wall.start[0]) / 1000.0
        dy = (wall.end[1] - wall.start[1]) / 1000.0
        length_m = math.hypot(dx, dy)
        thick_m = wall.thickness_mm / 1000.0
        height_m = wall.height_mm / 1000.0
        cx = (wall.start[0] + wall.end[0]) / 2000.0
        cy = (wall.start[1] + wall.end[1]) / 2000.0
        ang = math.atan2(dy, dx)

        bpy.ops.mesh.primitive_cube_add(size=1.0, location=(cx, cy, height_m / 2.0))
        wobj = bpy.context.active_object
        wobj.name = f"Wall_{wall.id}"
        wobj.scale = (length_m, thick_m, height_m)
        wobj.rotation_euler = (0.0, 0.0, ang)
        wobj.data.materials.append(wall_mat)

        ux, uy = dx / length_m, dy / length_m
        for op in openings_by_wall.get(wall.id, []):
            ow = float(op["width_mm"]) / 1000.0
            oh = float(op["height_mm"]) / 1000.0
            oz = float(op["sill_mm"]) / 1000.0 + oh / 2.0
            os_m = (float(op["offset_mm"]) + float(op["width_mm"]) / 2.0) / 1000.0
            ox = wall.start[0] / 1000.0 + ux * os_m
            oy = wall.start[1] / 1000.0 + uy * os_m
            bpy.ops.mesh.primitive_cube_add(size=1.0, location=(ox, oy, oz))
            cutter = bpy.context.active_object
            cutter.name = f"Cut_{op['id']}"
            cutter.scale = (ow, thick_m + 0.05, oh)
            cutter.rotation_euler = (0.0, 0.0, ang)
            mod = wobj.modifiers.new(name=f"Bool_{op['id']}", type="BOOLEAN")
            mod.operation = "DIFFERENCE"
            mod.object = cutter
            bpy.context.view_layer.objects.active = wobj
            bpy.ops.object.modifier_apply(modifier=mod.name)
            bpy.data.objects.remove(cutter, do_unlink=True)

    # Build furniture / LOD200 cabinets
    for item in scene_model.items:
        tf = item.computed_transform
        if tf is None:
            continue
        w_m, d_m, h_m = (v / 1000.0 for v in item.size_mm)
        px, py, pz = tf.x_mm / 1000.0, tf.y_mm / 1000.0, tf.z_mm / 1000.0
        rot_z = math.radians(tf.rot_deg)

        if item.lod200 is not None:
            toe_m = item.lod200.toe_kick_mm / 1000.0
            body_h = max(0.1, h_m - toe_m)
            bpy.ops.mesh.primitive_cube_add(size=1.0, location=(px, py, pz + toe_m + body_h / 2.0))
            box_obj = bpy.context.active_object
            box_obj.name = f"Cabinet_{item.id}"
            box_obj.scale = (w_m, d_m, body_h)
            box_obj.rotation_euler = (0.0, 0.0, rot_z)
            box_obj.data.materials.append(cab_mat)
        else:
            bpy.ops.mesh.primitive_cube_add(size=1.0, location=(px, py, pz + h_m / 2.0))
            fobj = bpy.context.active_object
            fobj.name = f"Item_{item.id}"
            fobj.scale = (w_m, d_m, h_m)
            fobj.rotation_euler = (0.0, 0.0, rot_z)

    bpy.ops.wm.save_as_mainfile(filepath=str(out_blend.resolve()))


if __name__ == "__main__":
    if "--" in sys.argv:
        args = sys.argv[sys.argv.index("--") + 1 :]
        if len(args) != 2:
            raise SystemExit("Usage: blender -b -P build_floor.py -- <resolved_scene.json> <out.blend>")
        _bpy_execute_build(Path(args[0]), Path(args[1]))
