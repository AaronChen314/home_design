"""Extract deduplicated furniture hints and nearby Chinese labels from CAD candidates."""

from __future__ import annotations

import math
import re

from shapely.geometry import box

SKIP_HINT_LAYERS = (
    "墙", "wall", "标注", "dim", "axis", "中心线", "title", "图框", "给排水", "上水", "下水", "门窗", "door", "wind",
)
_NUM_ONLY_RE = re.compile(r"^[\d.,+\-*/\s]+(?:mm|m)?$", re.IGNORECASE)


def _is_skipped(layer: str) -> bool:
    low = layer.lower()
    return any(tok in low for tok in SKIP_HINT_LAYERS)


def _polyline_length(pts: list[list[float]]) -> float:
    return sum(
        math.hypot(float(pts[k + 1][0]) - float(pts[k][0]), float(pts[k + 1][1]) - float(pts[k][1]))
        for k in range(len(pts) - 1)
    )


def extract_furniture_hints(
    inserts: list[dict[str, object]],
    polylines: list[dict[str, object]],
    circles: list[dict[str, object]],
    texts: list[dict[str, object]],
    lines: list[dict[str, object]] | None = None,
) -> list[dict[str, object]]:
    """Build clean deduplicated furniture_hints with nearby text labels."""
    raw: list[dict[str, object]] = []

    for ins in inserts:
        layer, bbox, size = str(ins["layer"]), ins.get("bbox_mm"), ins.get("size_mm")
        if _is_skipped(layer) or not isinstance(bbox, list) or not isinstance(size, list):
            continue
        if 45.0 <= min(size) <= 4500.0 and 180.0 <= max(size) <= 8500.0:
            raw.append({"source_ref": ins["id"], "layer": layer, "shape": "rect", "bbox_mm": bbox, "size_mm": size, "rot_deg": ins.get("rot_deg", 0.0)})

    for pl in polylines:
        layer = str(pl["layer"])
        pts = pl.get("points")
        if _is_skipped(layer) or not isinstance(pts, list) or len(pts) < 2:
            continue
        xs, ys = [float(p[0]) for p in pts], [float(p[1]) for p in pts]
        bbox = [round(min(xs), 1), round(min(ys), 1), round(max(xs), 1), round(max(ys), 1)]
        w, h = round(bbox[2] - bbox[0], 1), round(bbox[3] - bbox[1], 1)
        if pl.get("closed"):
            if len(pts) >= 3 and 150.0 <= min(w, h) <= 4000.0 and 250.0 <= max(w, h) <= 8000.0:
                raw.append({"source_ref": pl["id"], "layer": layer, "shape": "rect", "bbox_mm": bbox, "size_mm": [w, h], "rot_deg": 0.0})
        elif _polyline_length(pts) >= 450.0 and max(w, h) <= 8500.0:
            raw.append({"source_ref": pl["id"], "layer": layer, "shape": "open_line", "bbox_mm": bbox, "size_mm": [max(w, 40.0), max(h, 40.0)], "rot_deg": 0.0})

    for cir in circles:
        layer, diam = str(cir["layer"]), float(cir["diameter_mm"])
        if not _is_skipped(layer) and 250.0 <= diam <= 3500.0:
            raw.append({"source_ref": cir["id"], "layer": layer, "shape": "circle", "bbox_mm": cir["bbox_mm"], "size_mm": [diam, diam], "rot_deg": 0.0})

    for ln in lines or []:
        layer, st_pt, ed_pt = str(ln["layer"]), ln.get("start"), ln.get("end")
        if _is_skipped(layer) or not isinstance(st_pt, list) or not isinstance(ed_pt, list):
            continue
        x1, y1, x2, y2 = float(st_pt[0]), float(st_pt[1]), float(ed_pt[0]), float(ed_pt[1])
        seg_len = math.hypot(x2 - x1, y2 - y1)
        bbox = [round(min(x1, x2), 1), round(min(y1, y2), 1), round(max(x1, x2), 1), round(max(y1, y2), 1)]
        w, h = round(bbox[2] - bbox[0], 1), round(bbox[3] - bbox[1], 1)
        if 450.0 <= seg_len <= 8500.0 and max(w, h) <= 8500.0:
            raw.append({"source_ref": ln["id"], "layer": layer, "shape": "open_line", "bbox_mm": bbox, "size_mm": [max(w, 40.0), max(h, 40.0)], "rot_deg": 0.0})

    # Drop inner decorative double-line frames (>92% contained inside strictly larger same-layer box)
    shapely_boxes = [box(*h["bbox_mm"]) for h in raw]  # type: ignore[arg-type]
    kept: list[dict[str, object]] = []
    for i, item in enumerate(raw):
        if item["shape"] == "open_line":
            kept.append(item)
            continue
        bi = shapely_boxes[i]
        if bi.area <= 1.0:
            continue
        is_inner = any(
            j != i
            and raw[j]["shape"] != "open_line"
            and raw[j]["layer"] == item["layer"]
            and shapely_boxes[j].area > bi.area * 1.02
            and bi.intersection(shapely_boxes[j]).area / bi.area > 0.92
            for j in range(len(raw))
        )
        if not is_inner:
            kept.append(item)

    hints: list[dict[str, object]] = []
    kept.sort(key=lambda h: (str(h["layer"]), -float(h["bbox_mm"][1]), float(h["bbox_mm"][0])))  # type: ignore[index]
    for idx, h in enumerate(kept, start=1):
        b = h["bbox_mm"]  # type: ignore[assignment]
        cx, cy = round((b[0] + b[2]) / 2.0, 1), round((b[1] + b[3]) / 2.0, 1)  # type: ignore[index]
        matched: list[tuple[float, str]] = []
        for txt in texts:
            content = str(txt.get("text", "")).strip()
            if not content or len(content) > 30 or _NUM_ONLY_RE.match(content):
                continue
            tx, ty = txt["pos"]  # type: ignore[misc]
            if b[0] - 350.0 <= tx <= b[2] + 350.0 and b[1] - 350.0 <= ty <= b[3] + 350.0:  # type: ignore[index]
                matched.append((((tx - cx) ** 2 + (ty - cy) ** 2) ** 0.5, content))
        matched.sort(key=lambda p: p[0])
        labels: list[str] = []
        for _, lbl in matched:
            if lbl not in labels:
                labels.append(lbl)
            if len(labels) >= 4:
                break
        hints.append({
            "hint_id": f"F{idx:02d}",
            "source_ref": h["source_ref"],
            "layer": h["layer"],
            "shape": h["shape"],
            "bbox_mm": b,
            "center_mm": [cx, cy],
            "size_mm": h["size_mm"],
            "rot_deg": h["rot_deg"],
            "nearby_labels": labels,
        })
    return hints
