"""GB/T 50001 & 50104 CAD dimensioning, axis grid, wall hatching, and opening schedule helpers."""

from __future__ import annotations

from collections import Counter

import ezdxf

from hd.schema import Opening, Wall
from hd.spatial.geom import wall_unit_vectors

_GB_ALPHA = [ch for ch in "ABCDEFGHJKLMNPQRSTUVWXY"]  # Skips I, O, Z per GB/T 50001
_GB_LINEWEIGHTS: dict[str, int] = {
    "A-WALL-BEAR": 50,
    "A-WALL-ORIG": 35,
    "A-WALL-NEW": 35,
    "A-WALL-DEMO": 25,
    "A-DOOR": 25,
    "A-WIND": 25,
    "I-FURN": 13,
    "I-CABINET": 13,
    "A-DIM": 13,
    "A-AXIS": 13,
    "A-AXIS-NUM": 18,
    "A-WALL-HATCH": 13,
}


def setup_gb_standards(doc: ezdxf.document.Drawing) -> None:
    """Configure GB architectural linetypes, lineweights, extra layers, and GB_ARCH dimstyle."""
    if "CENTER" not in doc.linetypes:
        doc.linetypes.add("CENTER", pattern=[1.25, 0.75, -0.125, 0.125, -0.25])
    for lname, col, lt in (
        ("A-AXIS", 1, "CENTER"),
        ("A-AXIS-NUM", 1, None),
        ("A-DIM", 2, None),
        ("A-WALL-HATCH", 8, None),
    ):
        if lname not in doc.layers:
            attrs: dict[str, object] = {"color": col, "lineweight": _GB_LINEWEIGHTS[lname]}
            if lt:
                attrs["linetype"] = lt
            doc.layers.add(lname, **attrs)
    for lname, lw in _GB_LINEWEIGHTS.items():
        if lname in doc.layers:
            doc.layers.get(lname).dxf.lineweight = lw

    if "GB_ARCH" not in doc.dimstyles:
        doc.dimstyles.new(
            "GB_ARCH",
            dxfattribs={
                "dimtxt": 180.0,
                "dimasz": 120.0,
                "dimexe": 120.0,
                "dimexo": 100.0,
                "dimdec": 0,
                "dimtad": 1,
                "dimgap": 60.0,
                "dimclrd": 2,
                "dimclre": 2,
                "dimclrt": 2,
                "dimtsz": 100.0,
                "dimblk": ezdxf.ARROWS.architectural_tick,
            },
        )


def add_wall_hatch(
    msp,
    pts: list[tuple[float, float]],
    *,
    pattern: str = "SOLID",
    color: int = 8,
    scale: float = 25.0,
) -> None:
    """Fill wall polygon with SOLID (bearing) or ANSI31 45-degree hatch (new masonry)."""
    if len(pts) < 3:
        return
    hatch = msp.add_hatch(dxfattribs={"layer": "A-WALL-HATCH", "color": color})
    if pattern == "SOLID":
        hatch.set_solid_fill(color=color)
    else:
        hatch.set_pattern_fill(pattern, color=color, angle=0.0, scale=scale)
    hatch.paths.add_polyline_path(pts, is_closed=True)


def _cluster_coords(vals: list[float], tol: float = 35.0) -> list[float]:
    if not vals:
        return []
    ordered = sorted(vals)
    groups: list[list[float]] = [[ordered[0]]]
    for v in ordered[1:]:
        if v - groups[-1][-1] <= tol:
            groups[-1].append(v)
        else:
            groups.append([v])
    return [round(sum(g) / len(g), 1) for g in groups]


def _extract_axes(walls: list[Wall]) -> tuple[list[float], list[float]]:
    def _collect(pool: list[Wall]) -> tuple[list[float], list[float]]:
        xs: list[float] = []
        ys: list[float] = []
        for w in pool:
            _, ux, uy, _, _ = wall_unit_vectors(w)
            if abs(ux) < 0.02:
                xs.append((w.start[0] + w.end[0]) / 2.0)
            elif abs(uy) < 0.02:
                ys.append((w.start[1] + w.end[1]) / 2.0)
        return _cluster_coords(xs), _cluster_coords(ys)

    primary = [w for w in walls if w.load_bearing or w.thickness_mm >= 150.0]
    ax_x, ax_y = _collect(primary)
    all_x, all_y = _collect(walls)
    return (ax_x if len(ax_x) >= 2 else all_x, ax_y if len(ax_y) >= 2 else all_y)


def _edge_opening_ticks(walls: list[Wall], openings: list[Opening], axis: str, edge_coord: float) -> list[float]:
    ax = 0 if axis == "x" else 1
    oth = 1 - ax
    wmap = {w.id: w for w in walls}
    ticks: list[float] = []
    for w in walls:
        _, ux, uy, _, _ = wall_unit_vectors(w)
        u = (ux, uy)
        if abs(u[oth]) < 0.02 and abs((w.start[oth] + w.end[oth]) / 2.0 - edge_coord) <= w.thickness_mm + 180.0:
            ticks.extend([w.start[ax], w.end[ax]])
    for op in openings:
        w = wmap.get(op.wall_id)
        if w is None:
            continue
        _, ux, uy, _, _ = wall_unit_vectors(w)
        u = (ux, uy)
        if abs(u[oth]) < 0.02 and abs((w.start[oth] + w.end[oth]) / 2.0 - edge_coord) <= w.thickness_mm + 180.0:
            ticks.append(w.start[ax] + u[ax] * op.offset_mm)
            ticks.append(w.start[ax] + u[ax] * (op.offset_mm + op.width_mm))
    return _cluster_coords(ticks, tol=20.0)


def _add_dim_chain(
    msp,
    ticks: list[float],
    *,
    axis: str,
    ref_coord: float,
    dim_coord: float,
    dx: float,
) -> None:
    for a, b in zip(ticks, ticks[1:]):
        if b - a < 50.0:
            continue
        if axis == "x":
            dim = msp.add_linear_dim(
                base=(dx + (a + b) / 2.0, dim_coord),
                p1=(dx + a, ref_coord),
                p2=(dx + b, ref_coord),
                angle=0.0,
                dimstyle="GB_ARCH",
                dxfattribs={"layer": "A-DIM"},
            )
        else:
            dim = msp.add_linear_dim(
                base=(dx + dim_coord, (a + b) / 2.0),
                p1=(dx + ref_coord, a),
                p2=(dx + ref_coord, b),
                angle=90.0,
                dimstyle="GB_ARCH",
                dxfattribs={"layer": "A-DIM"},
            )
        dim.render()


def draw_gb_axes_and_dims(
    msp,
    walls: list[Wall],
    openings: list[Opening],
    bbox: tuple[float, float, float, float],
    dx: float,
) -> None:
    """Draw GB axis grid bubbles and 3-tier exterior DIMENSION chains (openings / axes / total)."""
    min_x, min_y, max_x, max_y = bbox
    ax_x, ax_y = _extract_axes(walls)
    bub_r = 210.0

    for idx, x in enumerate(ax_x, start=1):
        gx = dx + x
        msp.add_line((gx, min_y - 320.0), (gx, max_y + 420.0), dxfattribs={"layer": "A-AXIS"})
        cy = min_y - 1660.0
        msp.add_circle((gx, cy), radius=bub_r, dxfattribs={"layer": "A-AXIS-NUM"})
        msp.add_text(str(idx), height=180.0, dxfattribs={"layer": "A-AXIS-NUM", "insert": (gx - 55.0, cy - 85.0)})

    for idx, y in enumerate(ax_y):
        lbl = _GB_ALPHA[idx] if idx < len(_GB_ALPHA) else f"A{idx + 1}"
        msp.add_line((dx + min_x - 320.0, y), (dx + max_x + 420.0, y), dxfattribs={"layer": "A-AXIS"})
        cx = dx + min_x - 1660.0
        msp.add_circle((cx, y), radius=bub_r, dxfattribs={"layer": "A-AXIS-NUM"})
        msp.add_text(lbl, height=180.0, dxfattribs={"layer": "A-AXIS-NUM", "insert": (cx - 60.0, y - 85.0)})

    # Bottom 3-tier horizontal dimensions (Y < min_y)
    op_x = _edge_opening_ticks(walls, openings, "x", min_y)
    if len(op_x) >= 2:
        _add_dim_chain(msp, op_x, axis="x", ref_coord=min_y, dim_coord=min_y - 450.0, dx=dx)
    if len(ax_x) >= 2:
        _add_dim_chain(msp, ax_x, axis="x", ref_coord=min_y, dim_coord=min_y - 880.0, dx=dx)
    _add_dim_chain(msp, [min_x, max_x], axis="x", ref_coord=min_y, dim_coord=min_y - 1310.0, dx=dx)

    # Left 3-tier vertical dimensions (X < min_x)
    op_y = _edge_opening_ticks(walls, openings, "y", min_x)
    if len(op_y) >= 2:
        _add_dim_chain(msp, op_y, axis="y", ref_coord=min_x, dim_coord=min_x - 450.0, dx=dx)
    if len(ax_y) >= 2:
        _add_dim_chain(msp, ax_y, axis="y", ref_coord=min_x, dim_coord=min_x - 880.0, dx=dx)
    _add_dim_chain(msp, [min_y, max_y], axis="y", ref_coord=min_x, dim_coord=min_x - 1310.0, dx=dx)


def draw_opening_schedule(
    msp,
    openings: list[Opening],
    bbox: tuple[float, float, float, float],
    dx: float,
) -> list[dict[str, object]]:
    """Draw compact GB door/window schedule table beside the sheet and return structured rows."""
    if not openings:
        return []
    prefix_map = {"door": "M", "sliding_door": "TLM", "arch": "DK", "window": "C"}
    kind_cn = {"door": "平开门", "sliding_door": "推拉门", "arch": "门洞", "window": "窗"}
    counts: Counter[tuple[str, int, int, int]] = Counter(
        (op.kind, round(op.width_mm), round(op.height_mm), round(op.sill_mm)) for op in openings
    )
    used_codes: Counter[str] = Counter()
    rows: list[dict[str, object]] = []
    for (kind, w, h, sill), qty in sorted(counts.items()):
        base_code = f"{prefix_map.get(kind, 'M')}{round(w / 100.0):02d}{round(h / 100.0):02d}"
        used_codes[base_code] += 1
        code = base_code if used_codes[base_code] == 1 else f"{base_code}{chr(96 + used_codes[base_code])}"
        rows.append({"code": code, "kind": kind_cn.get(kind, kind), "size_mm": f"{w}x{h}", "sill_mm": sill, "qty": qty})

    _, _, max_x, max_y = bbox
    tx, ty, row_h = dx + max_x + 480.0, max_y, 260.0
    msp.add_text("门窗表 (GB)", height=170.0, dxfattribs={"layer": "A-ANNO", "insert": (tx, ty + 60.0)})
    msp.add_text("编号   类型     洞口(mm)   窗台  数量", height=115.0, dxfattribs={"layer": "A-ANNO", "insert": (tx, ty - row_h)})
    for idx, r in enumerate(rows, start=2):
        line = f"{str(r['code']):<6} {str(r['kind']):<5} {str(r['size_mm']):<10} {int(r['sill_mm']):>4}  {int(r['qty']):>2}"
        msp.add_text(line, height=110.0, dxfattribs={"layer": "A-ANNO", "insert": (tx, ty - idx * row_h)})
    return rows
