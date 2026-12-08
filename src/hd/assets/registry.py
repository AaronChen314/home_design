"""Cross-project verified 3D asset whitelist registry (pure deterministic JSON + file copy)."""

from __future__ import annotations

import json
import shutil
from pathlib import Path

from hd.assets.normalizer import prep_asset

_LOCAL_BUILD_KEYS = {"source_path", "script_path", "prep_script", "meta_json"}
_ASSET_PATH_KEYS = ("normalized_glb", "normalized_blend", "preview_png", "quad_preview_png")


def default_library_dir(repo_root: Path | None = None) -> Path:
    """Return default cross-project verified asset library root (<repo_root>/assets_library)."""
    root = repo_root.resolve() if repo_root is not None else Path(__file__).resolve().parents[3]
    return root / "assets_library"


def _load_index_map(index_path: Path) -> dict[str, dict[str, object]]:
    raw = json.loads(index_path.read_text(encoding="utf-8"))
    if isinstance(raw, dict) and isinstance(raw.get("assets"), dict):
        return {str(k): dict(v) for k, v in raw["assets"].items() if isinstance(v, dict)}
    if isinstance(raw, list):
        return {str(item["asset_id"]): dict(item) for item in raw if isinstance(item, dict) and "asset_id" in item}
    raise ValueError(f"Malformed verified asset library index at {index_path}")


def _save_index_map(index_path: Path, assets_map: dict[str, dict[str, object]]) -> None:
    payload = {"schema_version": "1.0", "assets": {k: assets_map[k] for k in sorted(assets_map)}}
    index_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def _resolve_lib_path(raw_val: object, asset_id: str, lib_root: Path) -> str | None:
    if not isinstance(raw_val, str) or not raw_val.strip():
        return None
    cand = Path(raw_val)
    if not cand.is_absolute():
        return str((lib_root / cand).resolve())
    if cand.is_file():
        return str(cand.resolve())
    fallback = lib_root / asset_id / cand.name
    return str(fallback.resolve()) if fallback.is_file() else str(cand)


def _resolve_lib_entry(entry: dict[str, object], lib_root: Path) -> dict[str, object]:
    aid = str(entry.get("asset_id", ""))
    out = dict(entry)
    for key in _ASSET_PATH_KEYS:
        if key in entry or key != "normalized_blend":
            out[key] = _resolve_lib_path(entry.get(key), aid, lib_root)
    return out


def _copy_opt(src: Path, dst: Path) -> bool:
    if not src.is_file():
        return False
    if src.resolve() != dst.resolve():
        shutil.copy2(src, dst)
    return True


def register_verified_asset(
    asset_dir: Path, *, category: str, tags: list[str] | None = None,
    library_dir: Path | None = None, notes: str = "",
) -> dict[str, object]:
    """Promote a visually verified normalized asset folder into the cross-project whitelist library."""
    if not asset_dir.is_dir():
        raise FileNotFoundError(f"Asset directory not found: {asset_dir}")
    meta_path = asset_dir / "meta.json"
    if not meta_path.is_file():
        raise FileNotFoundError(f"Asset meta.json not found: {meta_path}")
    clean_cat = category.strip()
    if not clean_cat:
        raise ValueError("Verified asset category must not be empty")

    meta = json.loads(meta_path.read_text(encoding="utf-8"))
    if not isinstance(meta, dict):
        raise ValueError(f"Expected JSON object in {meta_path}")
    asset_id = str(meta.get("asset_id") or asset_dir.name).strip()
    if not asset_id:
        raise ValueError(f"Missing asset_id in {meta_path}")

    norm_src = asset_dir / f"{asset_id}_norm.glb"
    if not norm_src.is_file():
        raise FileNotFoundError(f"Normalized GLB not found for '{asset_id}': {norm_src}")

    raw_size = meta.get("target_size_mm")
    if not isinstance(raw_size, list) or len(raw_size) != 3:
        raise ValueError(f"Invalid target_size_mm in {meta_path}: {raw_size}")
    target_size_mm = [float(raw_size[0]), float(raw_size[1]), float(raw_size[2])]
    if any(v <= 0 for v in target_size_mm):
        raise ValueError(f"All asset dimensions must be > 0mm in {meta_path}, got {target_size_mm}")

    lib_root = (library_dir if library_dir is not None else default_library_dir()).resolve()
    dest_dir = lib_root / asset_id
    dest_dir.mkdir(parents=True, exist_ok=True)

    _copy_opt(norm_src, dest_dir / f"{asset_id}_norm.glb")
    has_blend = _copy_opt(asset_dir / f"{asset_id}_norm.blend", dest_dir / f"{asset_id}_norm.blend")
    has_prev = _copy_opt(asset_dir / f"{asset_id}_preview.png", dest_dir / f"{asset_id}_preview.png")
    has_quad = _copy_opt(asset_dir / f"{asset_id}_quad_preview.png", dest_dir / f"{asset_id}_quad_preview.png")

    hygiene_src = asset_dir / "hygiene_report.json"
    hygiene_report = meta.get("hygiene_report")
    if not isinstance(hygiene_report, dict) and hygiene_src.is_file():
        hygiene_report = json.loads(hygiene_src.read_text(encoding="utf-8"))
    _copy_opt(hygiene_src, dest_dir / "hygiene_report.json")

    clean_tags = list(dict.fromkeys(str(t).strip() for t in (tags or []) if str(t).strip()))
    stored_entry: dict[str, object] = {
        "asset_id": asset_id,
        "category": clean_cat,
        "tags": clean_tags,
        "target_size_mm": target_size_mm,
        "align_front_deg": float(meta.get("align_front_deg", 0.0)),
        "preserve_xy_aspect": bool(meta.get("preserve_xy_aspect", False)),
        "hygiene_report": hygiene_report,
        "notes": notes.strip(),
        "normalized_glb": f"{asset_id}/{asset_id}_norm.glb",
        "preview_png": f"{asset_id}/{asset_id}_preview.png" if has_prev else None,
        "quad_preview_png": f"{asset_id}/{asset_id}_quad_preview.png" if has_quad else None,
    }
    if has_blend:
        stored_entry["normalized_blend"] = f"{asset_id}/{asset_id}_norm.blend"
    clean_meta = {k: v for k, v in meta.items() if k not in _LOCAL_BUILD_KEYS and k != "normalized_blend"}
    lib_meta: dict[str, object] = {**clean_meta, **stored_entry, "verified": True}
    (dest_dir / "meta.json").write_text(json.dumps(lib_meta, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    index_path = lib_root / "index.json"
    assets_map = _load_index_map(index_path) if index_path.is_file() else {}
    assets_map[asset_id] = stored_entry
    _save_index_map(index_path, assets_map)
    resolved_entry = _resolve_lib_entry(stored_entry, lib_root)
    return {"ok": True, "library_dir": str(lib_root), "index_json": str(index_path), **resolved_entry}


def search_verified_library(
    query: str = "",
    *,
    category: str | None = None,
    library_dir: Path | None = None,
) -> list[dict[str, object]]:
    """Search verified asset library by case-insensitive substring/tokens across id, category, tags, notes."""
    lib_root = (library_dir if library_dir is not None else default_library_dir()).resolve()
    index_path = lib_root / "index.json"
    if not index_path.is_file():
        return []
    assets_map = _load_index_map(index_path)
    cat_filter = category.strip().lower() if category and category.strip() else None
    q = query.strip().lower()
    q_tokens = [tok for tok in q.replace(",", " ").split() if tok]

    scored: list[tuple[int, str, dict[str, object]]] = []
    for aid, entry in assets_map.items():
        ecat = str(entry.get("category", ""))
        if cat_filter is not None and ecat.lower() != cat_filter:
            continue
        if not q:
            scored.append((0, aid, entry))
            continue
        etags = entry.get("tags")
        tag_str = " ".join(str(t) for t in etags) if isinstance(etags, list) else ""
        haystack = f"{aid} {ecat} {tag_str} {entry.get('notes', '')}".lower()
        if q in haystack:
            scored.append((0, aid, entry))
        elif all(tok in haystack for tok in q_tokens):
            scored.append((1, aid, entry))

    scored.sort(key=lambda item: (item[0], item[1]))
    return [_resolve_lib_entry(item[2], lib_root) for item in scored]


def use_verified_asset(
    asset_id: str,
    target_assets_dir: Path,
    *,
    size_mm: tuple[float, float, float] | None = None,
    library_dir: Path | None = None,
) -> dict[str, object]:
    """Copy a verified asset into target_assets_dir (<10ms fast-copy if size matches within 1mm, else rescale)."""
    lib_root = (library_dir if library_dir is not None else default_library_dir()).resolve()
    index_path = lib_root / "index.json"
    if not index_path.is_file():
        raise FileNotFoundError(f"Verified asset library index not found: {index_path}")
    assets_map = _load_index_map(index_path)
    if asset_id not in assets_map:
        raise KeyError(f"Verified asset '{asset_id}' not found in {index_path}")

    entry = _resolve_lib_entry(assets_map[asset_id], lib_root)
    src_dir = lib_root / asset_id
    glb_str = entry.get("normalized_glb")
    src_glb = Path(glb_str) if isinstance(glb_str, str) and glb_str else (src_dir / f"{asset_id}_norm.glb")
    if not src_glb.is_file():
        src_glb = src_dir / f"{asset_id}_norm.glb"
    if not src_glb.is_file():
        raise FileNotFoundError(f"Verified asset GLB missing in library: {src_glb}")

    raw_stored = entry.get("target_size_mm")
    if not isinstance(raw_stored, list) or len(raw_stored) != 3:
        raise ValueError(f"Invalid target_size_mm for '{asset_id}' in {index_path}: {raw_stored}")
    stored_mm = (float(raw_stored[0]), float(raw_stored[1]), float(raw_stored[2]))
    if size_mm is not None and any(v <= 0 for v in size_mm):
        raise ValueError(f"All asset dimensions must be > 0mm, got {size_mm}")

    blend_str = entry.get("normalized_blend")
    src_blend = Path(blend_str) if isinstance(blend_str, str) and blend_str else (src_dir / f"{asset_id}_norm.blend")
    if not src_blend.is_file():
        src_blend = src_dir / f"{asset_id}_norm.blend"

    same_size = size_mm is None or all(abs(float(size_mm[i]) - stored_mm[i]) <= 1.0 for i in range(3))
    if not same_size and size_mm is not None:
        res = prep_asset(
            src_blend if src_blend.is_file() else src_glb, asset_id, size_mm, target_assets_dir,
            align_front_deg=0.0, preserve_xy_aspect=bool(entry.get("preserve_xy_aspect", False)),
            save_blend=src_blend.is_file(),
        )
        return {**res, "from_verified_library": True, "fast_copied": False, "rescaled": True}

    dest_dir = target_assets_dir / asset_id
    dest_dir.mkdir(parents=True, exist_ok=True)
    dest_glb = dest_dir / f"{asset_id}_norm.glb"
    _copy_opt(src_glb, dest_glb)
    dest_blend = dest_dir / f"{asset_id}_norm.blend"
    has_blend = _copy_opt(src_blend, dest_blend)

    prev_str = entry.get("preview_png")
    src_prev = Path(prev_str) if isinstance(prev_str, str) and prev_str else (src_dir / f"{asset_id}_preview.png")
    dest_prev = dest_dir / f"{asset_id}_preview.png"
    _copy_opt(src_prev if src_prev.is_file() else (src_dir / f"{asset_id}_preview.png"), dest_prev)

    quad_str = entry.get("quad_preview_png")
    src_quad = Path(quad_str) if isinstance(quad_str, str) and quad_str else (src_dir / f"{asset_id}_quad_preview.png")
    dest_quad = dest_dir / f"{asset_id}_quad_preview.png"
    has_quad = _copy_opt(src_quad if src_quad.is_file() else (src_dir / f"{asset_id}_quad_preview.png"), dest_quad)
    _copy_opt(src_dir / "hygiene_report.json", dest_dir / "hygiene_report.json")

    src_meta_path = src_dir / "meta.json"
    raw_base = json.loads(src_meta_path.read_text(encoding="utf-8")) if src_meta_path.is_file() else {}
    base_meta = {k: v for k, v in raw_base.items() if k not in _LOCAL_BUILD_KEYS} if isinstance(raw_base, dict) else {}
    final_mm = list(size_mm) if size_mm is not None else list(stored_mm)
    dest_meta: dict[str, object] = {
        **base_meta,
        "asset_id": asset_id,
        "source_path": str(src_glb.resolve()),
        "target_size_mm": [float(final_mm[0]), float(final_mm[1]), float(final_mm[2])],
        "align_front_deg": 0.0,
        "normalized_glb": str(dest_glb),
        "normalized_blend": str(dest_blend) if has_blend else None,
        "preview_png": str(dest_prev),
        "quad_preview_png": str(dest_quad) if has_quad else None,
        "hygiene_report": entry.get("hygiene_report"),
        "blender_executed": False,
        "from_verified_library": True,
        "fast_copied": True,
        "rescaled": False,
    }
    dest_meta_path = dest_dir / "meta.json"
    dest_meta_path.write_text(json.dumps(dest_meta, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return {"ok": True, **dest_meta, "meta_json": str(dest_meta_path)}
