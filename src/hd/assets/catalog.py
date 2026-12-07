"""Open 3D furniture library search & download client (BlenderKit Free + Poly Haven CC0)."""

from __future__ import annotations

import json
import urllib.parse
import urllib.request
import uuid
from pathlib import Path

USER_AGENT = "HomeDesignKit/1.0 (https://github.com/AaronChen314/home_design)"
BLENDERKIT_SEARCH_URL = "https://www.blenderkit.com/api/v1/search/"
BLENDERKIT_ASSET_URL = "https://www.blenderkit.com/api/v1/assets/"
POLYHAVEN_ASSETS_URL = "https://api.polyhaven.com/assets?t=models"
POLYHAVEN_FILES_URL = "https://api.polyhaven.com/files/"


def _http_get_bytes(url: str, timeout: float = 30.0) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read()


def _http_get_json(url: str, timeout: float = 20.0) -> dict[str, object]:
    raw = _http_get_bytes(url, timeout=timeout)
    data = json.loads(raw.decode("utf-8"))
    if not isinstance(data, dict):
        raise ValueError(f"Expected JSON object from {url}, got {type(data).__name__}")
    return data


def search_blenderkit_models(
    query: str,
    *,
    limit: int = 8,
    max_mb: float = 85.0,
) -> list[dict[str, object]]:
    """Search free 3D furniture models on BlenderKit public catalog."""
    q_full = urllib.parse.quote_plus(f"{query.strip()} +asset_type:model +is_free:true")
    url = f"{BLENDERKIT_SEARCH_URL}?query={q_full}&page_size={max(limit * 2, 12)}"
    payload = _http_get_json(url)
    results = payload.get("results")
    if not isinstance(results, list):
        return []

    hits: list[dict[str, object]] = []
    for item in results:
        if not isinstance(item, dict) or not item.get("isFree") or item.get("assetType") != "model":
            continue
        files_size = int(item.get("filesSize") or 0)
        if files_size > max_mb * 1_000_000:
            continue
        files_map = {
            str(f.get("fileType")): str(f.get("downloadUrl"))
            for f in (item.get("files") or [])
            if isinstance(f, dict) and f.get("fileType") and f.get("downloadUrl")
        }
        if "gltf" not in files_map and "gltf_godot" not in files_map and "blend" not in files_map:
            continue
        params = item.get("dictParameters") if isinstance(item.get("dictParameters"), dict) else {}
        hits.append(
            {
                "ref": f"blenderkit:{item['id']}",
                "source": "blenderkit",
                "id": str(item["id"]),
                "name": str(item.get("name", "")),
                "dimensions_m": [
                    round(float(params.get("dimensionX") or 0.0), 3),
                    round(float(params.get("dimensionY") or 0.0), 3),
                    round(float(params.get("dimensionZ") or 0.0), 3),
                ],
                "face_count": params.get("faceCount"),
                "size_mb": round(files_size / 1_000_000, 2),
                "formats": sorted(k for k in ("gltf", "blend") if k in files_map or (k == "gltf" and "gltf_godot" in files_map)),
                "thumbnail_url": item.get("thumbnailMiddleUrl") or item.get("thumbnailSmallUrl"),
            }
        )
        if len(hits) >= limit:
            break
    return hits


def search_polyhaven_models(query: str, *, limit: int = 8) -> list[dict[str, object]]:
    """Search CC0 3D models on Poly Haven public catalog."""
    catalog = _http_get_json(POLYHAVEN_ASSETS_URL)
    tokens = [t.lower() for t in query.strip().split() if t.strip()]
    hits: list[dict[str, object]] = []
    for slug, meta in sorted(catalog.items()):
        if not isinstance(meta, dict):
            continue
        haystack = " ".join(
            [slug.lower(), str(meta.get("name", "")).lower(), *[str(x).lower() for x in meta.get("tags", [])], *[str(x).lower() for x in meta.get("categories", [])]]
        )
        if tokens and not all(tok in haystack for tok in tokens):
            continue
        hits.append(
            {
                "ref": f"polyhaven:{slug}",
                "source": "polyhaven",
                "id": slug,
                "name": str(meta.get("name", slug)),
                "categories": meta.get("categories", []),
                "tags": list(meta.get("tags", []))[:6],
            }
        )
        if len(hits) >= limit:
            break
    return hits


def search_models(query: str, *, source: str = "all", limit: int = 8) -> list[dict[str, object]]:
    """Search open 3D model catalogs across BlenderKit Free and/or Poly Haven CC0."""
    src = source.strip().lower()
    if src == "blenderkit":
        return search_blenderkit_models(query, limit=limit)
    if src == "polyhaven":
        return search_polyhaven_models(query, limit=limit)
    if src == "all":
        half = max(1, limit // 2)
        bk = search_blenderkit_models(query, limit=limit - half)
        ph = search_polyhaven_models(query, limit=half)
        return (bk + ph)[:limit]
    raise ValueError(f"Unsupported 3D catalog source '{source}'; expected blenderkit, polyhaven, or all")


def _download_blenderkit(asset_uuid: str, dest_dir: Path) -> Path:
    item = _http_get_json(f"{BLENDERKIT_ASSET_URL}{urllib.parse.quote(asset_uuid)}/")
    if not item.get("files"):
        raise ValueError(f"BlenderKit free model '{asset_uuid}' returned no downloadable files")

    files_map = {
        str(f.get("fileType")): str(f.get("downloadUrl"))
        for f in (item.get("files") or [])
        if isinstance(f, dict) and f.get("fileType") and f.get("downloadUrl")
    }
    dl_api = files_map.get("gltf") or files_map.get("gltf_godot") or files_map.get("blend")
    if not dl_api:
        raise ValueError(f"BlenderKit asset '{asset_uuid}' exposes no gltf or blend download endpoint")

    scene_uuid = str(uuid.uuid4())
    sep = "&" if "?" in dl_api else "?"
    dl_meta = _http_get_json(f"{dl_api}{sep}scene_uuid={scene_uuid}")
    cdn_url = str(dl_meta.get("filePath") or "")
    if not cdn_url:
        fps = dl_meta.get("filePaths")
        if isinstance(fps, list) and fps and isinstance(fps[0], dict):
            cdn_url = str(fps[0].get("url") or "")
    if not cdn_url:
        raise RuntimeError(f"Failed to resolve CDN URL for BlenderKit asset '{asset_uuid}'")

    url_path = urllib.parse.urlparse(cdn_url).path.lower()
    ext = ".blend" if url_path.endswith(".blend") else ".glb"
    dest_dir.mkdir(parents=True, exist_ok=True)
    out_file = dest_dir / f"raw_source{ext}"
    if not out_file.exists() or out_file.stat().st_size < 256:
        out_file.write_bytes(_http_get_bytes(cdn_url, timeout=90.0))
    return out_file


def _download_polyhaven(slug: str, dest_dir: Path, res: str = "1k") -> Path:
    files_data = _http_get_json(f"{POLYHAVEN_FILES_URL}{urllib.parse.quote(slug)}")
    fmt_block = files_data.get("gltf") or files_data.get("blend")
    if not isinstance(fmt_block, dict):
        raise ValueError(f"Poly Haven model '{slug}' has no gltf or blend format block")
    res_block = fmt_block.get(res) or next(iter(fmt_block.values()))
    if not isinstance(res_block, dict):
        raise ValueError(f"Malformed resolution block for Poly Haven model '{slug}'")
    main_key = "gltf" if "gltf" in res_block else ("blend" if "blend" in res_block else next(iter(res_block.keys())))
    main_info = res_block[main_key]
    if not isinstance(main_info, dict) or not main_info.get("url"):
        raise RuntimeError(f"Missing primary download URL for Poly Haven model '{slug}'")

    dest_dir.mkdir(parents=True, exist_ok=True)
    main_url = str(main_info["url"])
    main_name = Path(urllib.parse.urlparse(main_url).path).name
    out_file = dest_dir / main_name
    if not out_file.exists():
        out_file.write_bytes(_http_get_bytes(main_url, timeout=90.0))

    includes = main_info.get("include")
    if isinstance(includes, dict):
        for rel_path, inc_meta in includes.items():
            if isinstance(inc_meta, dict) and inc_meta.get("url"):
                inc_dest = dest_dir / str(rel_path)
                inc_dest.parent.mkdir(parents=True, exist_ok=True)
                if not inc_dest.exists():
                    inc_dest.write_bytes(_http_get_bytes(str(inc_meta["url"]), timeout=60.0))
    return out_file


def download_catalog_model(source_ref: str, dest_dir: Path) -> Path:
    """Download a model by 'blenderkit:<uuid>' or 'polyhaven:<slug>' into `dest_dir`."""
    raw = source_ref.strip()
    if ":" in raw:
        provider, ident = raw.split(":", 1)
    else:
        provider, ident = ("blenderkit" if len(raw) == 36 and raw.count("-") == 4 else "polyhaven"), raw
    p = provider.strip().lower()
    if p == "blenderkit":
        return _download_blenderkit(ident.strip(), dest_dir)
    if p == "polyhaven":
        return _download_polyhaven(ident.strip(), dest_dir)
    raise ValueError(f"Unknown 3D model provider '{provider}' in '{source_ref}'")
