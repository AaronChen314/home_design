"""Fetch & color-grade real CC0 photogrammetry-scanned 4K PBR maps from Poly Haven.

Downloads real camera-scanned `Diffuse`, `nor_gl`, and `Rough` maps from Poly Haven's CC0 API
(`https://api.polyhaven.com/files/<slug>`), verifies MD5 hashes in a local `/tmp` cache,
color-grades them in linear RGB via headless Blender + NumPy (preserving 100% of scanned
wood pores, plank-to-plank variation, stone mineral strata, leather grain, and woven fibers
with direct `Non-Color` JPEG saving so Blender 5.x AgX never distorts normals or albedo),
and builds the 4096x4096 organic botanical sculpted wool `vintage_rug` fused with real
scanned textile micro-fibers.

Usage:
    .venv/bin/python scripts/fetch_scanned_pbr.py
    .venv/bin/python scripts/fetch_scanned_pbr.py --only basketweave_parquet,vintage_rug --quality 86
"""

from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
import tempfile
import urllib.request
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT / "src") not in sys.path:
    sys.path.insert(0, str(REPO_ROOT / "src"))

from hd.assets.normalizer import find_blender_binary  # noqa: E402

POLYHAVEN_FILES_API = "https://api.polyhaven.com/files/{slug}"
USER_AGENT = "homedesign-kit/1.0 (CC0 PBR Photogrammetry Fetcher)"

# Real CC0 Poly Haven photogrammetry scans -> Old-Money architectural target specs
SCAN_SPECS: list[dict[str, object]] = [
    {
        "stem": "basketweave_parquet",
        "ph_slug": "herringbone_parquet",
        "ph_res": "4k",
        "out_res": 3584,
        "target_hex": "#C8AF8F",
        "contrast": 0.86,
        "sat_scale": 0.82,
        "rough_range": (0.20, 0.54),
        "rough_mean": 0.32,
        "nor_strength": 1.0,
    },
    {
        "stem": "smoked_walnut",
        "ph_slug": "walnut_veneer",
        "ph_res": "4k",
        "out_res": 3072,
        "target_hex": "#4A301F",
        "contrast": 1.12,
        "sat_scale": 0.96,
        "rough_range": (0.18, 0.50),
        "rough_mean": 0.27,
        "nor_strength": 1.08,
    },
    {
        "stem": "roman_travertine",
        "ph_slug": "marble_01",
        "ph_res": "4k",
        "out_res": 3072,
        "target_hex": "#DDD1BF",
        "contrast": 0.96,
        "sat_scale": 0.88,
        "rough_range": (0.22, 0.62),
        "rough_mean": 0.36,
        "nor_strength": 1.05,
    },
    {
        "stem": "cream_boucle",
        "ph_slug": "polar_fleece",
        "ph_res": "4k",
        "out_res": 3072,
        "target_hex": "#EDE6DA",
        "contrast": 0.90,
        "sat_scale": 0.0,
        "rough_range": (0.74, 0.96),
        "rough_mean": 0.86,
        "nor_strength": 1.08,
    },
    {
        "stem": "cognac_leather",
        "ph_slug": "leather_red_02",
        "ph_res": "4k",
        "out_res": 3072,
        "target_hex": "#7A4324",
        "contrast": 1.06,
        "sat_scale": 0.94,
        "rough_range": (0.24, 0.60),
        "rough_mean": 0.35,
        "nor_strength": 1.05,
    },
    {
        "stem": "limewash_plaster",
        "ph_slug": "beige_wall_001",
        "ph_res": "4k",
        "out_res": 3072,
        "target_hex": "#EAE2D5",
        "contrast": 0.72,
        "sat_scale": 0.75,
        "rough_range": (0.66, 0.89),
        "rough_mean": 0.78,
        "nor_strength": 1.0,
    },
    {
        "stem": "linen_voile",
        "ph_slug": "rough_linen",
        "ph_res": "2k",
        "out_res": 2048,
        "target_hex": "#FAF6EE",
        "contrast": 0.70,
        "sat_scale": 0.22,
        "rough_range": (0.44, 0.72),
        "rough_mean": 0.55,
        "nor_strength": 0.90,
    },
]

RUG_FIBER_SLUGS = {
    "cut_pile": ("polar_fleece", "2k"),
    "loop_pile": ("rough_linen", "2k"),
}


def _http_get_bytes(url: str) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=45) as resp:
        return resp.read()


def _md5_hex(data: bytes) -> str:
    return hashlib.md5(data).hexdigest()


def _pick_channel_entry(files_doc: dict[str, object], candidates: tuple[str, ...], res: str) -> dict[str, object]:
    search_keys = list(candidates)
    if "Diffuse" in candidates:
        # Prefer neutral/secondary colorway (coll2) over pink/red primary (coll1) when multiple colorways exist
        extra_cols = sorted(
            (k for k in files_doc.keys() if k.lower().startswith(("col", "diff", "alb")) and k not in search_keys),
            key=lambda s: (0 if "2" in s else 1, s),
        )
        search_keys.extend(extra_cols)
    for ch in search_keys:
        ch_map = files_doc.get(ch)
        if not isinstance(ch_map, dict):
            continue
        for r_try in (res, "4k", "2k", "1k"):
            r_map = ch_map.get(r_try)
            if not isinstance(r_map, dict):
                continue
            for fmt in ("jpg", "png"):
                entry = r_map.get(fmt)
                if isinstance(entry, dict) and entry.get("url"):
                    return entry
    raise KeyError(f"Missing channels {candidates} at {res} in Poly Haven response (keys={list(files_doc.keys())})")


def fetch_polyhaven_triplet(slug: str, res: str, cache_dir: Path) -> dict[str, str]:
    """Download & MD5-verify `Diffuse`, `nor_gl`, and `Rough` maps for a Poly Haven texture slug."""
    slug_dir = cache_dir / slug
    slug_dir.mkdir(parents=True, exist_ok=True)
    meta_cache = slug_dir / "files.json"
    if meta_cache.is_file():
        files_doc = json.loads(meta_cache.read_text(encoding="utf-8"))
    else:
        raw_meta = _http_get_bytes(POLYHAVEN_FILES_API.format(slug=slug))
        meta_cache.write_bytes(raw_meta)
        files_doc = json.loads(raw_meta.decode("utf-8"))

    channel_specs = {
        "diff": ("Diffuse", "col_1", "col1", "Color", "Albedo"),
        "nor": ("nor_gl",),
        "rough": ("Rough", "arm"),
    }
    local_paths: dict[str, str] = {}
    for key, cand_names in channel_specs.items():
        entry = _pick_channel_entry(files_doc, cand_names, res)
        url = str(entry["url"])
        expected_md5 = str(entry.get("md5") or "").strip().lower()
        fname = Path(url).name
        dst = slug_dir / fname
        if dst.is_file() and (not expected_md5 or _md5_hex(dst.read_bytes()) == expected_md5):
            local_paths[key] = str(dst.resolve())
            continue
        blob = _http_get_bytes(url)
        if expected_md5 and _md5_hex(blob) != expected_md5:
            raise ValueError(f"MD5 mismatch downloading {url}: expected {expected_md5}, got {_md5_hex(blob)}")
        dst.write_bytes(blob)
        local_paths[key] = str(dst.resolve())
        if key == "rough" and "arm" in fname.lower() and "rough" not in fname.lower():
            local_paths["rough_is_arm"] = "1"
    return local_paths


BPY_GRADE_WORKER = '''"""Headless Blender (`bpy` + `numpy`) linear-RGB color grader & botanical wool rug synthesizer."""
from __future__ import annotations

import json
import sys
from pathlib import Path

import bpy  # type: ignore[import-not-found]
import numpy as np  # type: ignore[import-not-found]


def _srgb_to_lin(x: np.ndarray) -> np.ndarray:
    x = np.clip(x, 0.0, 1.0)
    return np.where(x <= 0.04045, x / 12.92, np.power((x + 0.055) / 1.055, 2.4)).astype(np.float32)


def _lin_to_srgb(x: np.ndarray) -> np.ndarray:
    x = np.clip(x, 0.0, 1.0)
    return np.where(x <= 0.0031308, x * 12.92, 1.055 * np.power(x, 1.0 / 2.4) - 0.055).astype(np.float32)


def _hex_srgb(hx: str) -> np.ndarray:
    h = hx.lstrip("#")
    return np.array([int(h[0:2], 16) / 255.0, int(h[2:4], 16) / 255.0, int(h[4:6], 16) / 255.0], dtype=np.float32)


def _load_raw_rgb(path_str: str, tw: int, th: int) -> np.ndarray:
    """Load raw 0..1 file values directly (bypassing sRGB/AgX color management)."""
    im = bpy.data.images.load(path_str)
    im.colorspace_settings.name = "Non-Color"
    ow, oh = max(1, int(im.size[0])), max(1, int(im.size[1]))
    if (ow, oh) != (tw, th):
        im.scale(tw, th)
    arr = np.array(im.pixels[:], dtype=np.float32).reshape((th, tw, 4))[:, :, :3].copy()
    bpy.data.images.remove(im)
    return np.clip(arr, 0.0, 1.0)


def _save_raw_jpg(arr_rgb: np.ndarray, out_path: Path, quality: int = 86) -> None:
    """Write exact 0..1 byte values to JPEG via Non-Color buffer (zero AgX tone-mapping shift)."""
    if arr_rgb.ndim == 2:
        arr_rgb = np.repeat(arr_rgb[:, :, None], 3, axis=-1)
    h, w, _ = arr_rgb.shape
    rgba = np.ones((h, w, 4), dtype=np.float32)
    rgba[:, :, :3] = np.clip(arr_rgb, 0.0, 1.0)
    im = bpy.data.images.new("_scan_pbr_out", width=w, height=h, alpha=False, float_buffer=False)
    im.colorspace_settings.name = "Non-Color"
    im.pixels.foreach_set(rgba.ravel())
    im.file_format = "JPEG"
    im.save(filepath=str(out_path), quality=int(quality))
    bpy.data.images.remove(im)


def _grade_scanned_albedo(
    raw_srgb: np.ndarray,
    target_hx: str,
    contrast: float,
    sat_scale: float,
) -> np.ndarray:
    """Color-balance real scanned Diffuse in linear RGB while preserving 100% of micro-grain & plank variation."""
    lin = _srgb_to_lin(raw_srgb)
    lum = (0.2126 * lin[:, :, 0] + 0.7152 * lin[:, :, 1] + 0.0722 * lin[:, :, 2])[:, :, None]
    # Modulate intrinsic scan saturation before shifting chromaticity to target architectural swatch
    lin_sat = lum + (lin - lum) * float(sat_scale)
    lin_sat = np.clip(lin_sat, 1e-5, 1.0)

    mean_rgb = np.maximum(1e-4, lin_sat.mean(axis=(0, 1), keepdims=True))
    tgt_lin = _srgb_to_lin(_hex_srgb(target_hx))[None, None, :]

    # Log-ratio contrast around mean preserves natural highlight/shadow grain ratios without clipping
    ratio = np.power(np.clip(lin_sat / mean_rgb, 0.02, 8.0), float(contrast))
    graded = ratio * tgt_lin
    # Soft Reinhard shoulder only above 0.86 linear so bright wood/stone highlights never clip flat
    over = np.maximum(0.0, graded - 0.86)
    graded = np.where(graded > 0.86, 0.86 + 0.14 * (over / (over + 0.14)), graded)
    return _lin_to_srgb(np.clip(graded, 0.0, 1.0))


def _adjust_normal_gl(raw_nor: np.ndarray, strength: float) -> np.ndarray:
    if abs(strength - 1.0) < 1e-3:
        nx = raw_nor[:, :, 0] * 2.0 - 1.0
        ny = raw_nor[:, :, 1] * 2.0 - 1.0
        nz = np.maximum(0.05, raw_nor[:, :, 2] * 2.0 - 1.0)
    else:
        nx = (raw_nor[:, :, 0] * 2.0 - 1.0) * float(strength)
        ny = (raw_nor[:, :, 1] * 2.0 - 1.0) * float(strength)
        nz = np.maximum(0.05, raw_nor[:, :, 2] * 2.0 - 1.0)
    inv = 1.0 / np.maximum(1e-6, np.sqrt(nx * nx + ny * ny + nz * nz))
    return np.stack([(nx * inv) * 0.5 + 0.5, (ny * inv) * 0.5 + 0.5, (nz * inv) * 0.5 + 0.5], axis=-1).astype(np.float32)


def _calibrate_roughness(
    raw_rgh: np.ndarray,
    r_min: float,
    r_max: float,
    r_mean: float,
    is_arm: bool = False,
) -> np.ndarray:
    ch = raw_rgh[:, :, 1] if is_arm else (0.299 * raw_rgh[:, :, 0] + 0.587 * raw_rgh[:, :, 1] + 0.114 * raw_rgh[:, :, 2])
    p02, p98 = float(np.percentile(ch, 2.0)), float(np.percentile(ch, 98.0))
    span = max(0.04, p98 - p02)
    norm = np.clip((ch - p02) / span, 0.0, 1.0)
    # Gamma-center so mean matches target physical Cycles roughness while keeping 100% scanned variance
    cur_m = float(np.clip(norm.mean(), 0.08, 0.92))
    tgt_norm_m = float(np.clip((r_mean - r_min) / max(1e-4, r_max - r_min), 0.10, 0.90))
    gamma = float(np.clip(np.log(tgt_norm_m) / np.log(cur_m), 0.45, 2.2))
    out = r_min + (r_max - r_min) * np.power(norm, gamma)
    return np.clip(out, r_min, r_max).astype(np.float32)


def _fbm(
    rng: np.random.Generator,
    h: int,
    w: int,
    fx: float = 1.0,
    fy: float = 1.0,
    alpha: float = 2.0,
    min_freq: float = 1.0,
    max_freq: float = 16.0,
) -> np.ndarray:
    ky = (np.fft.fftfreq(h) * h)[:, None].astype(np.float32)
    kx = (np.fft.rfftfreq(w) * w)[None, :].astype(np.float32)
    r2 = (kx / max(0.05, fx)) ** 2 + (ky / max(0.05, fy)) ** 2
    raw_r2 = kx * kx + ky * ky
    mask = (raw_r2 >= min_freq * min_freq) & (raw_r2 <= max_freq * max_freq)
    amp = np.where(mask, 1.0 / np.power(1.0 + r2, alpha * 0.5), 0.0).astype(np.float32)
    spec = (rng.standard_normal(r2.shape).astype(np.float32) + 1j * rng.standard_normal(r2.shape).astype(np.float32)) * amp
    f = np.fft.irfft2(spec, s=(h, w)).astype(np.float32)
    f -= float(f.mean())
    return f / max(1e-6, float(f.std()))


def _smoothstep(e0: float, e1: float, x: np.ndarray) -> np.ndarray:
    t = np.clip((x - e0) / (e1 - e0), 0.0, 1.0)
    return (t * t * (3.0 - 2.0 * t)).astype(np.float32)


def _voronoi_cells_periodic(
    rng: np.random.Generator,
    u_coord: np.ndarray,
    v_coord: np.ndarray,
    cells_y: int,
    cells_x: int,
    jitter: float = 0.82,
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Return (d1, d2, cell_tone) for strictly periodic [0, 1)^2 coordinates."""
    px = rng.uniform(0.5 - 0.5 * jitter, 0.5 + 0.5 * jitter, (cells_y, cells_x)).astype(np.float32)
    py = rng.uniform(0.5 - 0.5 * jitter, 0.5 + 0.5 * jitter, (cells_y, cells_x)).astype(np.float32)
    tones = rng.uniform(0.0, 1.0, (cells_y, cells_x)).astype(np.float32)

    u = (u_coord % 1.0) * cells_x
    v = (v_coord % 1.0) * cells_y
    ix = np.floor(u).astype(np.int32)
    iy = np.floor(v).astype(np.int32)
    fx = (u - ix).astype(np.float32)
    fy = (v - iy).astype(np.float32)
    ix %= cells_x
    iy %= cells_y

    h, w = u.shape
    d1 = np.full((h, w), 1e9, dtype=np.float32)
    d2 = np.full((h, w), 1e9, dtype=np.float32)
    best_tone = np.zeros((h, w), dtype=np.float32)
    for oy in (-1, 0, 1):
        ny_i = (iy + oy) % cells_y
        for ox in (-1, 0, 1):
            nx_i = (ix + ox) % cells_x
            dx = (ox + px[ny_i, nx_i] - fx) * 1.0
            dy = (oy + py[ny_i, nx_i] - fy) * 1.0
            # Euclidean metric scaled so elongated cell aspect doesn't pinch tips unevenly
            dist2 = (dx * 0.52) ** 2 + dy * dy
            sw = dist2 < d1
            d2 = np.where(sw, d1, np.minimum(d2, dist2))
            d1 = np.where(sw, dist2, d1)
            best_tone = np.where(sw, tones[ny_i, nx_i], best_tone)
    return np.sqrt(np.maximum(0.0, d1)), np.sqrt(np.maximum(0.0, d2)), best_tone


def _tile_scan(arr: np.ndarray, n: int, tiles: int) -> np.ndarray:
    """Tile a seamless scanned map `tiles x tiles` across an `n x n` canvas via bilinear sampling."""
    sh, sw = arr.shape[:2]
    idx_y = (np.arange(n, dtype=np.int64) * tiles * sh // n) % sh
    idx_x = (np.arange(n, dtype=np.int64) * tiles * sw // n) % sw
    return arr[idx_y[:, None], idx_x[None, :]]


def _build_botanical_vintage_rug(
    tex_dir: Path,
    cut_trip: dict[str, str],
    loop_trip: dict[str, str],
    quality: int,
) -> list[str]:
    """Build 4096x4096 asymmetric flowing botanical leaf-rib sculpted wool rug (ref 01.jpg) + real scanned fibers."""
    n = 4096
    rng = np.random.default_rng(202608)
    u = np.arange(n, dtype=np.float32)[None, :] / float(n)
    v = np.arange(n, dtype=np.float32)[:, None] / float(n)

    # 1. Flowing asymmetric botanical leaf-venation coordinate field (100% periodic on [0, 1)^2 torus!)
    # Combines macro diagonal fan curve + medium leaf-margin undulations + fine hand-tufted wool contour jitter
    w_s = (
        0.135 * _fbm(rng, n, n, 1.0, 1.0, 2.35, 1.0, 4.0)
        + 0.030 * _fbm(rng, n, n, 1.1, 0.9, 2.0, 5.0, 16.0)
        + 0.0055 * _fbm(rng, n, n, 1.0, 1.0, 1.75, 18.0, 56.0)
    )
    w_t = (
        0.115 * _fbm(rng, n, n, 1.0, 1.0, 2.35, 1.0, 4.0)
        + 0.036 * _fbm(rng, n, n, 0.9, 1.1, 1.95, 5.0, 18.0)
        + 0.0070 * _fbm(rng, n, n, 1.0, 1.0, 1.75, 18.0, 60.0)
    )
    s_flow = (1.0 * u + 1.0 * v) + w_s
    t_flow = (1.0 * u - 2.0 * v) + w_t + 0.08 * np.sin(2.0 * np.pi * s_flow)

    # Primary elongated botanical leaf-blade islands (3 x 11) + coherent secondary branching sub-veins (6 x 22)
    d1_a, d2_a, tone_a = _voronoi_cells_periodic(rng, s_flow, t_flow, cells_y=11, cells_x=3, jitter=0.84)
    d1_b, d2_b, tone_b = _voronoi_cells_periodic(rng, s_flow + 0.19, t_flow + 0.27, cells_y=22, cells_x=6, jitter=0.82)

    edge_a = d2_a - d1_a  # 0 along primary branching botanical leaf veins
    edge_b = d2_b - d1_b  # 0 along finer secondary branching leaf sub-ribs

    # Organic hand-carved vein width modulation (narrow tapering tips & occasional bold espresso vein junctions)
    vein_swell = 0.022 + 0.032 * _smoothstep(-0.85, 1.15, _fbm(rng, n, n, 1.0, 1.0, 2.15, 1.0, 7.0))
    dark_vein_primary = _smoothstep(vein_swell, vein_swell * 0.25, edge_a)
    sub_mask = _smoothstep(0.22, 0.03, edge_a) * _smoothstep(0.28, 0.68, tone_b)
    dark_vein_sec = 0.82 * sub_mask * _smoothstep(0.024, 0.006, edge_b)
    dark_vein = np.clip(np.maximum(dark_vein_primary, dark_vein_sec), 0.0, 1.0)

    # Asymmetric multi-tier island assignment matching reference 01.jpg:
    # Warm golden-ivory cut-pile leaf islands, stepped sand-oatmeal collars, warm olive-taupe channels & dark espresso veins
    macro_cloud = _fbm(rng, n, n, 1.0, 1.0, 2.25, 1.0, 3.0)
    cell_score = 0.66 * tone_a + 0.34 * _smoothstep(-1.2, 1.2, macro_cloud)

    cream_island = _smoothstep(0.068, 0.118, edge_a) * _smoothstep(0.32, 0.44, cell_score)
    # Botanical sub-lobe indentations along island edges from secondary venation
    lobe_indent = 0.45 * _smoothstep(0.032, 0.007, edge_b) * _smoothstep(0.22, 0.07, edge_a)
    cream_island = np.clip(cream_island * (1.0 - lobe_indent), 0.0, 1.0) * (1.0 - dark_vein)

    oatmeal_step = _smoothstep(0.032, 0.072, edge_a) * _smoothstep(0.14, 0.26, cell_score) * (1.0 - cream_island) * (1.0 - dark_vein)
    deep_bronze_rib = (1.0 - _smoothstep(0.14, 0.24, cell_score)) * _smoothstep(0.030, 0.066, edge_a) * (1.0 - dark_vein)
    taupe_channel = np.clip(1.0 - dark_vein - cream_island - oatmeal_step - deep_bronze_rib, 0.0, 1.0)

    # 2. Load REAL CC0 scanned textile maps (`polar_fleece` plush cut-pile wool & `rough_linen` loop-pile weave)
    cut_diff = _tile_scan(_load_raw_rgb(cut_trip["diff"], 1024, 1024), n, 9)
    cut_nor = _tile_scan(_load_raw_rgb(cut_trip["nor"], 1024, 1024), n, 9)
    cut_rgh = _tile_scan(_load_raw_rgb(cut_trip["rough"], 1024, 1024), n, 9)

    loop_diff = _tile_scan(_load_raw_rgb(loop_trip["diff"], 1024, 1024), n, 12)
    loop_nor = _tile_scan(_load_raw_rgb(loop_trip["nor"], 1024, 1024), n, 12)
    loop_rgh = _tile_scan(_load_raw_rgb(loop_trip["rough"], 1024, 1024), n, 12)

    # Pure warm Old-Money wool dye lots (sat_scale=0.0 ensures zero chromatic pink/blue cast from raw scan!)
    c_cream = _grade_scanned_albedo(cut_diff, "#EAE1D0", contrast=0.88, sat_scale=0.0)
    c_oatmeal = _grade_scanned_albedo(cut_diff, "#C4B49D", contrast=0.94, sat_scale=0.0)
    c_taupe = _grade_scanned_albedo(loop_diff, "#9A8A75", contrast=0.96, sat_scale=0.0)
    c_bronze = _grade_scanned_albedo(loop_diff, "#6E5E4D", contrast=1.00, sat_scale=0.0)
    c_espresso = _grade_scanned_albedo(loop_diff, "#463A2F", contrast=1.04, sat_scale=0.0)
    del cut_diff, loop_diff

    # Blend in linear space + subtle ambient occlusion in carved pile valleys
    lin_rug = (
        _srgb_to_lin(c_cream) * cream_island[:, :, None]
        + _srgb_to_lin(c_oatmeal) * oatmeal_step[:, :, None]
        + _srgb_to_lin(c_taupe) * taupe_channel[:, :, None]
        + _srgb_to_lin(c_bronze) * deep_bronze_rib[:, :, None]
        + _srgb_to_lin(c_espresso) * dark_vein[:, :, None]
    )
    del c_cream, c_oatmeal, c_taupe, c_bronze, c_espresso

    # Physical high-low sculpted pile height (0.08 in carved espresso channels -> 1.00 on high cream cut-pile islands)
    pile_h = (
        0.96 * cream_island
        + 0.64 * oatmeal_step
        + 0.42 * taupe_channel
        + 0.34 * deep_bronze_rib
        + 0.10 * dark_vein
    ).astype(np.float32)
    # Self-shadowing AO inside hand-carved bevel grooves between high & low pile
    dx_h = np.roll(pile_h, -2, axis=1) - np.roll(pile_h, 2, axis=1)
    dy_h = np.roll(pile_h, -2, axis=0) - np.roll(pile_h, 2, axis=0)
    slope_ao = np.clip(1.0 - 0.26 * np.sqrt(dx_h * dx_h + dy_h * dy_h) - 0.12 * dark_vein, 0.72, 1.0)
    col_rug = _lin_to_srgb(lin_rug * slope_ao[:, :, None])
    del lin_rug

    # 3. Fuse 3D carved botanical relief normal gradient with REAL scanned wool/linen micro-normals!
    dx1 = np.roll(pile_h, -1, axis=1) - np.roll(pile_h, 1, axis=1)
    dy1 = np.roll(pile_h, -1, axis=0) - np.roll(pile_h, 1, axis=0)
    dx3 = (np.roll(pile_h, -3, axis=1) - np.roll(pile_h, 3, axis=1)) / 3.0
    dy3 = (np.roll(pile_h, -3, axis=0) - np.roll(pile_h, 3, axis=0)) / 3.0
    carve_nx = -(0.55 * dx1 + 0.45 * dx3) * 5.2
    carve_ny = -(0.55 * dy1 + 0.45 * dy3) * 5.2

    cut_w = (cream_island + oatmeal_step)[:, :, None]
    micro_nor = cut_nor * cut_w + loop_nor * (1.0 - cut_w)
    del cut_nor, loop_nor
    mnx = (micro_nor[:, :, 0] * 2.0 - 1.0) * 1.15 + carve_nx
    mny = (micro_nor[:, :, 1] * 2.0 - 1.0) * 1.15 + carve_ny
    mnz = np.maximum(0.10, micro_nor[:, :, 2] * 2.0 - 1.0)
    del micro_nor
    inv_n = 1.0 / np.maximum(1e-6, np.sqrt(mnx * mnx + mny * mny + mnz * mnz))
    nor_rug = np.stack([(mnx * inv_n) * 0.5 + 0.5, (mny * inv_n) * 0.5 + 0.5, (mnz * inv_n) * 0.5 + 0.5], axis=-1).astype(np.float32)
    del mnx, mny, mnz, inv_n

    # 4. Fuse real scanned wool/linen micro-roughness (plush cut-pile slightly softer sheen vs matte carved channels)
    r_cut = _calibrate_roughness(cut_rgh, 0.72, 0.92, 0.80)
    r_loop = _calibrate_roughness(loop_rgh, 0.80, 0.96, 0.89)
    del cut_rgh, loop_rgh
    cw2 = cream_island + oatmeal_step
    rgh_rug = np.clip(r_cut * cw2 + r_loop * (1.0 - cw2) + 0.04 * dark_vein, 0.70, 0.97)

    _save_raw_jpg(col_rug, tex_dir / "vintage_rug.jpg", quality=quality)
    _save_raw_jpg(nor_rug, tex_dir / "vintage_rug_nor.jpg", quality=max(80, quality - 4))
    _save_raw_jpg(rgh_rug, tex_dir / "vintage_rug_rough.jpg", quality=max(80, quality - 4))
    return ["vintage_rug.jpg", "vintage_rug_nor.jpg", "vintage_rug_rough.jpg"]


def _run(job_path: Path) -> None:
    job = json.loads(job_path.read_text(encoding="utf-8"))
    tex_dir = Path(str(job["textures_dir"]))
    quality = int(job.get("quality", 86))
    written: list[str] = []

    for task in job.get("scan_tasks", []):
        stem = str(task["stem"])
        n = int(task["out_res"])
        trip = task["triplet"]
        raw_diff = _load_raw_rgb(str(trip["diff"]), n, n)
        raw_nor = _load_raw_rgb(str(trip["nor"]), n, n)
        raw_rgh = _load_raw_rgb(str(trip["rough"]), n, n)

        graded_col = _grade_scanned_albedo(
            raw_diff,
            target_hx=str(task["target_hex"]),
            contrast=float(task["contrast"]),
            sat_scale=float(task["sat_scale"]),
        )
        adj_nor = _adjust_normal_gl(raw_nor, float(task.get("nor_strength", 1.0)))
        r_min, r_max = float(task["rough_range"][0]), float(task["rough_range"][1])
        cal_rgh = _calibrate_roughness(
            raw_rgh,
            r_min=r_min,
            r_max=r_max,
            r_mean=float(task["rough_mean"]),
            is_arm=bool(trip.get("rough_is_arm")),
        )

        _save_raw_jpg(graded_col, tex_dir / f"{stem}.jpg", quality=quality)
        _save_raw_jpg(adj_nor, tex_dir / f"{stem}_nor.jpg", quality=max(80, quality - 4))
        _save_raw_jpg(cal_rgh, tex_dir / f"{stem}_rough.jpg", quality=max(80, quality - 4))
        written.extend([f"{stem}.jpg", f"{stem}_nor.jpg", f"{stem}_rough.jpg"])
        del raw_diff, raw_nor, raw_rgh, graded_col, adj_nor, cal_rgh

    if job.get("build_vintage_rug"):
        rf = job["rug_fibers"]
        written.extend(_build_botanical_vintage_rug(tex_dir, rf["cut_pile"], rf["loop_pile"], quality=quality))

    Path(str(job["result_json"])).write_text(json.dumps({"written": written}, indent=2), encoding="utf-8")


if __name__ == "__main__":
    argv = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else []
    if len(argv) != 1:
        raise SystemExit("Usage: blender -b -P worker.py -- <job.json>")
    _run(Path(argv[0]))
'''


def refresh_manifest(textures_dir: Path) -> Path:
    """Update `textures_library/manifest.json` with relative basenames only (zero host paths)."""
    lib_root = textures_dir.parent
    manifest_path = lib_root / "manifest.json"
    existing = json.loads(manifest_path.read_text(encoding="utf-8")) if manifest_path.is_file() else {}
    tex_files = sorted(
        p.name
        for p in textures_dir.iterdir()
        if p.is_file() and not p.name.startswith(".") and p.suffix.lower() in {".jpg", ".jpeg", ".png"}
    )
    ies_dir = lib_root / "ies"
    hdri_dir = lib_root / "hdri"
    ies_files = sorted(p.name for p in ies_dir.iterdir() if p.is_file() and not p.name.startswith(".")) if ies_dir.is_dir() else list(existing.get("ies_files", []))
    hdri_files = sorted(p.name for p in hdri_dir.iterdir() if p.is_file() and not p.name.startswith(".")) if hdri_dir.is_dir() else list(existing.get("hdri_files", []))

    doc = {
        "schema_version": str(existing.get("schema_version", "1.0")),
        "description": "Shared multi-channel 4K/3K/2K real CC0 photogrammetry-scanned & bespoke micro-PBR textures (BaseColor + _nor + _rough), LM-63-2002 IES photometric profiles, and exterior HDRI environment library",
        "polyhaven_cc0_sources": {
            str(s["stem"]): f"https://polyhaven.com/a/{s['ph_slug']}" for s in SCAN_SPECS
        } | {"vintage_rug": "https://polyhaven.com/a/polar_fleece + https://polyhaven.com/a/rough_linen"},
        "texture_files": tex_files,
        "ies_files": ies_files,
        "hdri_files": hdri_files,
    }
    txt = json.dumps(doc, ensure_ascii=False, indent=2) + "\n"
    if "/Users/" in txt:
        raise ValueError("Refusing to write host-specific /Users/ path into textures_library/manifest.json")
    manifest_path.write_text(txt, encoding="utf-8")
    return manifest_path


def run_fetch_and_grade(
    textures_dir: Path,
    *,
    cache_dir: Path,
    quality: int = 86,
    only_stems: set[str] | None = None,
) -> dict[str, object]:
    tex_dir = textures_dir.resolve()
    if not tex_dir.is_dir():
        raise FileNotFoundError(f"Textures directory does not exist: {tex_dir}")
    if not (50 <= quality <= 98):
        raise ValueError(f"--quality must be in 50..98, got {quality}")

    blender_bin = find_blender_binary()
    if blender_bin is None:
        raise RuntimeError("Blender binary not found; required for linear-RGB PBR color-grading.")

    scan_tasks: list[dict[str, object]] = []
    downloaded_slugs: list[str] = []
    for spec in SCAN_SPECS:
        stem = str(spec["stem"])
        if only_stems is not None and stem not in only_stems:
            continue
        slug = str(spec["ph_slug"])
        trip = fetch_polyhaven_triplet(slug, str(spec["ph_res"]), cache_dir)
        downloaded_slugs.append(slug)
        task = dict(spec)
        task["triplet"] = trip
        scan_tasks.append(task)

    want_rug = only_stems is None or "vintage_rug" in only_stems
    rug_fibers: dict[str, dict[str, str]] = {}
    if want_rug:
        for role, (r_slug, r_res) in RUG_FIBER_SLUGS.items():
            rug_fibers[role] = fetch_polyhaven_triplet(r_slug, r_res, cache_dir)
            if r_slug not in downloaded_slugs:
                downloaded_slugs.append(r_slug)

    with tempfile.TemporaryDirectory(prefix="hd_scan_pbr_") as tmp_s:
        tmp_p = Path(tmp_s)
        worker_py = tmp_p / "bpy_grade_worker.py"
        job_json = tmp_p / "grade_job.json"
        res_json = tmp_p / "grade_result.json"
        worker_py.write_text(BPY_GRADE_WORKER, encoding="utf-8")
        job_json.write_text(
            json.dumps(
                {
                    "textures_dir": str(tex_dir),
                    "quality": int(quality),
                    "scan_tasks": scan_tasks,
                    "build_vintage_rug": want_rug,
                    "rug_fibers": rug_fibers,
                    "result_json": str(res_json),
                },
                indent=2,
            ),
            encoding="utf-8",
        )
        proc = subprocess.run(
            [blender_bin, "-b", "--factory-startup", "--python-exit-code", "1", "-P", str(worker_py), "--", str(job_json)],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
        if proc.returncode != 0:
            raise RuntimeError(f"Blender PBR color-grading worker failed (rc={proc.returncode}):\n{proc.stdout}\n{proc.stderr}")
        res_doc = json.loads(res_json.read_text(encoding="utf-8"))

    manifest_p = refresh_manifest(tex_dir)
    lib_bytes = sum(f.stat().st_size for f in tex_dir.parent.rglob("*") if f.is_file())
    lib_mb = round(lib_bytes / (1024.0 * 1024.0), 2)
    return {
        "ok": True,
        "polyhaven_slugs": downloaded_slugs,
        "written_count": len(res_doc.get("written", [])),
        "written_files": res_doc.get("written", []),
        "manifest": manifest_p.name,
        "textures_library_mb": lib_mb,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Download & color-grade CC0 Poly Haven photogrammetry PBR maps.")
    parser.add_argument(
        "--textures-dir",
        type=Path,
        default=REPO_ROOT / "textures_library" / "textures",
        help="Target textures directory (default: textures_library/textures).",
    )
    parser.add_argument(
        "--cache-dir",
        type=Path,
        default=Path("/tmp/hd_polyhaven_pbr_cache"),
        help="Local download cache outside repository (default: /tmp/hd_polyhaven_pbr_cache).",
    )
    parser.add_argument("--quality", type=int, default=86, help="JPEG save quality 50..98 (default: 86).")
    parser.add_argument("--only", type=str, default="", help="Optional comma-separated stems to update.")
    args = parser.parse_args(argv)
    only_set = {s.strip() for s in args.only.split(",") if s.strip()} or None
    summary = run_fetch_and_grade(
        args.textures_dir,
        cache_dir=args.cache_dir,
        quality=args.quality,
        only_stems=only_set,
    )
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
