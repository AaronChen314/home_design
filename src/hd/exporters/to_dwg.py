"""Layered construction plan DXF/DWG exporter using ezdxf."""

from __future__ import annotations

from pathlib import Path

import ezdxf

from hd.exporters.dwg_sheets import convert_dxf_to_dwg, export_5sheet_construction_dxf
from hd.spatial.geom import door_swing_polygon, item_polygon, wall_polygon, wall_unit_vectors
from hd.spatial.solver import ResolvedScene

STANDARD_LAYERS = {
    "A-WALL-BEAR": 7,
    "A-WALL-NEW": 5,
    "A-WALL-DEMO": 1,
    "I-FURN": 3,
    "I-CABINET": 4,
    "A-DOOR": 6,
    "A-WIND": 140,
    "A-ANNO": 2,
}


def export_layered_dxf(scene: ResolvedScene, out_dir: Path) -> dict[str, object]:
    """Export standard single-sheet + 5-sheet construction DXF (and DWG if converter exists)."""
    out_dir.mkdir(parents=True, exist_ok=True)
    doc = ezdxf.new("R2018")
    doc.units = ezdxf.units.MM
    if "DASHED" not in doc.linetypes:
        doc.linetypes.add("DASHED", pattern=[0.6, 0.4, -0.2])

    for lname, color in STANDARD_LAYERS.items():
        if lname not in doc.layers:
            attrs = {"color": color}
            if lname == "A-WALL-DEMO":
                attrs["linetype"] = "DASHED"
            doc.layers.add(lname, **attrs)

    msp = doc.modelspace()

    for wall in scene.demolished_walls:
        pts = list(wall_polygon(wall).exterior.coords)
        msp.add_lwpolyline(pts, close=True, dxfattribs={"layer": "A-WALL-DEMO"})

    for wall in scene.active_walls:
        layer = "A-WALL-BEAR" if wall.load_bearing else "A-WALL-NEW"
        pts = list(wall_polygon(wall).exterior.coords)
        msp.add_lwpolyline(pts, close=True, dxfattribs={"layer": layer})

    wall_map = {w.id: w for w in scene.active_walls}
    for op in scene.active_openings:
        wall = wall_map.get(op.wall_id)
        if wall is None:
            continue
        _, ux, uy, _, _ = wall_unit_vectors(wall)
        p1 = (wall.start[0] + ux * op.offset_mm, wall.start[1] + uy * op.offset_mm)
        p2 = (
            wall.start[0] + ux * (op.offset_mm + op.width_mm),
            wall.start[1] + uy * (op.offset_mm + op.width_mm),
        )
        layer = "A-WIND" if op.kind == "window" else "A-DOOR"
        msp.add_line(p1, p2, dxfattribs={"layer": layer})
        swing_poly = door_swing_polygon(op, wall)
        if swing_poly is not None:
            msp.add_lwpolyline(
                list(swing_poly.exterior.coords),
                close=True,
                dxfattribs={"layer": "A-DOOR"},
            )

    for item in scene.items:
        layer = "I-CABINET" if item.category in {"wardrobe", "cabinet"} else "I-FURN"
        pts = list(item_polygon(item).exterior.coords)
        msp.add_lwpolyline(pts, close=True, dxfattribs={"layer": layer})
        if item.computed_transform is not None:
            msp.add_text(
                item.name,
                height=120.0,
                dxfattribs={
                    "layer": "A-ANNO",
                    "insert": (item.computed_transform.x_mm, item.computed_transform.y_mm),
                },
            )

    for room in scene.rooms:
        xs = [p[0] for p in room.polygon]
        ys = [p[1] for p in room.polygon]
        cx, cy = sum(xs) / len(xs), sum(ys) / len(ys)
        msp.add_text(
            room.name,
            height=180.0,
            dxfattribs={"layer": "A-ANNO", "insert": (cx, cy)},
        )

    dxf_path = out_dir / f"{scene.variant.variant_id}_plan.dxf"
    doc.saveas(str(dxf_path))
    dwg_path = convert_dxf_to_dwg(dxf_path, out_dir, log_name="dxf2dwg.log")
    five_res = export_5sheet_construction_dxf(scene, out_dir)

    return {
        "dxf_path": str(dxf_path),
        "dwg_path": str(dwg_path) if dwg_path else None,
        "layers": sorted(STANDARD_LAYERS.keys()),
        "five_sheet_dxf_path": five_res["five_sheet_dxf_path"],
        "five_sheet_dwg_path": five_res["five_sheet_dwg_path"],
        "sheet_titles": five_res["sheet_titles"],
    }
