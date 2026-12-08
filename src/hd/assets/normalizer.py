"""3D asset normalization manifest and headless Blender prep/preview runner."""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

from hd.assets.bpy_norm_template import render_norm_bpy_script

SUPPORTED_ASSET_EXTS = {".glb", ".gltf", ".blend", ".obj", ".fbx"}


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
    preview_png: Path,
    size_mm: tuple[float, float, float],
    align_front_deg: float,
    preserve_xy_aspect: bool,
    max_faces: int,
    *,
    quad_preview_png: Path | None = None,
    hygiene_json: Path | None = None,
    out_blend: Path | None = None,
) -> str:
    """Backward-compatible wrapper around render_norm_bpy_script."""
    return render_norm_bpy_script(
        source_path,
        out_glb,
        preview_png,
        size_mm,
        align_front_deg,
        preserve_xy_aspect,
        max_faces,
        quad_preview_png=quad_preview_png,
        hygiene_json=hygiene_json,
        out_blend=out_blend,
    )


def prep_asset(
    source_path: Path,
    asset_id: str,
    size_mm: tuple[float, float, float],
    out_dir: Path,
    align_front_deg: float = 0.0,
    *,
    preserve_xy_aspect: bool = False,
    max_faces: int = 18000,
    save_blend: bool = False,
) -> dict[str, object]:
    """Normalize a 3D asset (.glb/.gltf/.blend/.obj/.fbx) with auto-hygiene & 2x2 quad preview."""
    if not source_path.exists():
        raise FileNotFoundError(f"Asset source file not found: {source_path}")
    if any(v <= 0 for v in size_mm):
        raise ValueError(f"All asset dimensions must be > 0mm, got {size_mm}")

    asset_dir = out_dir / asset_id
    asset_dir.mkdir(parents=True, exist_ok=True)
    out_glb = asset_dir / f"{asset_id}_norm.glb"
    out_blend = (asset_dir / f"{asset_id}_norm.blend") if save_blend else None
    preview_png = asset_dir / f"{asset_id}_preview.png"
    quad_preview_png = asset_dir / f"{asset_id}_quad_preview.png"
    hygiene_path = asset_dir / "hygiene_report.json"
    script_path = asset_dir / "normalize_asset.py"
    script_path.write_text(
        render_norm_bpy_script(
            source_path,
            out_glb,
            preview_png,
            size_mm,
            align_front_deg,
            preserve_xy_aspect,
            max_faces,
            quad_preview_png=quad_preview_png,
            hygiene_json=hygiene_path,
            out_blend=out_blend,
        ),
        encoding="utf-8",
    )

    blender_bin = find_blender_binary()
    blender_executed = False
    hygiene_report: dict[str, object] | None = None
    if blender_bin and source_path.suffix.lower() in SUPPORTED_ASSET_EXTS:
        log_dir = out_dir / ".hd_logs"
        log_dir.mkdir(parents=True, exist_ok=True)
        proc = subprocess.run(
            [blender_bin, "-b", "-P", str(script_path)],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
        (log_dir / f"asset_{asset_id}.log").write_text(
            f"rc={proc.returncode}\n{proc.stdout}\n{proc.stderr}\n",
            encoding="utf-8",
        )
        if proc.returncode != 0:
            raise RuntimeError(
                f"Blender asset normalization failed for '{asset_id}' (rc={proc.returncode})"
            )
        blender_executed = True
        if not hygiene_path.is_file():
            raise FileNotFoundError(f"Expected hygiene_report.json after Blender run: {hygiene_path}")
        hygiene_report = json.loads(hygiene_path.read_text(encoding="utf-8"))

    meta: dict[str, object] = {
        "asset_id": asset_id,
        "source_path": str(source_path.resolve()),
        "target_size_mm": [float(size_mm[0]), float(size_mm[1]), float(size_mm[2])],
        "align_front_deg": float(align_front_deg),
        "preserve_xy_aspect": bool(preserve_xy_aspect),
        "normalized_glb": str(out_glb),
        "normalized_blend": str(out_blend) if out_blend is not None else None,
        "preview_png": str(preview_png),
        "quad_preview_png": str(quad_preview_png),
        "script_path": str(script_path),
        "blender_executed": blender_executed,
        "hygiene_report": hygiene_report,
    }
    meta_path = asset_dir / "meta.json"
    meta_path.write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    return {"ok": True, **meta, "meta_json": str(meta_path)}
