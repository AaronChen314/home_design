"""1:1 scale and entity completeness fidelity audit for parsed CAD sheets."""

from __future__ import annotations

import re
import statistics

from ezdxf.entities import DXFEntity

from hd.dwg.cad_svg import decode_cad_text

_PURE_NUM_RE = re.compile(r"^\s*([0-9]+(?:\.[0-9]+)?)\s*(?:mm)?\s*$", re.IGNORECASE)
_MTEXT_CTRL_RE = re.compile(r"\\[A-Za-z][^;]*;|[{}]")


def _extract_numeric_display(ent: DXFEntity) -> float | None:
    """Return explicit numeric value displayed by a DIMENSION, ignoring non-numeric labels."""
    raw = decode_cad_text(str(getattr(ent.dxf, "text", "") or "")).strip()
    cleaned = _MTEXT_CTRL_RE.sub("", raw).strip()
    if cleaned and cleaned != "<>":
        m = _PURE_NUM_RE.match(cleaned)
        return float(m.group(1)) if m else None

    for child in ent.virtual_entities():
        dt = child.dxftype()
        if dt in {"TEXT", "MTEXT"}:
            txt = child.plain_text() if dt == "MTEXT" else str(child.dxf.text)
            c_clean = _MTEXT_CTRL_RE.sub("", decode_cad_text(txt)).strip()
            m = _PURE_NUM_RE.match(c_clean)
            if m:
                return float(m.group(1))
    return None


def compute_fidelity_audit(
    ents: list[DXFEntity],
    *,
    converter_used: str,
    geom_stats: dict[str, object],
) -> dict[str, object]:
    """Run DIMENSION 1:1 scale audit and block/stroke completeness audit."""
    ratios: list[float] = []
    mismatches: list[dict[str, object]] = []
    actual_spans: list[float] = []

    dim_idx = 0
    for ent in ents:
        if ent.dxftype() != "DIMENSION":
            continue
        dim_idx += 1
        raw_actual = getattr(ent.dxf, "actual_measurement", None)
        actual = float(raw_actual) if raw_actual is not None else float(ent.get_measurement() or 0.0)
        if actual <= 1.0:
            continue
        actual_spans.append(round(actual, 1))
        disp = _extract_numeric_display(ent)
        if disp is None or disp <= 1.0:
            continue
        ratio = actual / disp
        ratios.append(ratio)
        if abs(ratio - 1.0) > 0.01:
            mismatches.append(
                {
                    "dim_index": dim_idx,
                    "actual_mm": round(actual, 2),
                    "displayed_mm": round(disp, 2),
                    "ratio": round(ratio, 4),
                }
            )

    median_ratio = round(statistics.median(ratios), 4) if ratios else None
    key_spans = sorted(set(actual_spans), reverse=True)[:5]
    is_1to1 = bool(
        len(ratios) > 0
        and len(mismatches) == 0
        and median_ratio is not None
        and 0.99 <= median_ratio <= 1.01
    )

    missing_inserts = int(geom_stats["missing_block_inserts"])  # type: ignore[arg-type]
    strokes = geom_stats["strokes"]  # type: ignore[assignment]
    return {
        "scale_audit": {
            "audited_dimensions": len(ratios),
            "scale_ratio_median": median_ratio,
            "mismatch_count": len(mismatches),
            "mismatches": mismatches[:20],
            "key_spans_mm": key_spans,
            "is_1to1_mm": is_1to1,
        },
        "completeness_audit": {
            "converter_used": converter_used,
            "top_entity_count": len(ents),
            "valid_inserts": int(geom_stats["valid_inserts"]),  # type: ignore[arg-type]
            "missing_block_inserts": missing_inserts,
            "expanded_stroke_count": len(strokes),  # type: ignore[arg-type]
            "invisible_entities_filtered": int(geom_stats["invisible_filtered"]),  # type: ignore[arg-type]
            "fidelity_ok": missing_inserts == 0,
        },
    }
