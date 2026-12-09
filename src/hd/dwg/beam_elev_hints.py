"""Raw CAD elevation annotation and structural beam hint extractor."""

from __future__ import annotations

import math
import re
from collections.abc import Iterable

from ezdxf import path as ez_path
from ezdxf.entities import DXFEntity

from hd.dwg.cad_svg import decode_cad_text

_MTEXT_CTRL_RE = re.compile(r"\\[A-Za-z][^;]*;|[{}]")
_CEIL_SLAB_RE = re.compile(r"层高\s*[:=：]?\s*(\d\.\d{2,3}|\d{4})")
_CEIL_CH_RE = re.compile(r"(?:^|[^A-Za-z])(?:CH|H)\s*[:=：]\s*(\d\.\d{2,3}|\d{4})", re.IGNORECASE)
_BEAM_SOFFIT_RE = re.compile(r"(?:梁高|梁底|梁下)\s*[:=：]?\s*(\d\.\d{2,3}|\d{3,4})")
_SILL_RE = re.compile(r"(?:窗台|CT)\s*[:=：]?\s*(\d\.\d{2,3}|\d{3,4})", re.IGNORECASE)


def _to_mm(token: str) -> float:
    val = float(token)
    if "." in token and val < 20.0:
        return round(val * 1000.0, 1)
    return round(val, 1)


def _is_beam_layer(layer_name: str, linetype: str) -> bool:
    up = layer_name.upper()
    if "轴" in up or "AXIS" in up or "GRID" in up:
        return False
    if "BEAM" in up or "梁" in up:
        return True
    ltype_up = linetype.upper()
    return ("STRUCT" in up or "结构" in up) and any(k in ltype_up for k in ("DASH", "HIDDEN"))


def extract_elevation_and_beam_hints(
    entities: Iterable[DXFEntity],
    anchor_xy: tuple[float, float],
    unit_scale: float = 1.0,
) -> dict[str, object]:
    """Scan raw DXF entities for ceiling/beam/sill elevation tags and beam-layer segments."""
    ax, ay = float(anchor_xy[0]), float(anchor_xy[1])
    scale = float(unit_scale) if unit_scale > 0 else 1.0

    slab_ceilings: list[float] = []
    ch_ceilings: list[float] = []
    beam_soffits: list[float] = []
    window_sills: list[float] = []
    annotations: list[dict[str, object]] = []
    block_attrib_hints: list[dict[str, object]] = []
    beam_layers: set[str] = set()
    beam_candidates: list[dict[str, object]] = []
    beam_seg_total = 0

    for ent in entities:
        if int(getattr(ent.dxf, "invisible", 0) or 0) != 0:
            continue
        dtype = ent.dxftype()
        layer = decode_cad_text(str(getattr(ent.dxf, "layer", "0") or "0"))
        ltype = str(getattr(ent.dxf, "linetype", "") or "")

        if dtype == "INSERT":
            attribs = [
                {"tag": decode_cad_text(str(a.dxf.tag)), "text": decode_cad_text(str(a.dxf.text)).strip()}
                for a in getattr(ent, "attribs", [])
                if decode_cad_text(str(a.dxf.text)).strip()
            ]
            if attribs:
                ins = getattr(ent.dxf, "insert", None)
                pos_mm = (
                    [round((float(ins.x) - ax) * scale, 1), round((float(ins.y) - ay) * scale, 1)]
                    if ins is not None
                    else [0.0, 0.0]
                )
                block_attrib_hints.append({"layer": layer, "pos_mm": pos_mm, "attribs": attribs})
            continue

        if dtype in {"TEXT", "MTEXT"}:
            raw_txt = str(ent.dxf.text if dtype == "TEXT" else ent.plain_text())
            clean_txt = _MTEXT_CTRL_RE.sub("", decode_cad_text(raw_txt)).strip()
            if not clean_txt:
                continue
            ins = getattr(ent.dxf, "insert", None)
            pos_mm = (
                [round((float(ins.x) - ax) * scale, 1), round((float(ins.y) - ay) * scale, 1)]
                if ins is not None
                else [0.0, 0.0]
            )

            for m in _CEIL_SLAB_RE.finditer(clean_txt):
                val = _to_mm(m.group(1))
                if 2000.0 <= val <= 12000.0:
                    slab_ceilings.append(val)
                    annotations.append({"kind": "ceiling", "value_mm": val, "text": clean_txt, "layer": layer, "pos_mm": pos_mm})

            for m in _CEIL_CH_RE.finditer(clean_txt):
                val = _to_mm(m.group(1))
                if 2000.0 <= val <= 12000.0:
                    ch_ceilings.append(val)
                    annotations.append({"kind": "ceiling_ch", "value_mm": val, "text": clean_txt, "layer": layer, "pos_mm": pos_mm})

            for m in _BEAM_SOFFIT_RE.finditer(clean_txt):
                val = _to_mm(m.group(1))
                if 1800.0 <= val <= 10000.0:
                    beam_soffits.append(val)
                    annotations.append({"kind": "beam_soffit", "value_mm": val, "text": clean_txt, "layer": layer, "pos_mm": pos_mm})

            for m in _SILL_RE.finditer(clean_txt):
                val = _to_mm(m.group(1))
                if 0.0 <= val <= 1600.0:
                    window_sills.append(val)
                    annotations.append({"kind": "window_sill", "value_mm": val, "text": clean_txt, "layer": layer, "pos_mm": pos_mm})
            continue

        if not _is_beam_layer(layer, ltype):
            continue

        if dtype == "LINE":
            x1, y1 = (float(ent.dxf.start.x) - ax) * scale, (float(ent.dxf.start.y) - ay) * scale
            x2, y2 = (float(ent.dxf.end.x) - ax) * scale, (float(ent.dxf.end.y) - ay) * scale
            if math.hypot(x2 - x1, y2 - y1) >= 150.0:
                beam_layers.add(layer)
                beam_seg_total += 1
                if len(beam_candidates) < 200:
                    beam_candidates.append({
                        "layer": layer,
                        "dxftype": dtype,
                        "segment_count": 1,
                        "bbox_mm": [round(min(x1, x2), 1), round(min(y1, y2), 1), round(max(x1, x2), 1), round(max(y1, y2), 1)],
                    })
        elif dtype in {"LWPOLYLINE", "POLYLINE"}:
            pts = [((v.x - ax) * scale, (v.y - ay) * scale) for v in ez_path.make_path(ent).flattening(distance=12.0)]
            if len(pts) >= 2:
                xs, ys = [p[0] for p in pts], [p[1] for p in pts]
                if math.hypot(max(xs) - min(xs), max(ys) - min(ys)) >= 150.0:
                    closed_open_end = bool(getattr(ent, "closed", False)) and math.hypot(pts[0][0] - pts[-1][0], pts[0][1] - pts[-1][1]) > 1e-3
                    seg_n = len(pts) if closed_open_end else (len(pts) - 1)
                    beam_layers.add(layer)
                    beam_seg_total += seg_n
                    if len(beam_candidates) < 200:
                        beam_candidates.append({
                            "layer": layer,
                            "dxftype": dtype,
                            "segment_count": seg_n,
                            "bbox_mm": [round(min(xs), 1), round(min(ys), 1), round(max(xs), 1), round(max(ys), 1)],
                        })

    all_ceilings = sorted(set(slab_ceilings + ch_ceilings))
    inferred_ceil = max(slab_ceilings) if slab_ceilings else (max(ch_ceilings) if ch_ceilings else None)
    return {
        "inferred_ceiling_mm": inferred_ceil,
        "ceiling_heights_mm": all_ceilings,
        "beam_soffits_mm": sorted(set(beam_soffits)),
        "window_sills_mm": sorted(set(window_sills)),
        "elevation_annotations": annotations,
        "block_attrib_hints": block_attrib_hints,
        "beam_layers": sorted(beam_layers),
        "beam_segment_count": beam_seg_total,
        "beam_candidates": beam_candidates,
    }
