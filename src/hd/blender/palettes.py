"""Declarative interior designer style palettes & custom JSON palette resolver."""

from __future__ import annotations

import copy
import json
from pathlib import Path

from hd.schema import StyleSpec

DEFAULT_WALL_HEX = "#F5F2EB"

PALETTE_ALIASES: dict[str, str] = {
    "old_money": "old_money_emerald",
    "old_money_quiet_luxury": "old_money_emerald",
    "midcentury_walnut": "old_money_emerald",
}

BUILTIN_PALETTES: dict[str, dict[str, object]] = {
    "old_money_emerald": {
        "name": "old_money_emerald",
        "label": "Old-Money Emerald & Smoked Walnut",
        "color_temp_k": 3500,
        "overrides": {
            "wall": {"hex": "#EAE2D5", "rough": 0.78, "tex_stem": "limewash_plaster"},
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
        },
    },
    "french_cream": {
        "name": "french_cream",
        "label": "Parisian Haussmann Cream Luxury",
        "color_temp_k": 3300,
        "overrides": {
            "wall": {"hex": "#F5EFE6", "rough": 0.74, "tex_stem": "limewash_plaster"},
            "obstacle": {"hex": "#F2EBE0", "rough": 0.68, "tex_stem": "limewash_plaster"},
            "oak_floor": {"hex": "#D9C3A3", "rough": 0.32, "tex_stem": "basketweave_parquet", "coat": [0.24, 0.26]},
            "wet_floor": {"hex": "#EAE0D0", "rough": 0.34, "tex_stem": "roman_travertine"},
            "stone_sill": {"hex": "#EAE0D0", "rough": 0.22, "tex_stem": "roman_travertine"},
            "walnut": {"hex": "#8C6747", "rough": 0.30, "tex_stem": "smoked_walnut", "coat": [0.24, 0.26]},
            "door": {"hex": "#EFE7DA", "rough": 0.24, "tex_stem": "limewash_plaster", "coat": [0.46, 0.14]},
            "jade_marble": {"hex": "#EFE9DD", "rough": 0.12, "tex_stem": "warm_calacatta", "coat": [0.82, 0.05]},
            "jade_lit": {"hex": "#F5EFE2", "rough": 0.15, "tex_stem": "warm_calacatta"},
            "warm_marble": {"hex": "#F3EDE2", "rough": 0.11, "tex_stem": "warm_calacatta", "coat": [0.82, 0.05]},
            "cognac": {"hex": "#B8946E", "rough": 0.40, "tex_stem": "cognac_leather", "coat": [0.18, 0.36], "sheen": 0.24},
            "brass": {"hex": "#D1B178", "rough": 0.20},
            "metal": {"hex": "#D1B178", "rough": 0.22},
            "sofa": {"hex": "#F4EFE6", "rough": 0.88, "tex_stem": "cream_boucle", "sheen": 0.66},
            "fabric_white": {"hex": "#F8F4EC", "rough": 0.84, "tex_stem": "cream_boucle", "sheen": 0.62},
            "curtain": {"hex": "#E8DFD1", "rough": 0.85, "tex_stem": "cream_boucle", "sheen": 0.62},
            "headboard": {"hex": "#EDE4D6", "rough": 0.42, "tex_stem": "limewash_plaster", "sheen": 0.55},
        },
    },
    "minimal_microcement": {
        "name": "minimal_microcement",
        "label": "Modern Architectural Microcement",
        "color_temp_k": 3800,
        "overrides": {
            "wall": {"hex": "#DFDCD6", "rough": 0.84, "tex_stem": "limewash_plaster"},
            "obstacle": {"hex": "#DBD7D0", "rough": 0.82, "tex_stem": "limewash_plaster"},
            "oak_floor": {"hex": "#BFB29F", "rough": 0.42, "tex_stem": "basketweave_parquet", "coat": [0.10, 0.38]},
            "wet_floor": {"hex": "#C9C5BE", "rough": 0.46, "tex_stem": "roman_travertine"},
            "stone_sill": {"hex": "#C9C5BE", "rough": 0.30, "tex_stem": "roman_travertine"},
            "walnut": {"hex": "#2E2622", "rough": 0.36, "tex_stem": "smoked_walnut", "coat": [0.14, 0.32]},
            "door": {"hex": "#D6D1C9", "rough": 0.44, "tex_stem": "limewash_plaster", "coat": [0.08, 0.36]},
            "jade_marble": {"hex": "#E8E4DC", "rough": 0.18, "tex_stem": "warm_calacatta", "coat": [0.65, 0.08]},
            "jade_lit": {"hex": "#ECE8E0", "rough": 0.20, "tex_stem": "warm_calacatta"},
            "warm_marble": {"hex": "#EAE6DE", "rough": 0.16, "tex_stem": "warm_calacatta", "coat": [0.68, 0.08]},
            "cognac": {"hex": "#4A3F39", "rough": 0.44, "tex_stem": "cognac_leather", "coat": [0.12, 0.40], "sheen": 0.18},
            "brass": {"hex": "#332E2B", "rough": 0.28},
            "metal": {"hex": "#3A3430", "rough": 0.28},
            "sofa": {"hex": "#E5DFD5", "rough": 0.90, "tex_stem": "cream_boucle", "sheen": 0.58},
            "fabric_white": {"hex": "#EAE5DC", "rough": 0.86, "tex_stem": "cream_boucle", "sheen": 0.56},
            "curtain": {"hex": "#D4CEC4", "rough": 0.88, "tex_stem": "cream_boucle", "sheen": 0.56},
            "headboard": {"hex": "#CFC9BF", "rough": 0.52, "tex_stem": "limewash_plaster", "sheen": 0.48},
        },
    },
    "oriental_quiet_luxury": {
        "name": "oriental_quiet_luxury",
        "label": "Song-Style Oriental Quiet Luxury",
        "color_temp_k": 3000,
        "overrides": {
            "wall": {"hex": "#EDE6DA", "rough": 0.82, "tex_stem": "limewash_plaster"},
            "obstacle": {"hex": "#E8E0D2", "rough": 0.78, "tex_stem": "limewash_plaster"},
            "oak_floor": {"hex": "#AD8762", "rough": 0.36, "tex_stem": "basketweave_parquet", "coat": [0.18, 0.30]},
            "wet_floor": {"hex": "#DDD1BF", "rough": 0.40, "tex_stem": "roman_travertine"},
            "stone_sill": {"hex": "#DDD1BF", "rough": 0.26, "tex_stem": "roman_travertine"},
            "walnut": {"hex": "#3D2618", "rough": 0.30, "tex_stem": "smoked_walnut", "coat": [0.22, 0.28]},
            "door": {"hex": "#E3D7C3", "rough": 0.34, "tex_stem": "limewash_plaster", "coat": [0.28, 0.22]},
            "jade_marble": {"hex": "#BFCFC0", "rough": 0.14, "tex_stem": "cold_emerald_marble", "coat": [0.78, 0.06]},
            "jade_lit": {"hex": "#CFE0CF", "rough": 0.16, "tex_stem": "cold_emerald_marble"},
            "warm_marble": {"hex": "#ECE5D8", "rough": 0.14, "tex_stem": "warm_calacatta", "coat": [0.76, 0.06]},
            "cognac": {"hex": "#663A22", "rough": 0.38, "tex_stem": "cognac_leather", "coat": [0.20, 0.35], "sheen": 0.20},
            "brass": {"hex": "#A8844C", "rough": 0.28},
            "metal": {"hex": "#A8844C", "rough": 0.30},
            "sofa": {"hex": "#EAE2D3", "rough": 0.84, "tex_stem": "cream_boucle", "sheen": 0.68},
            "fabric_white": {"hex": "#F0E9DC", "rough": 0.82, "tex_stem": "cream_boucle", "sheen": 0.65},
            "curtain": {"hex": "#D8CCB8", "rough": 0.84, "tex_stem": "cream_boucle", "sheen": 0.64},
            "headboard": {"hex": "#DDD0BC", "rough": 0.46, "tex_stem": "limewash_plaster", "sheen": 0.56},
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


def _load_custom_palette(fp: Path, raw_name: str) -> dict[str, object]:
    raw = json.loads(fp.read_text(encoding="utf-8"))
    if not isinstance(raw, dict):
        raise ValueError(f"Custom palette file {fp} must contain a JSON object")
    base_key = PALETTE_ALIASES.get(str(raw.get("extends", "")), str(raw.get("extends", "")))
    merged_ovr: dict[str, dict[str, object]] = {}
    if base_key in BUILTIN_PALETTES:
        merged_ovr = copy.deepcopy(BUILTIN_PALETTES[base_key]["overrides"])  # type: ignore[arg-type]
    src_ovr = raw["overrides"] if isinstance(raw.get("overrides"), dict) else {
        k: v for k, v in raw.items() if isinstance(v, dict)
    }
    for mk, mv in src_ovr.items():
        if isinstance(mv, dict):
            cur = dict(merged_ovr.get(mk, {}))
            cur.update(mv)
            merged_ovr[mk] = cur
    return {
        "name": str(raw.get("name", raw_name)),
        "label": str(raw.get("label", raw_name)),
        "source": str(fp),
        "overrides": merged_ovr,
    }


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
