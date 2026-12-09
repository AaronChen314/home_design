"""Tests for lossless DXF extraction (attribs, color/linetype, hatches, tall-ceiling hints, tiny-hatch overlay)."""

from __future__ import annotations

import json
from pathlib import Path

import ezdxf

from hd.dwg.overlay import render_alpha_overlay
from hd.dwg.parser import parse_dwg_sheet


def _make_nonstandard_villa_dxf(tmp_path: Path) -> Path:
    doc = ezdxf.new("R2018")
    doc.units = ezdxf.units.MM
    msp = doc.modelspace()

    # All geometry on layer "0", distinguished only by color and linetype
    msp.add_line((0, 0), (6000, 0), dxfattribs={"layer": "0", "color": 2, "linetype": "Continuous"})
    msp.add_lwpolyline([(0, 0), (6000, 0), (6000, 4000), (0, 4000)], close=True, dxfattribs={"layer": "0", "color": 2})
    msp.add_line((1000, 0), (2200, 0), dxfattribs={"layer": "0", "color": 3, "linetype": "DASHED"})

    # Structural column block with HATCH inside
    col_blk = doc.blocks.new(name="COL_BLK")
    col_pts = [(0, 0), (400, 0), (400, 400), (0, 400)]
    h = col_blk.add_hatch(color=8)
    h.paths.add_polyline_path(col_pts, is_closed=True)
    msp.add_blockref("COL_BLK", (0, 0), dxfattribs={"layer": "0"})

    # Tiny elevation triangle HATCH (< 0.02 m2) that must not pollute structural wall_hatch_recall
    tri = msp.add_hatch(color=4, dxfattribs={"layer": "0"})
    tri.paths.add_polyline_path([(3000, 2000), (3100, 2000), (3050, 1900)], is_closed=True)

    # Window/elevation attribute block (BLOCK + ATTRIB)
    tag_blk = doc.blocks.new(name="WIN_TAG")
    tag_blk.add_attdef("K1", insert=(0, 0))
    tag_blk.add_attdef("V1", insert=(100, 0))
    ref = msp.add_blockref("WIN_TAG", (1600, 200), dxfattribs={"layer": "0"})
    ref.add_auto_attribs({"K1": "CD", "V1": "1080"})

    # Tall double-height villa ceiling & beam annotations (> 4500mm / > 3800mm)
    msp.add_text("层高: 5.980", dxfattribs={"layer": "0", "insert": (2500, 2500)})
    msp.add_text("梁下: 5.550", dxfattribs={"layer": "0", "insert": (2500, 2200)})

    dxf_path = tmp_path / "inputs" / "villa_raw.dxf"
    dxf_path.parent.mkdir(parents=True)
    doc.saveas(str(dxf_path))
    return dxf_path


def test_parse_dwg_lossless_attribs_color_linetype_hatches_and_tall_heights(tmp_path: Path) -> None:
    dxf_path = _make_nonstandard_villa_dxf(tmp_path)
    out_dir = tmp_path / "parsed"
    res = parse_dwg_sheet(dxf_path, "sheet_01", out_dir)
    assert res["ok"] is True

    cand = json.loads(Path(str(res["candidates_json"])).read_text(encoding="utf-8"))
    # Lines & polylines preserve color and linetype
    assert any(ln["color"] == 3 and ln["linetype"] == "DASHED" for ln in cand["lines"])
    assert any(pl["color"] == 2 for pl in cand["polylines"])

    # Block ATTRIBs are extracted losslessly on inserts and elevation_hints
    attrib_inserts = [i for i in cand["inserts"] if i.get("attribs")]
    assert len(attrib_inserts) == 1
    assert {"tag": "K1", "text": "CD"} in attrib_inserts[0]["attribs"]
    assert {"tag": "V1", "text": "1080"} in attrib_inserts[0]["attribs"]
    assert len(cand["elevation_hints"]["block_attrib_hints"]) == 1

    # Expanded hatches include the 400x400 column inside COL_BLK
    assert any(h["size_mm"] == [400.0, 400.0] for h in cand["hatches"])

    # Double-height villa ceiling (5980mm) and beam soffit (5550mm) are not dropped
    assert 5980.0 in cand["elevation_hints"]["ceiling_heights_mm"]
    assert 5550.0 in cand["elevation_hints"]["beam_soffits_mm"]


def test_overlay_ignores_tiny_symbol_hatches_by_geometry_area(tmp_path: Path) -> None:
    dxf_path = _make_nonstandard_villa_dxf(tmp_path)
    base_path = tmp_path / "base" / "base_shell.json"
    base_path.parent.mkdir(parents=True)
    base = {
        "schema_version": "1.0",
        "unit": "mm",
        "ceiling_height_mm": 5980.0,
        "outer_boundary": [[0.0, 0.0], [6000.0, 0.0], [6000.0, 4000.0], [0.0, 4000.0]],
        "walls": [],
        "openings": [],
        "fixed_obstacles": [
            {"id": "col_01", "kind": "column", "center": [200.0, 200.0], "width_mm": 400.0, "depth_mm": 400.0, "height_mm": 5980.0}
        ],
        "rooms": [
            {"id": "r1", "name": "挑空厅", "polygon": [[0.0, 0.0], [6000.0, 0.0], [6000.0, 4000.0], [0.0, 4000.0]]}
        ],
    }
    base_path.write_text(json.dumps(base), encoding="utf-8")

    res = render_alpha_overlay(dxf_path, "sheet_01", base_path, tmp_path / "ovl")
    assert res["metrics"]["tiny_symbol_hatch_count"] == 1
    assert res["metrics"]["wall_hatch_recall"] == 1.0
