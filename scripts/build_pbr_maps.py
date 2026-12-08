"""Standalone headless Blender PBR Normal, Roughness & 4K Library Map Synthesizer CLI.

Usage:
    uv run python scripts/build_pbr_maps.py <textures_dir> [--res 1536] [--strength 2.4] [--quality 85] [--overwrite] [--script-only]
    uv run python scripts/build_pbr_maps.py <textures_dir> --synthesize-library [--quality 85] [--only pearl_mosaic,vintage_rug]
"""

from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT / "src") not in sys.path:
    sys.path.insert(0, str(REPO_ROOT / "src"))

from hd.assets.normalizer import find_blender_binary  # noqa: E402

IMAGE_EXTS = {".jpg", ".jpeg", ".png"}

BPY_PBR_SYNTH_SCRIPT = '''"""Headless Blender (`bpy` + `numpy`) periodic OpenGL normal, roughness & 4K procedural PBR synthesizer."""
from __future__ import annotations

import json
import sys
from pathlib import Path

import bpy  # type: ignore[import-not-found]
import numpy as np  # type: ignore[import-not-found]


def _init_linear_scene() -> None:
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scn = bpy.context.scene
    scn.view_settings.view_transform = "Standard"
    if hasattr(scn.view_settings, "look"):
        looks = {e.identifier for e in scn.view_settings.bl_rna.properties["look"].enum_items}
        if "None" in looks:
            scn.view_settings.look = "None"
    scn.view_settings.exposure = 0.0


def _save_jpg(arr_rgb: np.ndarray, out_path: Path, quality: int = 85) -> None:
    if arr_rgb.ndim == 2:
        arr_rgb = np.repeat(arr_rgb[:, :, None], 3, axis=-1)
    h, w, _ = arr_rgb.shape
    rgba = np.ones((h, w, 4), dtype=np.float32)
    rgba[:, :, :3] = np.clip(arr_rgb, 0.0, 1.0)
    img = bpy.data.images.new("_pbr_synth_out", width=w, height=h, alpha=False, float_buffer=False)
    img.colorspace_settings.name = "Non-Color"
    img.pixels.foreach_set(rgba.ravel())
    img.file_format = "JPEG"
    img.save(filepath=str(out_path), quality=int(quality))
    bpy.data.images.remove(img)


def _load_rgb(path: Path, tw: int, th: int) -> np.ndarray:
    src_img = bpy.data.images.load(str(path))
    ow, oh = max(1, int(src_img.size[0])), max(1, int(src_img.size[1]))
    if (ow, oh) != (tw, th):
        src_img.scale(tw, th)
    rgb = np.array(src_img.pixels[:], dtype=np.float32).reshape((th, tw, 4))[:, :, :3].copy()
    bpy.data.images.remove(src_img)
    return np.clip(rgb, 0.0, 1.0)


def _fbm(
    rng: np.random.Generator,
    h: int,
    w: int,
    fx: float = 1.0,
    fy: float = 1.0,
    alpha: float = 1.85,
    min_freq: float = 1.0,
    max_freq: float | None = None,
) -> np.ndarray:
    ky = (np.fft.fftfreq(h) * h)[:, None].astype(np.float32)
    kx = (np.fft.rfftfreq(w) * w)[None, :].astype(np.float32)
    r2 = (kx / max(0.05, fx)) ** 2 + (ky / max(0.05, fy)) ** 2
    raw_r2 = kx * kx + ky * ky
    mask = raw_r2 >= (min_freq * min_freq)
    if max_freq is not None:
        mask = mask & (raw_r2 <= (max_freq * max_freq))
    amp = np.where(mask, 1.0 / np.power(1.0 + r2, alpha * 0.5), 0.0).astype(np.float32)
    spec = (rng.standard_normal(r2.shape).astype(np.float32) + 1j * rng.standard_normal(r2.shape).astype(np.float32)) * amp
    field = np.fft.irfft2(spec, s=(h, w)).astype(np.float32)
    field -= float(field.mean())
    return field / max(1e-6, float(field.std()))


def _warp(field: np.ndarray, dx_px: np.ndarray, dy_px: np.ndarray) -> np.ndarray:
    h, w = field.shape[:2]
    yy = (np.arange(h, dtype=np.float32)[:, None] + dy_px) % h
    xx = (np.arange(w, dtype=np.float32)[None, :] + dx_px) % w
    y0 = np.floor(yy).astype(np.int32)
    x0 = np.floor(xx).astype(np.int32)
    wy = (yy - y0).astype(np.float32)
    wx = (xx - x0).astype(np.float32)
    y0 %= h
    x0 %= w
    y1 = (y0 + 1) % h
    x1 = (x0 + 1) % w
    if field.ndim == 3:
        wx = wx[:, :, None]
        wy = wy[:, :, None]
    top = (1.0 - wx) * field[y0, x0] + wx * field[y0, x1]
    bot = (1.0 - wx) * field[y1, x0] + wx * field[y1, x1]
    return (1.0 - wy) * top + wy * bot


def _voronoi_periodic(
    rng: np.random.Generator,
    h: int,
    w: int,
    cells_y: int,
    cells_x: int,
    jitter: float = 0.82,
    u_ovr: np.ndarray | None = None,
    v_ovr: np.ndarray | None = None,
) -> tuple[np.ndarray, np.ndarray]:
    px = rng.uniform(0.5 - 0.5 * jitter, 0.5 + 0.5 * jitter, (cells_y, cells_x)).astype(np.float32)
    py = rng.uniform(0.5 - 0.5 * jitter, 0.5 + 0.5 * jitter, (cells_y, cells_x)).astype(np.float32)
    u = ((np.arange(w, dtype=np.float32)[None, :] / w) if u_ovr is None else (u_ovr % 1.0)) * cells_x
    v = ((np.arange(h, dtype=np.float32)[:, None] / h) if v_ovr is None else (v_ovr % 1.0)) * cells_y
    ix = np.floor(u).astype(np.int32)
    iy = np.floor(v).astype(np.int32)
    fx = (u - ix).astype(np.float32)
    fy = (v - iy).astype(np.float32)
    ix %= cells_x
    iy %= cells_y
    d1 = np.full((h, w), 1e9, dtype=np.float32)
    d2 = np.full((h, w), 1e9, dtype=np.float32)
    for oy in (-1, 0, 1):
        ny_idx = (iy + oy) % cells_y
        for ox in (-1, 0, 1):
            nx_idx = (ix + ox) % cells_x
            dx = ox + px[ny_idx, nx_idx] - fx
            dy = oy + py[ny_idx, nx_idx] - fy
            dist2 = dx * dx + dy * dy
            swap1 = dist2 < d1
            d2 = np.where(swap1, d1, np.minimum(d2, dist2))
            d1 = np.where(swap1, dist2, d1)
    return np.sqrt(np.maximum(0.0, d1)), np.sqrt(np.maximum(0.0, d2))


def _height_to_normal(
    height: np.ndarray,
    strength: float,
    extra_nx: np.ndarray | None = None,
    extra_ny: np.ndarray | None = None,
) -> np.ndarray:
    dx1 = np.roll(height, -1, axis=1) - np.roll(height, 1, axis=1)
    dy1 = np.roll(height, -1, axis=0) - np.roll(height, 1, axis=0)
    dx2 = (np.roll(height, -2, axis=1) - np.roll(height, 2, axis=1)) * 0.5
    dy2 = (np.roll(height, -2, axis=0) - np.roll(height, 2, axis=0)) * 0.5
    nx = -(0.68 * dx1 + 0.32 * dx2) * strength
    ny = -(0.68 * dy1 + 0.32 * dy2) * strength
    if extra_nx is not None:
        nx = nx + extra_nx
    if extra_ny is not None:
        ny = ny + extra_ny
    nz = np.ones_like(height, dtype=np.float32)
    inv = 1.0 / np.maximum(1e-6, np.sqrt(nx * nx + ny * ny + nz * nz))
    return np.stack([(nx * inv) * 0.5 + 0.5, (ny * inv) * 0.5 + 0.5, (nz * inv) * 0.5 + 0.5], axis=-1)


def _lerp_rgb(c0: tuple[float, float, float], c1: tuple[float, float, float], t: np.ndarray) -> np.ndarray:
    tc = np.clip(t, 0.0, 1.0)[:, :, None]
    a = np.array(c0, dtype=np.float32)[None, None, :]
    b = np.array(c1, dtype=np.float32)[None, None, :]
    return a * (1.0 - tc) + b * tc


def _smoothstep(e0: float, e1: float, x: np.ndarray) -> np.ndarray:
    denom = e1 - e0
    if abs(denom) < 1e-6:
        return (x >= e0).astype(np.float32)
    t = np.clip((x - e0) / denom, 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


def _synth_library(tex_dir: Path, quality: int, only_stems: set[str] | None = None) -> dict[str, list[str]]:
    gen_base: list[str] = []
    gen_nor: list[str] = []
    gen_rgh: list[str] = []

    def _want(stem: str) -> bool:
        return only_stems is None or stem in only_stems

    def _emit(stem: str, col: np.ndarray, nor: np.ndarray, rgh: np.ndarray) -> None:
        _save_jpg(col, tex_dir / f"{stem}.jpg", quality=quality)
        _save_jpg(nor, tex_dir / f"{stem}_nor.jpg", quality=max(68, quality - 13))
        _save_jpg(rgh, tex_dir / f"{stem}_rough.jpg", quality=max(68, quality - 13))
        gen_base.append(f"{stem}.jpg")
        gen_nor.append(f"{stem}_nor.jpg")
        gen_rgh.append(f"{stem}_rough.jpg")

    # 1. 4K Cream Boucle (4096x4096): multi-scale looped boucle yarn weave
    if _want("cream_boucle"):
        rng = np.random.default_rng(101)
        n = 4096
        u = np.arange(n, dtype=np.float32)[None, :] / n
        v = np.arange(n, dtype=np.float32)[:, None] / n
        wx = _fbm(rng, n, n, 1.0, 1.0, 2.05, 2.0, 28.0) * 0.0032
        wy = _fbm(rng, n, n, 1.0, 1.0, 2.05, 2.0, 28.0) * 0.0032
        uw, vw = u + wx, v + wy
        freq_w = 104.0 * 2.0 * np.pi
        warp_y = 0.5 + 0.5 * np.cos(uw * freq_w + 0.45 * np.sin(vw * freq_w * 0.5))
        weft_y = 0.5 + 0.5 * np.cos(vw * freq_w + 0.45 * np.sin(uw * freq_w * 0.5))
        weave = np.where(((np.floor(uw * 104.0) + np.floor(vw * 104.0)) % 2.0) < 0.5, warp_y * 0.75 + weft_y * 0.25, weft_y * 0.75 + warp_y * 0.25)
        d1_big, _ = _voronoi_periodic(rng, n, n, 136, 136, jitter=0.88, u_ovr=uw, v_ovr=vw)
        d1_mid, _ = _voronoi_periodic(rng, n, n, 272, 272, jitter=0.90, u_ovr=uw + 0.13, v_ovr=vw + 0.29)
        loops_big = np.clip(1.0 - (d1_big / 0.72) ** 1.65, 0.0, 1.0)
        loops_mid = np.clip(1.0 - (d1_mid / 0.68) ** 1.55, 0.0, 1.0)
        fuzz = _fbm(rng, n, n, 1.2, 1.2, 1.35, 90.0, 900.0)
        h_boucle = np.clip(0.30 * weave + 0.44 * loops_big + 0.20 * loops_mid + 0.06 * (0.5 + 0.22 * fuzz), 0.0, 1.0)
        fleck = _fbm(rng, n, n, 1.0, 1.0, 1.55, 12.0, 320.0)
        col_b = _lerp_rgb((0.79, 0.74, 0.67), (0.96, 0.935, 0.89), _smoothstep(0.10, 0.88, h_boucle))
        col_b = np.clip(col_b + fleck[:, :, None] * np.array([0.022, 0.020, 0.017], dtype=np.float32), 0.0, 1.0)
        nor_b = _height_to_normal(h_boucle, strength=6.8)
        rgh_b = np.clip(0.95 - 0.24 * h_boucle + 0.03 * fuzz, 0.68, 0.97)
        _emit("cream_boucle", col_b, nor_b, rgh_b)
        del col_b, nor_b, rgh_b, h_boucle, loops_big, loops_mid, weave

    # 2. 4K Pearl Mosaic -> Handmade Glazed Zellige Ceramic Wall Tile (4096x4096)
    if _want("pearl_mosaic"):
        rng = np.random.default_rng(202)
        n = 4096
        tiles = 8
        u = np.arange(n, dtype=np.float32)[None, :] / n
        v = np.arange(n, dtype=np.float32)[:, None] / n
        edge_wx = _fbm(rng, n, n, 1.0, 1.0, 2.25, 6.0, 56.0) * 0.0026
        edge_wy = _fbm(rng, n, n, 1.0, 1.0, 2.25, 6.0, 56.0) * 0.0026
        gu = (u + edge_wx) * tiles
        gv = (v + edge_wy) * tiles
        tx = np.floor(gu).astype(np.int32) % tiles
        ty = np.floor(gv).astype(np.int32) % tiles
        fu = gu - np.floor(gu)
        fv = gv - np.floor(gv)
        du = np.minimum(fu, 1.0 - fu)
        dv = np.minimum(fv, 1.0 - fv)
        grout_half = 0.015
        # Smooth C2 rounded cushion mask & pillow (no 45-deg pyramid corner miter!)
        mx = _smoothstep(grout_half, grout_half + 0.018, du)
        my = _smoothstep(grout_half, grout_half + 0.018, dv)
        tile_mask = mx * my
        px_c = _smoothstep(grout_half, 0.16, du)
        py_c = _smoothstep(grout_half, 0.16, dv)
        r2_center = (fu - 0.5) ** 2 + (fv - 0.5) ** 2
        dish_map = rng.uniform(-0.14, 0.18, (tiles, tiles)).astype(np.float32)[ty, tx]
        pillow = px_c * py_c * (1.0 - dish_map * (0.25 - np.minimum(0.25, r2_center)) * 2.2)
        # Organic handmade liquid glaze surface ripples
        ripple = (
            0.62 * _fbm(rng, n, n, 1.0, 1.0, 2.40, 12.0, 44.0)
            + 0.38 * _fbm(rng, n, n, 1.15, 0.88, 2.15, 24.0, 96.0)
        )
        grout_grain = _fbm(rng, n, n, 1.0, 1.0, 1.4, 120.0, 900.0)
        h_zellige = tile_mask * (0.72 * pillow + 0.055 * ripple + 0.18) + (1.0 - tile_mask) * (0.03 + 0.012 * grout_grain)
        # Per-tile random normal tilt (~5-8 deg) & subtle kiln variation
        tilt_ax = rng.uniform(-0.145, 0.145, (tiles, tiles)).astype(np.float32)
        tilt_ay = rng.uniform(-0.145, 0.145, (tiles, tiles)).astype(np.float32)
        kiln_warm = rng.uniform(-1.0, 1.0, (tiles, tiles)).astype(np.float32)
        kiln_val = rng.uniform(-0.036, 0.036, (tiles, tiles)).astype(np.float32)
        extra_nx = tilt_ax[ty, tx] * tile_mask
        extra_ny = tilt_ay[ty, tx] * tile_mask
        edge_d = np.minimum(du, dv)
        pool = _smoothstep(0.22, 0.022, edge_d) * tile_mask
        mottle = _fbm(rng, n, n, 1.0, 1.0, 2.05, 10.0, 72.0)
        base_tile = np.empty((n, n, 3), dtype=np.float32)
        kw = kiln_warm[ty, tx]
        kv = kiln_val[ty, tx]
        base_tile[:, :, 0] = 0.946 + kv + 0.016 * kw - 0.034 * pool + 0.012 * mottle
        base_tile[:, :, 1] = 0.926 + kv + 0.005 * kw - 0.036 * pool + 0.012 * mottle
        base_tile[:, :, 2] = 0.888 + kv - 0.016 * kw - 0.044 * pool + 0.010 * mottle
        grout_col = np.array([0.768, 0.735, 0.686], dtype=np.float32)[None, None, :] + grout_grain[:, :, None] * 0.016
        col_z = np.clip(base_tile * tile_mask[:, :, None] + grout_col * (1.0 - tile_mask[:, :, None]), 0.0, 1.0)
        nor_z = _height_to_normal(h_zellige, strength=4.6, extra_nx=extra_nx, extra_ny=extra_ny)
        glaze_rgh = np.clip(0.066 + 0.026 * pool + 0.014 * np.abs(mottle), 0.05, 0.11)
        rgh_z = tile_mask * glaze_rgh + (1.0 - tile_mask) * np.clip(0.78 + 0.03 * grout_grain, 0.74, 0.83)
        _emit("pearl_mosaic", col_z, nor_z, rgh_z)
        del col_z, nor_z, rgh_z, base_tile, h_zellige

    # 3. 4K Vintage Rug -> Sculpted High-Low Tufted Wool & Loop-Pile Botanical/Travertine Rug (4096x4096)
    if _want("vintage_rug"):
        rng = np.random.default_rng(303)
        n = 4096
        wx_r = _fbm(rng, n, n, 1.0, 1.0, 2.35, 1.0, 7.0) * (n * 0.11)
        wy_r = _fbm(rng, n, n, 1.0, 1.0, 2.35, 1.0, 7.0) * (n * 0.11)
        u = np.arange(n, dtype=np.float32)[None, :] / n
        v = np.arange(n, dtype=np.float32)[:, None] / n
        base_wave = 0.55 * _fbm(rng, n, n, 1.2, 0.85, 2.25, 2.0, 6.0) + 0.45 * np.sin((u * 2.0 + v * 1.0) * 2.0 * np.pi)
        pat_raw = _warp(base_wave, wx_r, wy_r)
        # Crisp carved botanical/travertine contour plateaus
        high_zone = _smoothstep(-0.10, -0.01, pat_raw)
        top_zone = _smoothstep(0.34, 0.43, pat_raw)
        carve_groove = _smoothstep(0.055, 0.008, np.abs(pat_raw + 0.055))
        macro_h = 0.14 + 0.52 * high_zone + 0.34 * top_zone - 0.10 * carve_groove
        d1_tuft, _ = _voronoi_periodic(rng, n, n, 340, 340, jitter=0.80)
        cut_tufts = np.clip(1.0 - (d1_tuft / 0.68) ** 1.6, 0.0, 1.0)
        loop_rows = (0.5 + 0.5 * np.cos(v * 310.0 * 2.0 * np.pi + 0.30 * _fbm(rng, n, n, 1.0, 1.0, 1.9, 6.0, 48.0))) * (
            0.62 + 0.38 * np.cos(u * 380.0 * 2.0 * np.pi)
        )
        fiber_micro = _fbm(rng, n, n, 1.0, 1.0, 1.35, 140.0, 1100.0)
        micro_pile = high_zone * (0.74 * cut_tufts + 0.26 * (0.5 + 0.25 * fiber_micro)) + (1.0 - high_zone) * loop_rows
        h_rug = np.clip(0.64 * macro_h + 0.28 * micro_pile + 0.08 * (0.5 + 0.24 * fiber_micro), 0.0, 1.0)
        c_low = _lerp_rgb((0.575, 0.508, 0.436), (0.675, 0.608, 0.528), loop_rows)
        c_mid = _lerp_rgb((0.745, 0.688, 0.610), (0.838, 0.788, 0.718), cut_tufts)
        c_top = _lerp_rgb((0.835, 0.790, 0.720), (0.918, 0.884, 0.826), cut_tufts)
        col_r = (
            c_low * (1.0 - high_zone)[:, :, None]
            + c_mid * (high_zone * (1.0 - top_zone))[:, :, None]
            + c_top * (high_zone * top_zone)[:, :, None]
        )
        col_r = col_r * (1.0 - 0.12 * carve_groove[:, :, None])
        heather = _fbm(rng, n, n, 1.0, 1.0, 1.5, 30.0, 500.0)
        col_r = np.clip(col_r + heather[:, :, None] * 0.022, 0.0, 1.0)
        nor_r = _height_to_normal(h_rug, strength=6.6)
        rgh_r = np.clip(0.93 - 0.16 * micro_pile - 0.05 * high_zone + 0.03 * fiber_micro, 0.71, 0.96)
        _emit("vintage_rug", col_r, nor_r, rgh_r)
        del col_r, nor_r, rgh_r, h_rug, cut_tufts, loop_rows

    # 4. 4K Basketweave Oak Parquet (4096x4096): 4x4 panels x 5 oak fingers + fine open vessel pores
    if _want("basketweave_parquet"):
        rng = np.random.default_rng(404)
        n = 4096
        u = np.arange(n, dtype=np.float32)[None, :] / n
        v = np.arange(n, dtype=np.float32)[:, None] / n
        bx = np.floor(u * 4.0).astype(np.int32) % 4
        by = np.floor(v * 4.0).astype(np.int32) % 4
        fu = (u * 4.0) - np.floor(u * 4.0)
        fv = (v * 4.0) - np.floor(v * 4.0)
        is_vert = ((bx + by) % 2) == 0
        across = np.where(is_vert, fu, fv)
        along = np.where(is_vert, fv, fu)
        strip_idx = np.floor(across * 5.0).astype(np.int32) % 5
        f_across = (across * 5.0) - np.floor(across * 5.0)
        d_edge = np.minimum(np.minimum(f_across, 1.0 - f_across) / 5.0, np.minimum(along, 1.0 - along))
        v_groove = _smoothstep(0.0018, 0.0075, d_edge)
        grain_v = 0.55 * _fbm(rng, n, n, 48.0, 1.4, 1.65, 12.0, 520.0) + 0.45 * _fbm(rng, n, n, 14.0, 0.8, 2.0, 3.0, 90.0)
        grain_h = 0.55 * _fbm(rng, n, n, 1.4, 48.0, 1.65, 12.0, 520.0) + 0.45 * _fbm(rng, n, n, 0.8, 14.0, 2.0, 3.0, 90.0)
        pores_v = np.clip(_fbm(rng, n, n, 76.0, 2.8, 1.25, 90.0, 1200.0) - 1.38, 0.0, 2.0) / 2.0
        pores_h = np.clip(_fbm(rng, n, n, 2.8, 76.0, 1.25, 90.0, 1200.0) - 1.38, 0.0, 2.0) / 2.0
        plank_tone = rng.uniform(-1.0, 1.0, (4, 4, 5)).astype(np.float32)[by, bx, strip_idx]
        plank_phase = rng.uniform(0.0, 6.28, (4, 4, 5)).astype(np.float32)[by, bx, strip_idx]
        grain = np.where(is_vert, grain_v, grain_h)
        pores = np.where(is_vert, pores_v, pores_h)
        rings = 0.5 + 0.5 * np.sin(f_across * 5.5 * np.pi + plank_phase + 0.75 * grain)
        oak_t = np.clip(0.42 * rings + 0.34 * (0.5 + 0.24 * grain) + 0.14 * (0.5 + 0.5 * plank_tone) - 0.28 * pores, 0.0, 1.0)
        col_oak = _lerp_rgb((0.725, 0.602, 0.462), (0.848, 0.738, 0.598), oak_t)
        col_oak = col_oak * (0.54 + 0.46 * v_groove[:, :, None])
        h_oak = v_groove * (0.86 + 0.05 * rings - 0.22 * pores)
        nor_oak = _height_to_normal(h_oak, strength=4.6)
        rgh_oak = np.where(v_groove > 0.4, np.clip(0.27 + 0.06 * (1.0 - rings) + 0.33 * pores, 0.24, 0.64), 0.72)
        _emit("basketweave_parquet", col_oak, nor_oak, rgh_oak)
        del col_oak, nor_oak, rgh_oak, h_oak, grain_v, grain_h, pores_v, pores_h

    # 5. 3K Smoked Walnut (3072x3072): deep quarter-sawn & cathedral walnut + fine open vessel pores
    if _want("smoked_walnut"):
        rng = np.random.default_rng(505)
        n = 3072
        u = np.arange(n, dtype=np.float32)[None, :] / n
        v = np.arange(n, dtype=np.float32)[:, None] / n
        w_cat = _fbm(rng, n, n, 2.4, 0.5, 2.25, 1.0, 12.0)
        w_fine = _fbm(rng, n, n, 58.0, 1.5, 1.58, 16.0, 620.0)
        pores_w = np.clip(_fbm(rng, n, n, 84.0, 2.6, 1.24, 95.0, 1150.0) - 1.32, 0.0, 2.2) / 2.2
        cathedral = 0.5 + 0.5 * np.sin((u * 14.0 + 0.22 * np.sin(v * 2.0 * np.pi) + 0.32 * w_cat) * 2.0 * np.pi + 0.45 * w_fine)
        wal_t = np.clip(0.46 * cathedral + 0.38 * (0.5 + 0.24 * w_fine) + 0.12 * _smoothstep(-1.4, 1.4, w_cat) - 0.30 * pores_w, 0.0, 1.0)
        col_wal = _lerp_rgb((0.205, 0.126, 0.078), (0.375, 0.244, 0.158), wal_t)
        h_wal = 0.84 + 0.06 * cathedral - 0.26 * pores_w + 0.03 * w_fine
        nor_wal = _height_to_normal(h_wal, strength=4.2)
        rgh_wal = np.clip(0.22 + 0.06 * (1.0 - cathedral) + 0.32 * pores_w, 0.20, 0.58)
        _emit("smoked_walnut", col_wal, nor_wal, rgh_wal)
        del col_wal, nor_wal, rgh_wal, h_wal

    # 6. 3K Cold Emerald Marble (3072x3072): photographic base sharpened + crystalline vein micro-roughness
    if _want("cold_emerald_marble"):
        rng = np.random.default_rng(606)
        n = 3072
        em_src = tex_dir / "cold_emerald_marble.jpg"
        col_em = _load_rgb(em_src, n, n)
        cryst = _fbm(rng, n, n, 1.0, 1.0, 1.55, 24.0, 620.0)
        lum_em = 0.2126 * col_em[:, :, 0] + 0.7152 * col_em[:, :, 1] + 0.0722 * col_em[:, :, 2]
        vein_em = _smoothstep(0.76, 0.36, lum_em)
        fiss_em = np.abs(_fbm(rng, n, n, 1.1, 0.9, 1.7, 16.0, 380.0))
        h_em = 0.92 - 0.14 * vein_em * (0.55 + 0.45 * _smoothstep(0.6, 1.6, fiss_em)) + 0.010 * cryst
        nor_em = _height_to_normal(h_em, strength=2.6)
        rgh_em = np.clip(0.04 + 0.14 * vein_em + 0.012 * np.abs(cryst), 0.038, 0.19)
        _emit("cold_emerald_marble", col_em, nor_em, rgh_em)
        del col_em, nor_em, rgh_em, h_em

    # 7. 3K Warm Calacatta Gold Marble (3072x3072): brecciated warm-ivory calcite + feathery dove-taupe & gold veins
    if _want("warm_calacatta"):
        rng = np.random.default_rng(707)
        n = 3072
        wx_m = _fbm(rng, n, n, 1.0, 1.0, 2.25, 1.0, 14.0) * (n * 0.10)
        wy_m = _fbm(rng, n, n, 1.0, 1.0, 2.25, 1.0, 14.0) * (n * 0.10)
        wx_f = _fbm(rng, n, n, 1.0, 1.0, 1.85, 12.0, 90.0) * (n * 0.012)
        wy_f = _fbm(rng, n, n, 1.0, 1.0, 1.85, 12.0, 90.0) * (n * 0.012)
        u = np.arange(n, dtype=np.float32)[None, :] / n
        v = np.arange(n, dtype=np.float32)[:, None] / n
        diag = 0.65 * _fbm(rng, n, n, 1.25, 0.85, 2.15, 2.0, 9.0) + 0.35 * np.sin((u + v * 1.0) * 2.0 * np.pi)
        f1 = np.abs(_warp(diag, wx_m + wx_f, wy_m + wy_f))
        f2 = np.abs(_warp(_fbm(rng, n, n, 0.9, 1.3, 1.92, 4.0, 32.0), wx_m * 0.55 + wx_f, wy_m * 0.55 + wy_f))
        cloud = _warp(_fbm(rng, n, n, 1.0, 1.0, 2.15, 1.0, 16.0), wx_m * 0.35, wy_m * 0.35)
        soft_ribbon = _smoothstep(0.32, 0.03, f1) * (0.35 + 0.65 * _smoothstep(1.1, 0.15, f2))
        crisp_vein = _smoothstep(0.055, 0.004, f1) * 0.65 + _smoothstep(0.045, 0.003, f2) * _smoothstep(0.45, 0.04, f1) * 0.55
        gold_vein = _smoothstep(0.030, 0.003, np.abs(f1 - 0.08)) * _smoothstep(0.45, 0.05, f2)
        cryst_c = _fbm(rng, n, n, 1.0, 1.0, 1.55, 30.0, 600.0)
        col_cal = _lerp_rgb((0.922, 0.898, 0.856), (0.968, 0.952, 0.924), _smoothstep(-1.2, 1.2, cloud))
        col_cal = col_cal * (1.0 - 0.15 * soft_ribbon[:, :, None] - 0.22 * np.clip(crisp_vein, 0.0, 1.0)[:, :, None])
        gold_rgb = np.array([0.74, 0.58, 0.34], dtype=np.float32)[None, None, :]
        col_cal = col_cal * (1.0 - 0.55 * gold_vein[:, :, None]) + gold_rgb * (0.55 * gold_vein[:, :, None])
        col_cal = np.clip(col_cal + cryst_c[:, :, None] * 0.007, 0.0, 1.0)
        vein_tot = np.clip(0.35 * soft_ribbon + 0.75 * crisp_vein + 0.90 * gold_vein, 0.0, 1.0)
        h_cal = 0.94 - 0.12 * vein_tot + 0.009 * cryst_c
        nor_cal = _height_to_normal(h_cal, strength=2.3)
        rgh_cal = np.clip(0.04 + 0.14 * vein_tot + 0.010 * np.abs(cryst_c), 0.038, 0.19)
        _emit("warm_calacatta", col_cal, nor_cal, rgh_cal)
        del col_cal, nor_cal, rgh_cal, h_cal

    # 8. 3K Nero Marquina Marble (3072x3072): deep obsidian charcoal + crisp white calcite lightning veins
    if _want("nero_marquina"):
        rng = np.random.default_rng(808)
        n = 3072
        wx_n = _fbm(rng, n, n, 1.0, 1.0, 2.15, 1.0, 16.0) * (n * 0.08)
        wy_n = _fbm(rng, n, n, 1.0, 1.0, 2.15, 1.0, 16.0) * (n * 0.08)
        jx_n = _fbm(rng, n, n, 1.0, 1.0, 1.75, 14.0, 110.0) * (n * 0.010)
        jy_n = _fbm(rng, n, n, 1.0, 1.0, 1.75, 14.0, 110.0) * (n * 0.010)
        f_main = np.abs(_warp(_fbm(rng, n, n, 1.35, 0.85, 2.1, 2.0, 10.0), wx_n + jx_n, wy_n + jy_n))
        f_fine = np.abs(_warp(_fbm(rng, n, n, 0.9, 1.3, 1.9, 4.0, 32.0), wx_n * 0.5 + jx_n, wy_n * 0.5 + jy_n))
        v_white = np.maximum(
            _smoothstep(0.032, 0.003, f_main),
            0.72 * _smoothstep(0.022, 0.002, f_fine) * _smoothstep(0.42, 0.04, f_main),
        )
        v_haze = 0.16 * _smoothstep(0.14, 0.02, f_main)
        v_gold = _smoothstep(0.018, 0.002, np.abs(f_main - 0.09)) * _smoothstep(0.22, 0.02, f_fine)
        cloud_n = _fbm(rng, n, n, 1.0, 1.0, 2.05, 2.0, 24.0)
        cryst_n = _fbm(rng, n, n, 1.0, 1.0, 1.5, 40.0, 650.0)
        col_nm = _lerp_rgb((0.072, 0.070, 0.068), (0.128, 0.122, 0.118), _smoothstep(-1.3, 1.3, cloud_n))
        w_mask = np.clip(v_white + v_haze, 0.0, 1.0)[:, :, None]
        col_nm = col_nm * (1.0 - w_mask) + np.array([0.935, 0.918, 0.885], dtype=np.float32)[None, None, :] * w_mask
        col_nm = np.clip(col_nm + v_gold[:, :, None] * np.array([0.55, 0.43, 0.25], dtype=np.float32) + cryst_n[:, :, None] * 0.006, 0.0, 1.0)
        vein_nm = np.clip(v_white + v_gold * 0.8, 0.0, 1.0)
        h_nm = 0.92 - 0.12 * vein_nm + 0.009 * cryst_n
        nor_nm = _height_to_normal(h_nm, strength=2.4)
        rgh_nm = np.clip(0.04 + 0.14 * vein_nm + 0.010 * np.abs(cryst_n), 0.038, 0.19)
        _emit("nero_marquina", col_nm, nor_nm, rgh_nm)
        del col_nm, nor_nm, rgh_nm, h_nm

    # 9. 3K Cognac Saddle Leather (3072x3072)
    if _want("cognac_leather"):
        rng = np.random.default_rng(909)
        n = 3072
        u = np.arange(n, dtype=np.float32)[None, :] / n
        v = np.arange(n, dtype=np.float32)[:, None] / n
        lw_x = _fbm(rng, n, n, 1.0, 1.0, 2.1, 2.0, 24.0) * 0.006
        lw_y = _fbm(rng, n, n, 1.0, 1.0, 2.1, 2.0, 24.0) * 0.006
        d1_l, d2_l = _voronoi_periodic(rng, n, n, 248, 248, jitter=0.86, u_ovr=u + lw_x, v_ovr=v + lw_y)
        pebble = _smoothstep(0.0, 0.22, d2_l - d1_l) * (1.0 - 0.32 * np.clip(d1_l, 0.0, 1.0))
        crease = _smoothstep(0.045, 0.004, np.abs(_fbm(rng, n, n, 1.3, 0.8, 1.95, 5.0, 48.0)))
        pores_l = np.clip(_fbm(rng, n, n, 1.0, 1.0, 1.25, 180.0, 900.0) - 1.55, 0.0, 1.5) / 1.5
        patina = _fbm(rng, n, n, 1.0, 1.0, 2.15, 1.0, 14.0)
        h_lea = np.clip(0.78 * pebble - 0.18 * crease - 0.12 * pores_l + 0.16, 0.0, 1.0)
        col_lea = _lerp_rgb((0.365, 0.192, 0.098), (0.525, 0.292, 0.158), np.clip(0.65 * h_lea + 0.35 * _smoothstep(-1.3, 1.3, patina), 0.0, 1.0))
        nor_lea = _height_to_normal(h_lea, strength=4.8)
        rgh_lea = np.clip(0.58 - 0.30 * pebble + 0.10 * crease + 0.06 * pores_l, 0.26, 0.68)
        _emit("cognac_leather", col_lea, nor_lea, rgh_lea)
        del col_lea, nor_lea, rgh_lea, h_lea

    # 10. 3K Limewash Plaster (3072x3072)
    if _want("limewash_plaster"):
        rng = np.random.default_rng(1010)
        n = 3072
        tw_x = _fbm(rng, n, n, 1.0, 1.0, 2.2, 1.0, 12.0) * (n * 0.06)
        tw_y = _fbm(rng, n, n, 1.0, 1.0, 2.2, 1.0, 12.0) * (n * 0.06)
        sweep1 = _warp(_fbm(rng, n, n, 2.4, 0.8, 2.05, 2.0, 28.0), tw_x, tw_y)
        sweep2 = _warp(_fbm(rng, n, n, 0.8, 2.2, 2.05, 3.0, 34.0), -tw_y * 0.6, tw_x * 0.6)
        trowel_ridge = _smoothstep(0.06, 0.008, np.abs(sweep1 - 0.35)) * 0.5 + _smoothstep(0.05, 0.008, np.abs(sweep2 + 0.42)) * 0.5
        sand = _fbm(rng, n, n, 1.0, 1.0, 1.35, 80.0, 820.0)
        cloud_p = 0.6 * sweep1 + 0.4 * sweep2
        h_pl = np.clip(0.55 + 0.16 * _smoothstep(-1.2, 1.2, cloud_p) + 0.12 * trowel_ridge + 0.06 * sand, 0.0, 1.0)
        col_pl = _lerp_rgb((0.892, 0.858, 0.806), (0.942, 0.914, 0.868), _smoothstep(-1.5, 1.5, cloud_p))
        col_pl = np.clip(col_pl + sand[:, :, None] * 0.007, 0.0, 1.0)
        nor_pl = _height_to_normal(h_pl, strength=3.1)
        rgh_pl = np.clip(0.79 - 0.11 * _smoothstep(-0.8, 1.2, cloud_p) + 0.05 * np.abs(sand), 0.66, 0.88)
        _emit("limewash_plaster", col_pl, nor_pl, rgh_pl)
        del col_pl, nor_pl, rgh_pl, h_pl

    # 11. 2K Linen Voile Sheer (2048x2048)
    if _want("linen_voile"):
        rng = np.random.default_rng(1111)
        n = 2048
        u = np.arange(n, dtype=np.float32)[None, :] / n
        v = np.arange(n, dtype=np.float32)[:, None] / n
        slub_u = 0.72 + 0.28 * _fbm(rng, n, n, 24.0, 1.0, 1.75, 4.0, 180.0)
        slub_v = 0.72 + 0.28 * _fbm(rng, n, n, 1.0, 24.0, 1.75, 4.0, 180.0)
        th_u = np.clip(np.cos(u * 168.0 * 2.0 * np.pi), 0.0, 1.0) ** 0.75 * np.clip(slub_u, 0.35, 1.25)
        th_v = np.clip(np.cos(v * 168.0 * 2.0 * np.pi), 0.0, 1.0) ** 0.75 * np.clip(slub_v, 0.35, 1.25)
        over = ((np.floor(u * 168.0) + np.floor(v * 168.0)) % 2.0) < 0.5
        h_voile = np.clip(np.where(over, np.maximum(th_u, th_v * 0.72), np.maximum(th_v, th_u * 0.72)), 0.0, 1.0)
        col_v = _lerp_rgb((0.935, 0.912, 0.875), (0.988, 0.974, 0.946), h_voile)
        nor_v = _height_to_normal(h_voile, strength=3.6)
        rgh_v = np.clip(0.64 - 0.18 * h_voile, 0.44, 0.68)
        _emit("linen_voile", col_v, nor_v, rgh_v)
        del col_v, nor_v, rgh_v, h_voile

    # 12. 3K Clean Luminous Italian Navona Cream Vein-Cut Large-Format Rectified Stone Slab Tile (3072x3072)
    if _want("roman_travertine"):
        rng = np.random.default_rng(1212)
        n = 3072
        u = np.arange(n, dtype=np.float32)[None, :] / n
        v = np.arange(n, dtype=np.float32)[:, None] / n
        # 2x4 rectified large-format architectural slab grid (800x400mm at 1.60m world repeat) in clean running bond
        cols_x, rows_y = 2, 4
        gv = v * rows_y
        ry = np.floor(gv).astype(np.int32) % rows_y
        gu = (u + (ry % 2) * 0.25) * cols_x
        cx_i = np.floor(gu).astype(np.int32) % cols_x
        fu, fv = gu - np.floor(gu), gv - np.floor(gv)
        # Hairline 1.6mm rectified joint (du covers 800mm, dv covers 400mm)
        du_m = np.minimum(fu, 1.0 - fu) * 2.0
        dv_m = np.minimum(fv, 1.0 - fv)
        j_mask = _smoothstep(0.0022, 0.0055, du_m) * _smoothstep(0.0022, 0.0055, dv_m)
        slab_shift_u = rng.uniform(0.0, 1.0, (rows_y, cols_x)).astype(np.float32)[ry, cx_i]
        slab_shift_v = rng.uniform(0.0, 1.0, (rows_y, cols_x)).astype(np.float32)[ry, cx_i]
        slab_val = rng.uniform(-0.011, 0.011, (rows_y, cols_x)).astype(np.float32)[ry, cx_i]

        wy_t = _fbm(rng, n, n, 0.8, 1.6, 2.25, 1.0, 7.0) * (n * 0.016)
        wx_t = _fbm(rng, n, n, 1.2, 0.8, 2.20, 1.0, 6.0) * (n * 0.010)
        strata_base = (
            0.54 * _fbm(rng, n, n, 0.55, 7.5, 2.05, 1.0, 26.0)
            + 0.28 * _fbm(rng, n, n, 0.80, 18.0, 1.95, 4.0, 72.0)
            + 0.18 * np.sin(((v + slab_shift_v) * 5.0 + 0.10 * np.sin((u + slab_shift_u) * 2.0 * np.pi)) * 2.0 * np.pi)
        )
        # De-correlate veins across individual cut stone slabs via per-slab UV offset
        off_x = (slab_shift_u * n).astype(np.float32) + wx_t
        off_y = (slab_shift_v * n).astype(np.float32) + wy_t
        strata = _warp(strata_base, off_x, off_y)
        silk = _smoothstep(-1.30, 1.30, strata)
        fine_vein = _smoothstep(0.18, 0.02, np.abs(_warp(_fbm(rng, n, n, 0.7, 14.0, 2.0, 3.0, 48.0), off_x, off_y) - 0.35))
        micro_cal = _fbm(rng, n, n, 1.2, 2.4, 1.45, 45.0, 680.0)

        slab_rgb = _lerp_rgb((0.882, 0.848, 0.796), (0.948, 0.927, 0.892), silk)
        slab_rgb = np.clip(
            slab_rgb
            + slab_val[:, :, None]
            + fine_vein[:, :, None] * np.array([0.022, 0.020, 0.016], dtype=np.float32)
            + micro_cal[:, :, None] * np.array([0.006, 0.0055, 0.005], dtype=np.float32),
            0.0,
            1.0,
        )
        grout_rgb = np.array([0.822, 0.788, 0.738], dtype=np.float32)[None, None, :] + micro_cal[:, :, None] * 0.008
        col_tr = np.clip(slab_rgb * j_mask[:, :, None] + grout_rgb * (1.0 - j_mask[:, :, None]), 0.0, 1.0)
        h_tr = j_mask * (0.62 + 0.16 * silk + 0.05 * fine_vein + 0.03 * micro_cal) + (1.0 - j_mask) * 0.12
        nor_tr = _height_to_normal(np.clip(h_tr, 0.0, 1.0), strength=1.85)
        rgh_tr = j_mask * np.clip(0.24 - 0.05 * silk + 0.016 * np.abs(micro_cal), 0.17, 0.29) + (1.0 - j_mask) * 0.62
        _emit("roman_travertine", col_tr, nor_tr, rgh_tr)

    return {"generated_base": gen_base, "generated_normals": gen_nor, "generated_roughness": gen_rgh}


def _run_job(job_path: Path) -> None:
    job = json.loads(job_path.read_text(encoding="utf-8"))
    quality = int(job.get("quality", 85))
    _init_linear_scene()

    if job.get("synthesize_library"):
        raw_only = job.get("only_stems")
        only_set = set(raw_only) if isinstance(raw_only, list) and raw_only else None
        res_lib = _synth_library(Path(str(job["textures_dir"])), quality=quality, only_stems=only_set)
        Path(str(job["result_json"])).write_text(json.dumps(res_lib, indent=2), encoding="utf-8")
        return

    target_res = int(job["res"])
    strength = float(job["strength"])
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
        height = np.clip(lum + hi_detail * 0.75, 0.0, 1.0)

        if task.get("nor_out"):
            nor_rgb = _height_to_normal(height, strength=strength)
            nor_p = Path(str(task["nor_out"]))
            _save_jpg(nor_rgb, nor_p, quality=quality)
            gen_nor.append(nor_p.name)

        if task.get("rough_out"):
            std = max(0.04, float(lum.std()))
            norm_dev = (lum - float(lum.mean())) / (2.5 * std)
            rough = np.clip(0.46 - norm_dev * 0.22 + np.abs(hi_detail) * 0.20, 0.06, 0.90)
            rgh_p = Path(str(task["rough_out"]))
            _save_jpg(rough, rgh_p, quality=quality)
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
    textures_dir: Path,
    *,
    res: int = 1536,
    strength: float = 2.4,
    quality: int = 85,
    overwrite: bool = False,
    script_only: bool = False,
    synthesize_library: bool = False,
    only_stems: list[str] | None = None,
) -> dict[str, object]:
    """Scan `textures_dir` (or synthesize 4K shared library) for `<stem>_nor.jpg` & `<stem>_rough.jpg`."""
    tex_dir = textures_dir.resolve()
    if not tex_dir.is_dir():
        raise FileNotFoundError(f"Textures directory not found: {tex_dir}")
    if res < 8:
        raise ValueError(f"--res must be >= 8, got {res}")
    if strength <= 0.0:
        raise ValueError(f"--strength must be > 0.0, got {strength}")
    if not (40 <= quality <= 100):
        raise ValueError(f"--quality must be in 40..100, got {quality}")

    log_dir = tex_dir / ".hd_logs"
    log_dir.mkdir(parents=True, exist_ok=True)
    script_path = log_dir / "bpy_build_pbr_maps.py"
    job_path = log_dir / "pbr_maps_job.json"
    result_path = log_dir / "pbr_maps_result.json"
    script_path.write_text(BPY_PBR_SYNTH_SCRIPT, encoding="utf-8")

    blender_bin = find_blender_binary()
    if synthesize_library:
        job_path.write_text(
            json.dumps(
                {
                    "synthesize_library": True,
                    "textures_dir": str(tex_dir),
                    "quality": int(quality),
                    "only_stems": only_stems,
                    "result_json": str(result_path),
                },
                indent=2,
            ),
            encoding="utf-8",
        )
        if script_only or blender_bin is None:
            return {"ok": True, "textures_dir": str(tex_dir), "blender_executed": False, "script_path": str(script_path), "job_json": str(job_path)}
        proc = subprocess.run(
            [blender_bin, "-b", "--factory-startup", "--python-exit-code", "1", "-P", str(script_path), "--", str(job_path)],
            capture_output=True, text=True, encoding="utf-8", errors="replace",
        )
        log_file = log_dir / "build_pbr_maps.log"
        log_file.write_text(f"rc={proc.returncode}\nSTDOUT:\n{proc.stdout}\nSTDERR:\n{proc.stderr}\n", encoding="utf-8")
        if proc.returncode != 0:
            raise RuntimeError(f"Headless Blender 4K library synthesis failed (rc={proc.returncode}); see {log_file}")
        res_doc = json.loads(result_path.read_text(encoding="utf-8"))
        shutil.rmtree(log_dir)
        return {
            "ok": True,
            "textures_dir": str(tex_dir),
            "blender_executed": True,
            "generated_base": list(res_doc.get("generated_base", [])),
            "generated_normals": list(res_doc.get("generated_normals", [])),
            "generated_roughness": list(res_doc.get("generated_roughness", [])),
        }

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

    job_path.write_text(
        json.dumps({"res": int(res), "strength": float(strength), "quality": int(quality), "result_json": str(result_path), "tasks": tasks}, indent=2),
        encoding="utf-8",
    )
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
    parser = argparse.ArgumentParser(description="Synthesize periodic OpenGL normal (*_nor.jpg), roughness (*_rough.jpg), & 4K library PBR maps via headless Blender.")
    parser.add_argument("textures_dir", type=Path, help="Directory containing BaseColor *.jpg / *.png textures.")
    parser.add_argument("--res", type=int, default=1536, help="Target map max edge resolution in pixels (default: 1536).")
    parser.add_argument("--strength", type=float, default=2.4, help="OpenGL normal map gradient strength (default: 2.4).")
    parser.add_argument("--quality", type=int, default=85, help="JPEG compression quality 40..100 (default: 85).")
    parser.add_argument("--overwrite", action="store_true", help="Regenerate maps even when *_nor.jpg / *_rough.jpg already exist.")
    parser.add_argument("--script-only", action="store_true", help="Emit Blender worker script & job JSON without launching Blender.")
    parser.add_argument("--synthesize-library", action="store_true", help="Synthesize full 4K/3K/2K procedural micro-PBR texture library.")
    parser.add_argument("--only", type=str, default="", help="Optional comma-separated stems for --synthesize-library.")
    args = parser.parse_args(argv)
    only_list = [s.strip() for s in args.only.split(",") if s.strip()] or None
    summary = build_pbr_maps(
        args.textures_dir,
        res=args.res,
        strength=args.strength,
        quality=args.quality,
        overwrite=args.overwrite,
        script_only=args.script_only,
        synthesize_library=args.synthesize_library,
        only_stems=only_list,
    )
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
