"""Single-sheet extraction, (0,0) anchor normalization, fidelity audit, and dual 1:1 SVG/PNG."""

from __future__ import annotations

import json
from pathlib import Path

import ezdxf
from ezdxf import path as ez_path
from ezdxf.entities import DXFEntity

from hd.dwg.audit import compute_fidelity_audit
from hd.dwg.beam_elev_hints import extract_elevation_and_beam_hints
from hd.dwg.cad_svg import build_layer_style_table, compute_visible_entity_bbox, decode_cad_text, extract_cad_geometry, render_cad_svg
from hd.dwg.converter import ensure_dxf
from hd.dwg.furn_extract import extract_furniture_hints
from hd.dwg.splitter import cluster_modelspace_sheets, entity_bounds_2d


def _compute_geometry_anchor(
    ents: list[DXFEntity],
    doc: ezdxf.document.Drawing,
    layer_info: dict[str, dict[str, object]],
    fallback: tuple[float, float],
) -> tuple[float, float]:
    """Compute bottom-left building anchor, excluding texts and oversized outer print frames."""
    items: list[tuple[DXFEntity, tuple[float, float, float, float]]] = []
    for ent in ents:
        if ent.dxftype() in {"TEXT", "MTEXT", "DIMENSION", "LEADER"}:
            continue
        if int(getattr(ent.dxf, "invisible", 0) or 0) != 0:
            continue
        eb = (
            compute_visible_entity_bbox(ent, doc, layer_info)
            if ent.dxftype() == "INSERT"
            else entity_bounds_2d(ent)
        )
        if eb is not None:
            items.append((ent, eb))

    if not items:
        return fallback

    # Detect outer print/title frame polylines enclosing >=90% of remaining entities with >=1.35x area
    excluded: set[int] = set()
    if len(items) >= 6:
        for idx, (ent, fb) in enumerate(items):
            if ent.dxftype() not in {"LWPOLYLINE", "POLYLINE"}:
                continue
            others = [b for j, (_, b) in enumerate(items) if j != idx]
            inside = sum(
                1
                for ob in others
                if ob[0] >= fb[0] - 50.0 and ob[2] <= fb[2] + 50.0 and ob[1] >= fb[1] - 50.0 and ob[3] <= fb[3] + 50.0
            )
            if inside < 0.9 * len(others):
                continue
            f_area = max(1.0, (fb[2] - fb[0]) * (fb[3] - fb[1]))
            ox1, oy1 = min(b[0] for b in others), min(b[1] for b in others)
            ox2, oy2 = max(b[2] for b in others), max(b[3] for b in others)
            rest_area = max(1.0, (ox2 - ox1) * (oy2 - oy1))
            if f_area >= 1.35 * rest_area:
                excluded.add(idx)

    kept = [b for idx, (_, b) in enumerate(items) if idx not in excluded]
    if not kept:
        kept = [b for _, b in items]
    return (min(b[0] for b in kept), min(b[1] for b in kept))


def parse_dwg_sheet(
    input_path: Path,
    sheet_id: str,
    out_dir: Path,
    gap_mm: float = 2000.0,
) -> dict[str, object]:
    """Extract clustered sheet, normalize (0,0), audit 1:1 fidelity, and emit dual SVG/PNG."""
    out_dir.mkdir(parents=True, exist_ok=True)
    dxf_path, converter_used, conv_warning = ensure_dxf(input_path, out_dir / "_converted", out_dir / ".hd_logs")
    doc, islands = cluster_modelspace_sheets(dxf_path, gap_mm=gap_mm)

    match = next(((isl, ents) for isl, ents in islands if isl.sheet_id == sheet_id), None)
    if match is None:
        avail = [isl.sheet_id for isl, _ in islands]
        raise ValueError(f"Unknown sheet_id '{sheet_id}' in {input_path}; available={avail}")
    island, ents = match

    layer_info = build_layer_style_table(doc)
    ax, ay = _compute_geometry_anchor(ents, doc, layer_info, (island.min_x, island.min_y))

    layer_acc: dict[str, dict[str, object]] = {}
    lines: list[dict[str, object]] = []
    polylines: list[dict[str, object]] = []
    arcs: list[dict[str, object]] = []
    circles: list[dict[str, object]] = []
    inserts: list[dict[str, object]] = []
    texts: list[dict[str, object]] = []
    overlays: list[tuple[float, float, str]] = []
    norm_xs: list[float] = []
    norm_ys: list[float] = []

    for ent in ents:
        if int(getattr(ent.dxf, "invisible", 0) or 0) != 0:
            continue
        raw_layer = str(getattr(ent.dxf, "layer", "0"))
        layer = decode_cad_text(raw_layer)
        dtype = ent.dxftype()
        color = int(getattr(ent.dxf, "color", 256))
        acc = layer_acc.setdefault(
            layer,
            {"layer": layer, "entity_count": 0, "types": {}, "colors": set(), "short_sides": [], "sample_texts": []},
        )
        acc["entity_count"] = int(acc["entity_count"]) + 1
        tmap = acc["types"]
        assert isinstance(tmap, dict)
        tmap[dtype] = int(tmap.get(dtype, 0)) + 1
        cset = acc["colors"]
        assert isinstance(cset, set)
        cset.add(color)

        eb = compute_visible_entity_bbox(ent, doc, layer_info) if dtype == "INSERT" else entity_bounds_2d(ent)
        if eb is not None:
            nx1, ny1, nx2, ny2 = eb[0] - ax, eb[1] - ay, eb[2] - ax, eb[3] - ay
            norm_xs.extend([nx1, nx2])
            norm_ys.extend([ny1, ny2])
            short_side = min(abs(nx2 - nx1), abs(ny2 - ny1))
            if short_side > 1.0:
                ss_list = acc["short_sides"]
                assert isinstance(ss_list, list)
                ss_list.append(short_side)

        if dtype == "LINE":
            x1, y1 = round(ent.dxf.start.x - ax, 2), round(ent.dxf.start.y - ay, 2)
            x2, y2 = round(ent.dxf.end.x - ax, 2), round(ent.dxf.end.y - ay, 2)
            ltype = str(getattr(ent.dxf, "linetype", "BYLAYER") or "BYLAYER")
            lines.append({"id": f"L{len(lines)+1:03d}", "layer": layer, "color": color, "linetype": ltype, "start": [x1, y1], "end": [x2, y2]})
        elif dtype in {"LWPOLYLINE", "POLYLINE"}:
            pts = [(round(v.x - ax, 2), round(v.y - ay, 2)) for v in ez_path.make_path(ent).flattening(distance=12.0)]
            has_bulge = dtype == "LWPOLYLINE" and any(abs(p[4]) > 1e-6 for p in ent.get_points("xyseb"))
            if len(pts) >= 2:
                xs, ys = [p[0] for p in pts], [p[1] for p in pts]
                w, h = round(max(xs) - min(xs), 2), round(max(ys) - min(ys), 2)
                short_s, long_s = min(w, h), max(w, h)
                closed = bool(getattr(ent, "closed", False))
                ltype = str(getattr(ent.dxf, "linetype", "BYLAYER") or "BYLAYER")
                cid = f"C{len(polylines)+1:02d}"
                is_cab = bool(closed and 300.0 <= short_s <= 700.0)
                polylines.append({
                    "id": cid, "layer": layer, "color": color, "linetype": ltype, "closed": closed, "has_bulge": has_bulge,
                    "points": pts, "short_side_mm": short_s, "long_side_mm": long_s, "cabinet_range_300_700": is_cab,
                })
                if is_cab:
                    overlays.append(((min(xs) + max(xs)) / 2.0, (min(ys) + max(ys)) / 2.0, cid))
        elif dtype == "ARC":
            cx, cy = round(ent.dxf.center.x - ax, 2), round(ent.dxf.center.y - ay, 2)
            r = round(float(ent.dxf.radius), 2)
            arcs.append({
                "id": f"A{len(arcs)+1:02d}", "layer": layer, "center": [cx, cy], "radius_mm": r,
                "start_angle": round(float(ent.dxf.start_angle), 2), "end_angle": round(float(ent.dxf.end_angle), 2),
                "door_radius_candidate": bool(600.0 <= r <= 1200.0),
            })
        elif dtype == "CIRCLE":
            cx, cy = round(ent.dxf.center.x - ax, 2), round(ent.dxf.center.y - ay, 2)
            r = round(float(ent.dxf.radius), 2)
            diam = round(r * 2.0, 2)
            oid = f"O{len(circles)+1:02d}"
            bbox_mm = [round(cx - r, 1), round(cy - r, 1), round(cx + r, 1), round(cy + r, 1)]
            circles.append({"id": oid, "layer": layer, "center": [cx, cy], "diameter_mm": diam, "bbox_mm": bbox_mm})
            if diam >= 300.0:
                overlays.append((cx, cy, oid))
        elif dtype == "INSERT":
            ix, iy = round(ent.dxf.insert.x - ax, 2), round(ent.dxf.insert.y - ay, 2)
            bid = f"B{len(inserts)+1:02d}"
            bbox_mm = [round(eb[0] - ax, 1), round(eb[1] - ay, 1), round(eb[2] - ax, 1), round(eb[3] - ay, 1)] if eb is not None else None
            size_mm = [round(bbox_mm[2] - bbox_mm[0], 1), round(bbox_mm[3] - bbox_mm[1], 1)] if bbox_mm is not None else None
            attribs = [
                {"tag": decode_cad_text(str(a.dxf.tag)), "text": decode_cad_text(str(a.dxf.text)).strip()}
                for a in getattr(ent, "attribs", [])
                if decode_cad_text(str(a.dxf.text)).strip()
            ]
            ins_rec: dict[str, object] = {
                "id": bid, "layer": layer, "block_name": decode_cad_text(str(ent.dxf.name)),
                "pos": [ix, iy], "bbox_mm": bbox_mm, "size_mm": size_mm,
                "rot_deg": round(float(getattr(ent.dxf, "rotation", 0.0)), 2),
            }
            if attribs:
                ins_rec["attribs"] = attribs
            inserts.append(ins_rec)
            if bbox_mm is not None and size_mm is not None and max(size_mm) >= 300.0:
                overlays.append(((bbox_mm[0] + bbox_mm[2]) / 2.0, (bbox_mm[1] + bbox_mm[3]) / 2.0, bid))
        elif dtype in {"TEXT", "MTEXT"}:
            raw_txt = str(ent.dxf.text if dtype == "TEXT" else ent.plain_text())
            content = decode_cad_text(raw_txt).strip()
            ins = ent.dxf.insert
            tx, ty = round(ins.x - ax, 2), round(ins.y - ay, 2)
            texts.append({"id": f"T{len(texts)+1:02d}", "layer": layer, "text": content, "pos": [tx, ty]})
            st_list = acc["sample_texts"]
            assert isinstance(st_list, list)
            if content and len(st_list) < 5:
                st_list.append(content)

    layer_stats: list[dict[str, object]] = []
    for lname in sorted(layer_acc):
        raw = layer_acc[lname]
        ss = raw["short_sides"]
        assert isinstance(ss, list)
        avg_ss = round(sum(ss) / len(ss), 1) if ss else None
        layer_stats.append({
            "layer": lname, "entity_count": raw["entity_count"], "types": raw["types"],
            "colors": sorted(raw["colors"]), "avg_short_side_mm": avg_ss, "sample_texts": raw["sample_texts"],  # type: ignore[arg-type]
        })

    geom_norm = extract_cad_geometry(ents, doc, layer_info, offset_xy=(ax, ay))
    fidelity_audit = compute_fidelity_audit(ents, converter_used=converter_used, geom_stats=geom_norm)
    hatches: list[dict[str, object]] = []
    for h_lay, loops in geom_norm.get("hatches", []):  # type: ignore[union-attr]
        for pts in loops:
            if len(pts) >= 3:
                xs, ys = [p[0] for p in pts], [p[1] for p in pts]
                bw, bh = round(max(xs) - min(xs), 1), round(max(ys) - min(ys), 1)
                hatches.append({
                    "id": f"H{len(hatches)+1:02d}", "layer": h_lay,
                    "bbox_mm": [round(min(xs), 1), round(min(ys), 1), round(max(xs), 1), round(max(ys), 1)],
                    "size_mm": [bw, bh],
                })

    preview_svg, preview_png = render_cad_svg(geom_norm, out_dir / "preview_1to1.svg", png_width=2200)
    annotated_svg, annotated_png = render_cad_svg(
        geom_norm, out_dir / "annotated.svg", overlays=overlays, png_width=2200
    )

    furniture_hints = extract_furniture_hints(inserts, polylines, circles, texts, lines=lines)
    elevation_hints = extract_elevation_and_beam_hints(ents, (ax, ay), 1.0)
    min_nx, max_nx = (min(norm_xs), max(norm_xs)) if norm_xs else (0.0, 1000.0)
    min_ny, max_ny = (min(norm_ys), max(norm_ys)) if norm_ys else (0.0, 1000.0)
    candidates = {
        "sheet_id": sheet_id, "title": island.title, "converter_used": converter_used,
        "converter_warning": conv_warning, "anchor_raw_mm": [round(ax, 2), round(ay, 2)],
        "normalized_bounds_mm": [round(min_nx, 2), round(min_ny, 2), round(max_nx, 2), round(max_ny, 2)],
        "fidelity_audit": fidelity_audit, "layer_stats": layer_stats, "lines": lines,
        "polylines": polylines, "arcs": arcs, "circles": circles, "inserts": inserts,
        "hatches": hatches, "texts": texts, "furniture_hints": furniture_hints, "elevation_hints": elevation_hints,
    }
    cand_path = out_dir / "candidates.json"
    cand_path.write_text(json.dumps(candidates, ensure_ascii=False, indent=2), encoding="utf-8")

    return {
        "ok": True, "sheet_id": sheet_id, "converter_used": converter_used, "converter_warning": conv_warning,
        "anchor_raw_mm": [round(ax, 2), round(ay, 2)], "layer_count": len(layer_stats), "layer_stats": layer_stats,
        "fidelity_audit": fidelity_audit, "elevation_hints": elevation_hints, "candidates_json": str(cand_path),
        "preview_1to1_svg": str(preview_svg), "preview_1to1_png": str(preview_png) if preview_png else None,
        "annotated_svg": str(annotated_svg), "annotated_png": str(annotated_png) if annotated_png else None,
    }
