"""Multi-sheet DXF/DWG spatial clustering splitter and sheets_index.svg/.png generator."""

from __future__ import annotations

import json
from html import escape
from pathlib import Path

import ezdxf
from ezdxf import bbox as ez_bbox
from ezdxf import recover as ez_recover
from ezdxf.entities import DXFEntity
from pydantic import BaseModel

from hd.dwg.cad_svg import (
    build_layer_style_table,
    decode_cad_text,
    extract_cad_geometry,
    rasterize_svg_to_png,
)
from hd.dwg.converter import ensure_dxf, find_oda_converter


class SheetIsland(BaseModel):
    """Detected sub-sheet cluster in modelspace."""

    sheet_id: str
    title: str
    min_x: float
    min_y: float
    max_x: float
    max_y: float
    width_mm: float
    height_mm: float
    entity_count: int


SKIP_BOUND_TYPES = {"XLINE", "RAY", "VIEWPORT", "OLE2FRAME", "IMAGE", "WIPEOUT"}


def _is_missing_block_insert(entity: DXFEntity) -> bool:
    return (
        entity.dxftype() == "INSERT"
        and entity.doc is not None
        and entity.dxf.name not in entity.doc.blocks
    )


def entity_bounds_2d(entity: DXFEntity) -> tuple[float, float, float, float] | None:
    """Extract 2D bounding box (min_x, min_y, max_x, max_y) for an entity."""
    if entity.dxftype() in SKIP_BOUND_TYPES or _is_missing_block_insert(entity):
        return None
    box = ez_bbox.extents([entity], fast=True)
    if not box.has_data:
        return None
    return (float(box.extmin.x), float(box.extmin.y), float(box.extmax.x), float(box.extmax.y))


def _boxes_overlap_expanded(
    a: tuple[float, float, float, float],
    b: tuple[float, float, float, float],
    gap: float,
) -> bool:
    return not (a[2] + gap < b[0] or b[2] + gap < a[0] or a[3] + gap < b[1] or b[3] + gap < a[1])


def _extract_text_str(entity: DXFEntity) -> str:
    dxftype = entity.dxftype()
    if dxftype == "TEXT":
        return decode_cad_text(str(entity.dxf.text)).strip()
    if dxftype == "MTEXT":
        return decode_cad_text(str(entity.plain_text())).strip()
    return ""


def cluster_modelspace_sheets(
    dxf_path: Path,
    gap_mm: float = 2000.0,
) -> tuple[ezdxf.document.Drawing, list[tuple[SheetIsland, list[DXFEntity]]]]:
    """Cluster modelspace entities into sub-sheet islands by expanding AABBs by `gap_mm`."""
    try:
        doc = ezdxf.readfile(str(dxf_path))
    except (ezdxf.DXFError, ValueError):
        doc, _ = ez_recover.readfile(str(dxf_path))
    msp = doc.modelspace()

    items: list[tuple[DXFEntity, tuple[float, float, float, float]]] = []
    broken_inserts: list[DXFEntity] = []
    for ent in msp:
        if int(getattr(ent.dxf, "invisible", 0) or 0) != 0:
            continue
        if _is_missing_block_insert(ent):
            broken_inserts.append(ent)
            continue
        b = entity_bounds_2d(ent)
        if b is not None:
            items.append((ent, b))

    if not items:
        raise ValueError(f"No geometric entities with valid bounds found in {dxf_path}")

    n = len(items)
    parent = list(range(n))

    def find(x: int) -> int:
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    def union(a: int, b: int) -> None:
        ra, rb = find(a), find(b)
        if ra != rb:
            parent[rb] = ra

    order = sorted(range(n), key=lambda idx: items[idx][1][0])
    for pos_i, i in enumerate(order):
        bi = items[i][1]
        limit_x = bi[2] + gap_mm
        for pos_j in range(pos_i + 1, n):
            j = order[pos_j]
            bj = items[j][1]
            if bj[0] > limit_x:
                break
            if _boxes_overlap_expanded(bi, bj, gap_mm):
                union(i, j)

    groups: dict[int, list[tuple[DXFEntity, tuple[float, float, float, float]]]] = {}
    for idx, pair in enumerate(items):
        groups.setdefault(find(idx), []).append(pair)

    raw_islands: list[tuple[tuple[float, float, float, float], list[DXFEntity]]] = []
    for members in groups.values():
        xs = [v for m in members for v in (m[1][0], m[1][2])]
        ys = [v for m in members for v in (m[1][1], m[1][3])]
        raw_islands.append(((min(xs), min(ys), max(xs), max(ys)), [m[0] for m in members]))

    for ent in broken_inserts:
        if hasattr(ent.dxf, "insert"):
            ix, iy = float(ent.dxf.insert.x), float(ent.dxf.insert.y)
            for b, ents in raw_islands:
                if b[0] - gap_mm <= ix <= b[2] + gap_mm and b[1] - gap_mm <= iy <= b[3] + gap_mm:
                    ents.append(ent)
                    break

    raw_islands.sort(key=lambda g: (-round(g[0][3] / 5000.0), g[0][0]))

    results: list[tuple[SheetIsland, list[DXFEntity]]] = []
    for idx, (bounds, ents) in enumerate(raw_islands, start=1):
        min_x, min_y, max_x, max_y = bounds
        title_cands: list[tuple[float, str]] = []
        for ent in ents:
            txt = _extract_text_str(ent)
            if txt:
                eb = entity_bounds_2d(ent)
                y_pos = eb[1] if eb else min_y
                title_cands.append((y_pos, txt))
        title_cands.sort(key=lambda t: t[0])
        title = title_cands[0][1] if title_cands else f"Untitled Sheet {idx}"
        island = SheetIsland(
            sheet_id=f"sheet_{idx:02d}",
            title=title,
            min_x=round(min_x, 2),
            min_y=round(min_y, 2),
            max_x=round(max_x, 2),
            max_y=round(max_y, 2),
            width_mm=round(max_x - min_x, 2),
            height_mm=round(max_y - min_y, 2),
            entity_count=len(ents),
        )
        results.append((island, ents))
    return doc, results


def _render_sheets_index_svg(
    doc: ezdxf.document.Drawing,
    islands: list[tuple[SheetIsland, list[DXFEntity]]],
    out_svg: Path,
) -> Path | None:
    """Render overview SVG + PNG showing all clustered sub-sheets with decoded titles."""
    layer_info = build_layer_style_table(doc)
    g_min_x = min(isl.min_x for isl, _ in islands) - 1500.0
    g_min_y = min(isl.min_y for isl, _ in islands) - 2500.0
    g_max_x = max(isl.max_x for isl, _ in islands) + 1500.0
    g_max_y = max(isl.max_y for isl, _ in islands) + 2500.0
    vb_w = max(1000.0, g_max_x - g_min_x)
    vb_h = max(1000.0, g_max_y - g_min_y)
    sx = lambda x: x - g_min_x  # noqa: E731
    sy = lambda y: g_max_y - y  # noqa: E731

    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {vb_w:.1f} {vb_h:.1f}" '
        f'width="2200" height="{max(700, int(2200 * vb_h / vb_w))}" font-family="PingFang SC,Heiti SC,sans-serif">',
        f'<rect x="0" y="0" width="{vb_w:.1f}" height="{vb_h:.1f}" fill="#0B0F17"/>',
    ]
    for isl, ents in islands:
        rx, ry = sx(isl.min_x), sy(isl.max_y)
        rw, rh = max(100.0, isl.width_mm), max(100.0, isl.height_mm)
        parts.append(
            f'<rect x="{rx:.1f}" y="{ry:.1f}" width="{rw:.1f}" height="{rh:.1f}" '
            f'fill="#131B2B" stroke="#38BDF8" stroke-width="{vb_w * 0.002:.1f}" stroke-dasharray="300,150"/>'
        )
        geom = extract_cad_geometry(ents, doc, layer_info)
        for fill_hex, loops in geom["hatches"]:  # type: ignore[attr-defined]
            d_str = " ".join("M " + " L ".join(f"{sx(px):.1f} {sy(py):.1f}" for px, py in pts) + " Z" for pts in loops)
            parts.append(f'<path d="{d_str}" fill="{fill_hex}" fill-opacity="0.45" fill-rule="evenodd" stroke="none"/>')
        for _, col_hex, dash, pts, closed in geom["strokes"]:  # type: ignore[attr-defined]
            p_str = " ".join(f"{sx(px):.1f},{sy(py):.1f}" for px, py in pts)
            tag = "polygon" if closed else "polyline"
            parts.append(f'<{tag} points="{p_str}" fill="none" stroke="{col_hex}" stroke-width="{vb_w * 0.001:.1f}"{dash}/>')
        font_sz = max(350.0, vb_w * 0.015)
        parts.append(
            f'<text x="{sx(isl.min_x):.1f}" y="{sy(isl.min_y) + font_sz * 1.2:.1f}" fill="#FACC15" font-size="{font_sz:.1f}" font-weight="bold">'
            f'{escape(isl.sheet_id)}: {escape(isl.title)} ({isl.entity_count} ents)</text>'
        )
    parts.append("</svg>")
    out_svg.write_text("\n".join(parts), encoding="utf-8")
    return rasterize_svg_to_png(out_svg, width_px=2200)


def inspect_dwg(input_path: Path, out_dir: Path, gap_mm: float = 2000.0) -> dict[str, object]:
    """Inspect multi-sheet CAD drawing, cluster sub-sheets, and export index SVG/PNG + manifest."""
    out_dir.mkdir(parents=True, exist_ok=True)
    dxf_path, converter_used, conv_warning = ensure_dxf(input_path, out_dir / "_converted", out_dir / ".hd_logs")
    doc, islands = cluster_modelspace_sheets(dxf_path, gap_mm=gap_mm)
    missing_total = sum(1 for ent in doc.modelspace() if _is_missing_block_insert(ent))
    kept_missing = sum(1 for _, ents in islands for ent in ents if _is_missing_block_insert(ent))

    index_svg = out_dir / "sheets_index.svg"
    index_png = _render_sheets_index_svg(doc, islands, index_svg)

    manifest = {
        "source": str(input_path),
        "dxf_used": str(dxf_path),
        "converter_used": converter_used,
        "converter_warning": conv_warning,
        "paper_layouts": [decode_cad_text(lay.name) for lay in doc.layouts if lay.name != "Model"],
        "sheet_count": len(islands),
        "missing_block_inserts": missing_total,
        "dropped_orphan_inserts": missing_total - kept_missing,
        "sheets": [isl.model_dump() for isl, _ in islands],
        "sheets_index_svg": str(index_svg),
        "sheets_index_png": str(index_png) if index_png else None,
    }
    manifest_path = out_dir / "sheets_manifest.json"
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    return {
        "ok": True,
        "converter_used": converter_used,
        "converter_warning": conv_warning,
        "sheet_count": len(islands),
        "missing_block_inserts": missing_total,
        "sheets": [{"sheet_id": isl.sheet_id, "title": isl.title, "entities": isl.entity_count} for isl, _ in islands],
        "sheets_index_svg": str(index_svg),
        "sheets_index_png": str(index_png) if index_png else None,
        "manifest_json": str(manifest_path),
    }
