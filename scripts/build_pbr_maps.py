"""Standalone headless Blender PBR Normal & Roughness map synthesizer CLI.

Usage:
    uv run python scripts/build_pbr_maps.py <textures_dir> [--res 1536] [--strength 2.4] [--overwrite] [--script-only]
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT / "src") not in sys.path:
    sys.path.insert(0, str(REPO_ROOT / "src"))

from hd.assets.normalizer import find_blender_binary  # noqa: E402

IMAGE_EXTS = {".jpg", ".jpeg", ".png"}

BPY_PBR_SYNTH_SCRIPT = '''"""Headless Blender (`bpy` + `numpy`) periodic OpenGL normal & roughness synthesizer."""
from __future__ import annotations

import json
import sys
from pathlib import Path

import bpy  # type: ignore[import-not-found]
import numpy as np  # type: ignore[import-not-found]


def _save_jpg(arr_rgb: np.ndarray, out_path: Path, quality: int = 93) -> None:
    h, w, _ = arr_rgb.shape
    rgba = np.ones((h, w, 4), dtype=np.float32)
    rgba[:, :, :3] = np.clip(arr_rgb, 0.0, 1.0)
    scn = bpy.context.scene
    scn.render.image_settings.file_format = "JPEG"
    scn.render.image_settings.quality = quality
    img = bpy.data.images.new("_pbr_synth_out", width=w, height=h, alpha=False)
    img.pixels.foreach_set(rgba.ravel())
    img.save_render(filepath=str(out_path))
    bpy.data.images.remove(img)


def _run_job(job_path: Path) -> None:
    job = json.loads(job_path.read_text(encoding="utf-8"))
    target_res = int(job["res"])
    strength = float(job["strength"])

    bpy.ops.wm.read_factory_settings(use_empty=True)
    scn = bpy.context.scene
    scn.view_settings.view_transform = "Standard"
    if hasattr(scn.view_settings, "look"):
        looks = {e.identifier for e in scn.view_settings.bl_rna.properties["look"].enum_items}
        if "None" in looks:
            scn.view_settings.look = "None"
    scn.view_settings.exposure = 0.0

    gen_nor: list[str] = []
    gen_rgh: list[str] = []
    for task in job.get("tasks", []):
        src_img = bpy.data.images.load(str(task["source"]))
        ow, oh = max(1, int(src_img.size[0])), max(1, int(src_img.size[1]))
        if ow >= oh:
            tw, th = target_res, max(4, round(target_res * oh / ow))
        else:
            tw, th = max(4, round(target_res * ow / oh)), target_res
        if (ow, oh) != (tw, th):
            src_img.scale(tw, th)
        rgb = np.array(src_img.pixels[:], dtype=np.float32).reshape((th, tw, 4))[:, :, :3]
        bpy.data.images.remove(src_img)
        rgb = np.clip(rgb, 0.0, 1.0)

        lum = 0.2126 * rgb[:, :, 0] + 0.7152 * rgb[:, :, 1] + 0.0722 * rgb[:, :, 2]
        blur4 = 0.25 * (np.roll(lum, 1, axis=0) + np.roll(lum, -1, axis=0) + np.roll(lum, 1, axis=1) + np.roll(lum, -1, axis=1))
        hi_detail = lum - blur4
        height = np.clip(lum + hi_detail * 0.65, 0.0, 1.0)

        if task.get("nor_out"):
            dx = (np.roll(height, -1, axis=1) - np.roll(height, 1, axis=1)) * strength
            dy = (np.roll(height, -1, axis=0) - np.roll(height, 1, axis=0)) * strength
            nx, ny, nz = -dx, -dy, np.ones_like(height)
            inv = 1.0 / np.maximum(1e-6, np.sqrt(nx * nx + ny * ny + nz * nz))
            nor_rgb = np.stack([(nx * inv) * 0.5 + 0.5, (ny * inv) * 0.5 + 0.5, (nz * inv) * 0.5 + 0.5], axis=-1)
            nor_p = Path(str(task["nor_out"]))
            _save_jpg(nor_rgb, nor_p)
            gen_nor.append(nor_p.name)

        if task.get("rough_out"):
            std = max(0.04, float(lum.std()))
            norm_dev = (lum - float(lum.mean())) / (2.5 * std)
            rough = np.clip(0.46 - norm_dev * 0.22 + np.abs(hi_detail) * 0.18, 0.12, 0.88)
            rgh_p = Path(str(task["rough_out"]))
            _save_jpg(np.repeat(rough[:, :, None], 3, axis=-1), rgh_p)
            gen_rgh.append(rgh_p.name)

    Path(str(job["result_json"])).write_text(
        json.dumps({"generated_normals": gen_nor, "generated_roughness": gen_rgh}, indent=2),
        encoding="utf-8",
    )


if __name__ == "__main__":
    argv = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else []
    if len(argv) != 1:
        raise SystemExit("Usage: blender -b -P bpy_build_pbr_maps.py -- <pbr_maps_job.json>")
    _run_job(Path(argv[0]))
'''


def build_pbr_maps(
    textures_dir: Path, *, res: int = 1536, strength: float = 2.4, overwrite: bool = False, script_only: bool = False
) -> dict[str, object]:
    """Scan `textures_dir` for BaseColor images and synthesize `<stem>_nor.jpg` & `<stem>_rough.jpg`."""
    tex_dir = textures_dir.resolve()
    if not tex_dir.is_dir():
        raise FileNotFoundError(f"Textures directory not found: {tex_dir}")
    if res < 8:
        raise ValueError(f"--res must be >= 8, got {res}")
    if strength <= 0.0:
        raise ValueError(f"--strength must be > 0.0, got {strength}")

    base_files = sorted(
        p for p in tex_dir.iterdir()
        if p.is_file() and not p.name.startswith(".") and p.suffix.lower() in IMAGE_EXTS and not p.stem.lower().endswith(("_nor", "_rough"))
    )
    skipped_existing: list[str] = []
    planned_normals: list[str] = []
    planned_roughness: list[str] = []
    tasks: list[dict[str, object]] = []
    for src in base_files:
        nor_p = tex_dir / f"{src.stem}_nor.jpg"
        rgh_p = tex_dir / f"{src.stem}_rough.jpg"
        need_nor = overwrite or not nor_p.is_file()
        need_rgh = overwrite or not rgh_p.is_file()
        if not need_nor:
            skipped_existing.append(nor_p.name)
        else:
            planned_normals.append(nor_p.name)
        if not need_rgh:
            skipped_existing.append(rgh_p.name)
        else:
            planned_roughness.append(rgh_p.name)
        if need_nor or need_rgh:
            tasks.append({
                "source": str(src),
                "nor_out": str(nor_p) if need_nor else None,
                "rough_out": str(rgh_p) if need_rgh else None,
            })

    log_dir = tex_dir / ".hd_logs"
    log_dir.mkdir(parents=True, exist_ok=True)
    script_path = log_dir / "bpy_build_pbr_maps.py"
    job_path = log_dir / "pbr_maps_job.json"
    result_path = log_dir / "pbr_maps_result.json"
    script_path.write_text(BPY_PBR_SYNTH_SCRIPT, encoding="utf-8")
    job_path.write_text(
        json.dumps({"res": int(res), "strength": float(strength), "result_json": str(result_path), "tasks": tasks}, indent=2),
        encoding="utf-8",
    )

    blender_bin = find_blender_binary()
    if script_only or blender_bin is None or not tasks:
        return {
            "ok": True,
            "textures_dir": str(tex_dir),
            "base_color_count": len(base_files),
            "blender_executed": False,
            "script_path": str(script_path),
            "job_json": str(job_path),
            "planned_normals": planned_normals,
            "planned_roughness": planned_roughness,
            "generated_normals": [],
            "generated_roughness": [],
            "skipped_existing": skipped_existing,
        }

    proc = subprocess.run(
        [blender_bin, "-b", "--factory-startup", "--python-exit-code", "1", "-P", str(script_path), "--", str(job_path)],
        capture_output=True, text=True, encoding="utf-8", errors="replace",
    )
    log_file = log_dir / "build_pbr_maps.log"
    log_file.write_text(f"rc={proc.returncode}\nSTDOUT:\n{proc.stdout}\nSTDERR:\n{proc.stderr}\n", encoding="utf-8")
    if proc.returncode != 0:
        raise RuntimeError(f"Headless Blender PBR map synthesis failed (rc={proc.returncode}); see {log_file}")
    res_doc = json.loads(result_path.read_text(encoding="utf-8"))
    return {
        "ok": True,
        "textures_dir": str(tex_dir),
        "base_color_count": len(base_files),
        "blender_executed": True,
        "generated_normals": list(res_doc.get("generated_normals", [])),
        "generated_roughness": list(res_doc.get("generated_roughness", [])),
        "skipped_existing": skipped_existing,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Synthesize periodic OpenGL normal (*_nor.jpg) & roughness (*_rough.jpg) PBR maps via headless Blender.")
    parser.add_argument("textures_dir", type=Path, help="Directory containing BaseColor *.jpg / *.png textures.")
    parser.add_argument("--res", type=int, default=1536, help="Target map max edge resolution in pixels (default: 1536).")
    parser.add_argument("--strength", type=float, default=2.4, help="OpenGL normal map gradient strength (default: 2.4).")
    parser.add_argument("--overwrite", action="store_true", help="Regenerate maps even when *_nor.jpg / *_rough.jpg already exist.")
    parser.add_argument("--script-only", action="store_true", help="Emit Blender worker script & job JSON without launching Blender.")
    args = parser.parse_args(argv)
    summary = build_pbr_maps(args.textures_dir, res=args.res, strength=args.strength, overwrite=args.overwrite, script_only=args.script_only)
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
