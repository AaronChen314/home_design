"""SketchUp bridge exporter: 4-level grouped Blender PBR DAE+GLB or fast Sculta white-model DAE+GLB + Ruby."""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path

from hd.assets.normalizer import find_blender_binary
from hd.blender.build_floor import build_floor_via_blender
from hd.blender.sculta_floor import run_sculta_floor_clay
from hd.exporters.sculta_dae import export_clay_dae_and_hierarchy
from hd.exporters.skp_ruby import DESIGNER_SKP_LAYERS, write_skp_ruby_bridge
from hd.spatial.solver import ResolvedScene

BPY_SKP_PATH = Path(__file__).resolve().parent.parent / "blender" / "bpy_skp.py"
_MILLWORK_SYMS = {
    "feature_wall", "sill", "sink_cabinet", "cooktop_cabinet", "fireplace", "screen",
    "tatami", "open_shelf", "wall_cabinet", "hood_wall_cab", "study_wall_cab",
    "tatami_wardrobe", "integrated_study_desk",
}


def find_sketchup_binary() -> str | None:
    """Locate SketchUp Desktop binary across env override, PATH, macOS, and Windows."""
    env_bin = os.environ.get("HD_SKETCHUP_BIN")
    if env_bin and Path(env_bin).exists():
        return str(Path(env_bin).resolve())
    for name in ("SketchUp", "sketchup"):
        found = shutil.which(name)
        if found:
            return found
    if sys.platform == "darwin":
        for root in (Path("/Applications"), Path.home() / "Applications"):
            if not root.exists():
                continue
            for app_bin in sorted(root.glob("SketchUp*/SketchUp.app/Contents/MacOS/SketchUp"), reverse=True):
                if app_bin.exists():
                    return str(app_bin)
            direct = root / "SketchUp.app/Contents/MacOS/SketchUp"
            if direct.exists():
                return str(direct)
    elif sys.platform == "win32":
        for env_key in ("ProgramFiles", "ProgramFiles(x86)"):
            base = os.environ.get(env_key)
            if base and (Path(base) / "SketchUp").exists():
                for exe in sorted((Path(base) / "SketchUp").glob("SketchUp */SketchUp.exe"), reverse=True):
                    if exe.exists():
                        return str(exe)
    return None


def launch_sketchup(skp_bin: str, rb_path: Path, skp_path: Path, state_path: Path) -> str:
    """Launch SketchUp Desktop opening fresh .skp or auto-running import_to_skp.rb via -RubyStartup."""
    fresh_skp = skp_path.exists() and skp_path.stat().st_mtime >= state_path.stat().st_mtime
    mode = "open_skp" if fresh_skp else "ruby_startup"
    if sys.platform == "darwin" and ".app/Contents/MacOS/" in skp_bin:
        app_bundle = skp_bin.split(".app/Contents/MacOS/")[0] + ".app"
        cmd = ["open", "-a", app_bundle, str(skp_path.resolve())] if fresh_skp else ["open", "-a", app_bundle, "--args", "-RubyStartup", str(rb_path.resolve())]
    else:
        cmd = [skp_bin, str(skp_path.resolve())] if fresh_skp else [skp_bin, "-RubyStartup", str(rb_path.resolve())]
    subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
    return mode


def export_skp_bridge(
    scene: ResolvedScene,
    out_dir: Path,
    *,
    prefer_blender: bool = True,
    open_skp: bool = False,
    engine: str = "auto",
) -> dict[str, object]:
    """Export 4-level grouped .dae/.glb (Blender PBR or fast Sculta architectural clay) + SketchUp Ruby bridge."""
    if engine not in {"auto", "sculta", "blender"}:
        raise ValueError(f"Unsupported SKP export engine '{engine}'; expected 'auto', 'sculta', or 'blender'")
    out_dir.mkdir(parents=True, exist_ok=True)
    vid = scene.variant.variant_id
    dae_path = out_dir / f"{vid}_model.dae"
    glb_path = out_dir / f"{vid}_model.glb"
    hier_path = out_dir / f"{vid}_hierarchy.json"
    skp_path = out_dir / f"{vid}_model.skp"
    rb_path = out_dir / "import_to_skp.rb"

    millwork_ids = [it.id for it in scene.items if it.category in {"wardrobe", "cabinet"} or it.lod200 is not None or it.symbol in _MILLWORK_SYMS]
    decor_ids = [it.id for it in scene.items if it.symbol in {"curtain", "sheer"}]

    use_blender = (engine != "sculta") and prefer_blender
    blender_bin = find_blender_binary() if use_blender else None
    full_3d = False
    sculta_info: dict[str, object] | None = None

    if blender_bin is not None:
        blend_path = out_dir / "scene.blend"
        if not blend_path.exists() or blend_path.stat().st_mtime < scene.state_path.stat().st_mtime:
            build_floor_via_blender(scene.state_path, blend_path)
        item_ids = ",".join(it.id for it in scene.items)
        mw_csv, dc_csv = ",".join(millwork_ids), ",".join(decor_ids)
        proc = subprocess.run(
            [blender_bin, "-b", "--python-exit-code", "1", str(blend_path), "-P", str(BPY_SKP_PATH), "--", str(dae_path), str(glb_path), item_ids, mw_csv, dc_csv, str(hier_path)],
            capture_output=True, text=True, encoding="utf-8", errors="replace",
        )
        log_dir = out_dir / ".hd_logs"
        log_dir.mkdir(parents=True, exist_ok=True)
        (log_dir / "blender_skp.log").write_text(f"rc={proc.returncode}\nSTDOUT:\n{proc.stdout}\nSTDERR:\n{proc.stderr}\n", encoding="utf-8")
        if proc.returncode != 0:
            raise RuntimeError(f"Blender SKP export failed (rc={proc.returncode}); see {log_dir / 'blender_skp.log'}")
        full_3d = True
        comp_count = dae_path.read_text(encoding="utf-8").count("<instance_geometry ")
        engine_used = "blender"
    else:
        _, clay_parts, sculta_info = run_sculta_floor_clay(
            scene.state_path, out_dir, include_ceilings=True, script_only=(engine != "sculta"),
        )
        comp_count = export_clay_dae_and_hierarchy(scene, dae_path, hier_path, parts=clay_parts, include_ceilings=True)
        if sculta_info.get("sculta_executed") and Path(str(sculta_info["glb_path"])).is_file():
            glb_path = Path(str(sculta_info["glb_path"]))
        engine_used = "sculta"

    cam_cnt = write_skp_ruby_bridge(scene, dae_path, hier_path, skp_path, rb_path, millwork_ids, decor_ids)
    skp_bin = find_sketchup_binary()
    launch_mode = launch_sketchup(skp_bin, rb_path, skp_path, scene.state_path) if (open_skp and skp_bin) else None
    return {
        "engine_used": engine_used,
        "dae_path": str(dae_path),
        "glb_path": str(glb_path) if glb_path.exists() else None,
        "floor_sculta": sculta_info["floor_sculta"] if sculta_info else None,
        "hierarchy_json": str(hier_path),
        "skp_ruby_bridge": str(rb_path),
        "target_skp_path": str(skp_path),
        "full_3d_exported": full_3d,
        "camera_page_count": cam_cnt,
        "quad_component_count": comp_count,
        "sketchup_bin": skp_bin,
        "sketchup_launched": launch_mode is not None,
        "sketchup_launch_mode": launch_mode,
        "designer_layers": list(DESIGNER_SKP_LAYERS),
    }
