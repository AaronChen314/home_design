"""Tests for Slice 5.1 Wall.flush, parametric room downlight array, and real tile layout/takeoff."""

from __future__ import annotations

import json
from pathlib import Path

from hd.blender.hardscape_prep import build_hardscape_data
from hd.quotation.takeoff import compute_hardscape_and_material_takeoff
from hd.schema import Opening, Wall
from hd.spatial.geom import door_swing_polygon, wall_polygon
from hd.spatial.solver import load_scene, solve_scene


def test_wall_flush_aligns_thick_and_thin_walls_seamlessly() -> None:
    thick = Wall(id="w1", start=(0.0, 0.0), end=(2000.0, 0.0), thickness_mm=240.0, flush="left")
    thin = Wall(id="w2", start=(2000.0, 0.0), end=(4000.0, 0.0), thickness_mm=120.0, flush="left")
    p_thick, p_thin = wall_polygon(thick), wall_polygon(thin)
    # Left normal of +X wall is +Y, so flush="left" places maxy == 0.0 on BOTH walls!
    assert abs(p_thick.bounds[3] - 0.0) < 1e-6 and abs(p_thin.bounds[3] - 0.0) < 1e-6
    assert abs(p_thick.bounds[1] - (-240.0)) < 1e-6 and abs(p_thin.bounds[1] - (-120.0)) < 1e-6

    op = Opening(id="d1", kind="door", wall_id="w2", offset_mm=300.0, width_mm=900.0, height_mm=2100.0, swing="in_left")
    sw = door_swing_polygon(op, thin)
    assert sw is not None and abs(sw.bounds[1] - 0.0) < 1e-6


def test_parametric_lighting_and_tile_layout_drive_hardscape_and_takeoff(tmp_path: Path) -> None:
    base_dir = tmp_path / "base"
    var_dir = tmp_path / "variants" / "v1"
    base_dir.mkdir(parents=True)
    var_dir.mkdir(parents=True)
    base = {
        "schema_version": "1.0",
        "unit": "mm",
        "outer_boundary": [[0.0, 0.0], [4200.0, 0.0], [4200.0, 3200.0], [0.0, 3200.0]],
        "walls": [
            {"id": "w_s", "start": [100.0, 100.0], "end": [4100.0, 100.0], "thickness_mm": 200.0, "load_bearing": True},
            {"id": "w_e", "start": [4100.0, 100.0], "end": [4100.0, 3100.0], "thickness_mm": 200.0, "load_bearing": True},
            {"id": "w_n", "start": [4100.0, 3100.0], "end": [100.0, 3100.0], "thickness_mm": 200.0, "load_bearing": True},
            {"id": "w_w", "start": [100.0, 3100.0], "end": [100.0, 100.0], "thickness_mm": 200.0, "load_bearing": True},
        ],
        "openings": [],
        "fixed_obstacles": [],
        "rooms": [
            {
                "id": "r_bath",
                "name": "主卫",
                "polygon": [[200.0, 200.0], [4000.0, 200.0], [4000.0, 3000.0], [200.0, 3000.0]],
                "lighting": {"kind": "downlight", "spacing_x_mm": 1200.0, "spacing_y_mm": 1000.0, "wall_offset_mm": 500.0, "fit": "even"},
                "tile": {"width_mm": 600.0, "height_mm": 600.0, "gap_mm": 2.0, "pattern": "half", "angle_deg": 30.0, "origin": "center"},
            }
        ],
    }
    (base_dir / "base_shell.json").write_text(json.dumps(base), encoding="utf-8")
    sp = var_dir / "state.json"
    sp.write_text(json.dumps({"schema_version": "1.0", "variant_id": "v1", "base_shell_path": "../../base/base_shell.json", "items": []}), encoding="utf-8")

    scene = solve_scene(load_scene(sp))
    hs = build_hardscape_data(scene)
    ce = hs["ceilings"][0]  # type: ignore[index]
    assert len(ce["downlights_mm"]) >= 6  # Parametric even grid
    fp = hs["floor_panels"][0]  # type: ignore[index]
    assert fp["tile_stats"]["whole_tiles"] > 0 and fp["tile_stats"]["cut_tiles"] > 0

    lines = compute_hardscape_and_material_takeoff(scene)
    tile_line = next(ln for ln in lines if ln.rate_key == "mm_wet_slab_tile")
    assert "实排地砖" in tile_line.formula and "整+" in tile_line.formula
