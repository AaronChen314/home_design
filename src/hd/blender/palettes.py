"""Multi-channel declarative material baseline & custom JSON palette resolver (wall/ceiling/floor/wood/stone/metal/fabric)."""

from __future__ import annotations

import copy
import json
from pathlib import Path

from hd.schema import StyleSpec

DEFAULT_WALL_HEX = "#F5F2EB"

# Seven orthogonal aesthetic channels mapped to underlying Blender PBR slots.
STYLE_CHANNELS: dict[str, tuple[str, ...]] = {
    "wall": ("wall", "obstacle"),
    "ceiling": ("ceiling",),
    "floor": ("oak_floor", "wet_floor"),
    "wood": ("walnut", "door"),
    "stone": ("warm_marble", "jade_marble", "jade_lit", "stone_sill"),
    "metal": ("brass", "metal", "dark_metal"),
    "fabric": ("sofa", "fabric_white", "curtain", "headboard"),
}

PALETTE_ALIASES: dict[str, str] = {
    "neutral": "neutral_studio",
    "default": "neutral_studio",
    "clean_neutral": "neutral_studio",
    "old_money": "old_money_emerald",
    "old_money_quiet_luxury": "old_money_emerald",
    "midcentury_walnut": "old_money_emerald",
}

BUILTIN_PALETTES: dict[str, dict[str, object]] = {
    "neutral_studio": {
        "name": "neutral_studio",
        "label": "Zero-Bias Neutral Architectural Baseline",
        "color_temp_k": 3500,
        "overrides": {
            "wall": {"hex": "#F2EFE9", "rough": 0.82, "tex_stem": "limewash_plaster", "tint": 0.85},
            "ceiling": {"hex": "#F7F5F0", "rough": 0.86, "tex_stem": ""},
            "obstacle": {"hex": "#EFECE6", "rough": 0.80, "tex_stem": "limewash_plaster", "tint": 0.85},
            "oak_floor": {"hex": "#CBB9A0", "rough": 0.38, "tex_stem": "", "coat": [0.16, 0.32]},
            "wet_floor": {"hex": "#E5DFD4", "rough": 0.36, "tex_stem": "roman_travertine"},
            "stone_sill": {"hex": "#E5DFD4", "rough": 0.26, "tex_stem": "roman_travertine"},
            "walnut": {"hex": "#A68B6B", "rough": 0.36, "tex_stem": "", "coat": [0.18, 0.30]},
            "door": {"hex": "#EFECE6", "rough": 0.34, "tex_stem": "", "coat": [0.22, 0.24]},
            "warm_marble": {"hex": "#ECE7DD", "rough": 0.16, "tex_stem": "warm_calacatta", "coat": [0.76, 0.06]},
            "jade_marble": {"hex": "#ECE7DD", "rough": 0.16, "tex_stem": "warm_calacatta", "coat": [0.76, 0.06]},
            "jade_lit": {"hex": "#F2EDE3", "rough": 0.18, "tex_stem": "warm_calacatta"},
            "cognac": {"hex": "#8C6F56", "rough": 0.42, "tex_stem": "", "sheen": 0.20},
            "brass": {"hex": "#33302E", "rough": 0.30},
            "metal": {"hex": "#33302E", "rough": 0.30},
            "sofa": {"hex": "#EAE5DC", "rough": 0.86, "tex_stem": "linen_voile", "sheen": 0.65},
            "fabric_white": {"hex": "#F2EFE9", "rough": 0.84, "tex_stem": "linen_voile", "sheen": 0.62},
            "curtain": {"hex": "#E3DDD2", "rough": 0.86, "tex_stem": "linen_voile", "sheen": 0.62},
            "headboard": {"hex": "#E2DBD0", "rough": 0.56, "tex_stem": "linen_voile", "sheen": 0.54},
        },
    },
    "old_money_emerald": {
        "name": "old_money_emerald",
        "label": "Old-Money Emerald & Smoked Walnut",
        "color_temp_k": 3500,
        "overrides": {
            "wall": {"hex": "#EAE2D5", "rough": 0.78, "tex_stem": "limewash_plaster"},
            "ceiling": {"hex": "#F2ECE2", "rough": 0.84, "tex_stem": ""},
            "oak_floor": {"hex": "#C8AF8F", "rough": 0.34, "tex_stem": "basketweave_parquet", "coat": [0.22, 0.28]},
            "wet_floor": {"hex": "#DDD1BF", "rough": 0.38, "tex_stem": "roman_travertine"},
            "stone_sill": {"hex": "#DDD1BF", "rough": 0.24, "tex_stem": "roman_travertine"},
            "walnut": {"hex": "#462D1D", "rough": 0.28, "tex_stem": "smoked_walnut", "coat": [0.26, 0.24]},
            "door": {"hex": "#DDD0BC", "rough": 0.26, "tex_stem": "limewash_plaster", "coat": [0.42, 0.16]},
            "jade_marble": {"hex": "#C6D3C5", "rough": 0.12, "tex_stem": "cold_emerald_marble", "coat": [0.82, 0.05]},
            "jade_lit": {"hex": "#D6E3D5", "rough": 0.15, "tex_stem": "cold_emerald_marble"},
            "warm_marble": {"hex": "#EFE9DD", "rough": 0.12, "tex_stem": "warm_calacatta", "coat": [0.80, 0.05]},
            "cognac": {"hex": "#7A4324", "rough": 0.36, "tex_stem": "cognac_leather", "coat": [0.22, 0.34], "sheen": 0.20},
            "brass": {"hex": "#C29B5C", "rough": 0.22},
            "sofa": {"hex": "#EDE6DA", "rough": 0.88, "tex_stem": "cream_boucle", "sheen": 0.62},
            "fabric_white": {"hex": "#F3EDE2", "rough": 0.84, "tex_stem": "cream_boucle", "sheen": 0.62},
            "curtain": {"hex": "#C8B8A1", "rough": 0.86, "tex_stem": "cream_boucle", "sheen": 0.62},
        },
    },
    "french_cream": {
        "name": "french_cream",
        "label": "Parisian Haussmann Cream",
        "color_temp_k": 3300,
        "overrides": {
            "wall": {"hex": "#F5EFE6", "rough": 0.74, "tex_stem": "limewash_plaster"},
            "ceiling": {"hex": "#FAF6F0", "rough": 0.82, "tex_stem": ""},
            "obstacle": {"hex": "#F2EBE0", "rough": 0.68, "tex_stem": "limewash_plaster"},
            "oak_floor": {"hex": "#D9C3A3", "rough": 0.32, "tex_stem": "basketweave_parquet", "tint": 0.42, "coat": [0.24, 0.26]},
            "wet_floor": {"hex": "#EAE0D0", "rough": 0.34, "tex_stem": "roman_travertine"},
            "stone_sill": {"hex": "#EAE0D0", "rough": 0.22, "tex_stem": "roman_travertine"},
            "walnut": {"hex": "#8C6747", "rough": 0.30, "tex_stem": "", "coat": [0.24, 0.26]},
            "door": {"hex": "#EFE7DA", "rough": 0.24, "tex_stem": "", "coat": [0.44, 0.14]},
            "jade_marble": {"hex": "#EFE9DD", "rough": 0.12, "tex_stem": "warm_calacatta", "coat": [0.82, 0.05]},
            "jade_lit": {"hex": "#F5EFE2", "rough": 0.15, "tex_stem": "warm_calacatta"},
            "warm_marble": {"hex": "#F3EDE2", "rough": 0.11, "tex_stem": "warm_calacatta", "coat": [0.82, 0.05]},
            "cognac": {"hex": "#B8946E", "rough": 0.40, "tex_stem": "", "coat": [0.18, 0.36], "sheen": 0.24},
            "brass": {"hex": "#D1B178", "rough": 0.20},
            "metal": {"hex": "#D1B178", "rough": 0.22},
            "sofa": {"hex": "#F4EFE6", "rough": 0.88, "tex_stem": "cream_boucle", "sheen": 0.66},
            "fabric_white": {"hex": "#F8F4EC", "rough": 0.84, "tex_stem": "linen_voile", "sheen": 0.62},
            "curtain": {"hex": "#E8DFD1", "rough": 0.85, "tex_stem": "linen_voile", "sheen": 0.62},
            "headboard": {"hex": "#EDE4D6", "rough": 0.48, "tex_stem": "linen_voile", "sheen": 0.55},
        },
    },
    "minimal_microcement": {
        "name": "minimal_microcement",
        "label": "Modern Architectural Microcement",
        "color_temp_k": 3800,
        "overrides": {
            "wall": {"hex": "#DFDCD6", "rough": 0.84, "tex_stem": "limewash_plaster"},
            "ceiling": {"hex": "#E5E2DC", "rough": 0.86, "tex_stem": "limewash_plaster"},
            "obstacle": {"hex": "#DBD7D0", "rough": 0.82, "tex_stem": "limewash_plaster"},
            "oak_floor": {"hex": "#BFB8AE", "rough": 0.48, "tex_stem": "limewash_plaster", "coat": [0.06, 0.42]},
            "wet_floor": {"hex": "#C9C5BE", "rough": 0.46, "tex_stem": "roman_travertine"},
            "stone_sill": {"hex": "#C9C5BE", "rough": 0.30, "tex_stem": "roman_travertine"},
            "walnut": {"hex": "#2E2622", "rough": 0.38, "tex_stem": "", "coat": [0.10, 0.34]},
            "door": {"hex": "#D6D1C9", "rough": 0.44, "tex_stem": "limewash_plaster", "coat": [0.06, 0.38]},
            "jade_marble": {"hex": "#E2DED6", "rough": 0.24, "tex_stem": "roman_travertine", "coat": [0.45, 0.14]},
            "jade_lit": {"hex": "#E8E4DC", "rough": 0.24, "tex_stem": "roman_travertine"},
            "warm_marble": {"hex": "#E4E0D8", "rough": 0.22, "tex_stem": "roman_travertine", "coat": [0.48, 0.14]},
            "cognac": {"hex": "#4A3F39", "rough": 0.46, "tex_stem": "", "coat": [0.10, 0.40], "sheen": 0.18},
            "brass": {"hex": "#332E2B", "rough": 0.28},
            "metal": {"hex": "#3A3430", "rough": 0.28},
            "sofa": {"hex": "#E5DFD5", "rough": 0.90, "tex_stem": "linen_voile", "sheen": 0.58},
            "fabric_white": {"hex": "#EAE5DC", "rough": 0.86, "tex_stem": "linen_voile", "sheen": 0.56},
            "curtain": {"hex": "#D4CEC4", "rough": 0.88, "tex_stem": "linen_voile", "sheen": 0.56},
            "headboard": {"hex": "#CFC9BF", "rough": 0.56, "tex_stem": "linen_voile", "sheen": 0.48},
        },
    },
    "oriental_quiet_luxury": {
        "name": "oriental_quiet_luxury",
        "label": "Song-Style Oriental Quiet Luxury",
        "color_temp_k": 3000,
        "overrides": {
            "wall": {"hex": "#EDE6DA", "rough": 0.82, "tex_stem": "limewash_plaster"},
            "ceiling": {"hex": "#F3EDE2", "rough": 0.85, "tex_stem": ""},
            "obstacle": {"hex": "#E8E0D2", "rough": 0.78, "tex_stem": "limewash_plaster"},
            "oak_floor": {"hex": "#AD8762", "rough": 0.38, "tex_stem": "", "coat": [0.16, 0.32]},
            "wet_floor": {"hex": "#DDD1BF", "rough": 0.40, "tex_stem": "roman_travertine"},
            "stone_sill": {"hex": "#DDD1BF", "rough": 0.26, "tex_stem": "roman_travertine"},
            "walnut": {"hex": "#3D2618", "rough": 0.32, "tex_stem": "smoked_walnut", "tint": 0.28, "coat": [0.18, 0.30]},
            "door": {"hex": "#E3D7C3", "rough": 0.36, "tex_stem": "", "coat": [0.22, 0.26]},
            "jade_marble": {"hex": "#E5DDD0", "rough": 0.22, "tex_stem": "roman_travertine", "coat": [0.52, 0.12]},
            "jade_lit": {"hex": "#ECE5D8", "rough": 0.22, "tex_stem": "roman_travertine"},
            "warm_marble": {"hex": "#ECE5D8", "rough": 0.20, "tex_stem": "roman_travertine", "coat": [0.55, 0.12]},
            "cognac": {"hex": "#663A22", "rough": 0.40, "tex_stem": "", "coat": [0.18, 0.36], "sheen": 0.20},
            "brass": {"hex": "#A8844C", "rough": 0.30},
            "metal": {"hex": "#A8844C", "rough": 0.30},
            "sofa": {"hex": "#EAE2D3", "rough": 0.84, "tex_stem": "linen_voile", "sheen": 0.68},
            "fabric_white": {"hex": "#F0E9DC", "rough": 0.82, "tex_stem": "linen_voile", "sheen": 0.65},
            "curtain": {"hex": "#D8CCB8", "rough": 0.84, "tex_stem": "linen_voile", "sheen": 0.64},
            "headboard": {"hex": "#DDD0BC", "rough": 0.50, "tex_stem": "linen_voile", "sheen": 0.56},
        },
    },
}


def _find_palettes_dir(anchor: Path | None) -> Path | None:
    if anchor is None:
        return None
    base = anchor.resolve()
    probes = [base] if base.is_dir() else [base.parent]
    probes.extend(list(probes[0].parents)[:4])
    for cand_root in probes:
        pdir = cand_root / "assets" / "palettes"
        if pdir.is_dir():
            return pdir
    return None


def list_palettes(project_dir: Path | None = None) -> list[str]:
    """Return canonical built-in palette names plus any `<project>/assets/palettes/*.json` stems."""
    names = list(BUILTIN_PALETTES.keys())
    pdir = _find_palettes_dir(project_dir)
    if pdir is not None:
        for fp in sorted(pdir.glob("*.json")):
            if fp.stem not in names:
                names.append(fp.stem)
    return names


def expand_channel_overrides(channels: dict[str, object]) -> dict[str, dict[str, object]]:
    """Expand 7-channel semantic specs (`wall/ceiling/floor/wood/stone/metal/fabric`) into PBR slots."""
    expanded: dict[str, dict[str, object]] = {}
    for ch_name, ch_val in channels.items():
        if not isinstance(ch_val, dict):
            continue
        if ch_name not in STYLE_CHANNELS:
            raise ValueError(f"Unknown style channel '{ch_name}'; valid channels: {sorted(STYLE_CHANNELS)}")
        for mat_key in STYLE_CHANNELS[ch_name]:
            expanded[mat_key] = dict(ch_val)
    return expanded


def _load_custom_palette(fp: Path, raw_name: str) -> dict[str, object]:
    raw = json.loads(fp.read_text(encoding="utf-8"))
    if not isinstance(raw, dict):
        raise ValueError(f"Custom palette file {fp} must contain a JSON object")
    ext_raw = str(raw.get("extends", "neutral_studio"))
    base_key = PALETTE_ALIASES.get(ext_raw, ext_raw)
    merged_ovr: dict[str, dict[str, object]] = (
        copy.deepcopy(BUILTIN_PALETTES[base_key]["overrides"]) if base_key in BUILTIN_PALETTES else {}  # type: ignore[arg-type]
    )
    if isinstance(raw.get("channels"), dict):
        for mk, mv in expand_channel_overrides(raw["channels"]).items():  # type: ignore[arg-type]
            merged_ovr[mk] = {**merged_ovr.get(mk, {}), **mv}
    reserved = {"name", "label", "extends", "channels", "overrides", "color_temp_k"}
    src_ovr = raw["overrides"] if isinstance(raw.get("overrides"), dict) else {
        k: v for k, v in raw.items() if k not in reserved and isinstance(v, dict)
    }
    for mk, mv in src_ovr.items():
        if isinstance(mv, dict):
            merged_ovr[mk] = {**merged_ovr.get(mk, {}), **mv}
    out: dict[str, object] = {"name": str(raw.get("name", raw_name)), "label": str(raw.get("label", raw_name)), "source": str(fp), "overrides": merged_ovr}
    if "color_temp_k" in raw:
        out["color_temp_k"] = int(raw["color_temp_k"])  # type: ignore[arg-type]
    return out


def resolve_palette_spec(style: StyleSpec, state_path: Path | None = None) -> dict[str, object]:
    """Resolve `StyleSpec` against `<project>/assets/palettes/<name>.json` or `BUILTIN_PALETTES`."""
    raw_name = style.palette_name.strip()
    pdir = _find_palettes_dir(state_path)
    custom_fp = (pdir / f"{raw_name}.json") if pdir is not None else None

    if custom_fp is not None and custom_fp.is_file():
        spec = _load_custom_palette(custom_fp, raw_name)
    else:
        canonical = PALETTE_ALIASES.get(raw_name, raw_name)
        if canonical not in BUILTIN_PALETTES:
            avail = list_palettes(state_path)
            raise ValueError(
                f"Unknown style palette '{raw_name}'; available palettes: {avail} (aliases: {sorted(PALETTE_ALIASES)})"
            )
        spec = copy.deepcopy(BUILTIN_PALETTES[canonical])
        spec["source"] = "builtin"

    spec["requested_name"] = raw_name
    spec["color_temp_k"] = int(style.color_temp_k)
    overrides: dict[str, dict[str, object]] = spec.setdefault("overrides", {})  # type: ignore[assignment]
    wall_hex = style.wall_color.strip()
    if wall_hex and wall_hex.upper() != DEFAULT_WALL_HEX:
        wall_entry = dict(overrides.get("wall", {}))
        wall_entry["hex"] = wall_hex
        overrides["wall"] = wall_entry
    return spec
