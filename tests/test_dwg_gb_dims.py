"""Tests for Slice 2.1 GB DIMENSION, axes, hatching, opening schedule, and round-trip 1:1 audit."""

from __future__ import annotations

import json
from pathlib import Path

import ezdxf

from hd.dwg.parser import parse_dwg_sheet
from hd.exporters.to_dwg import export_layered_dxf
from hd.spatial.solver import load_scene, solve_scene


def _build_gb_state(tmp_path: Path) -> Path:
    base_dir = tmp_path / "base"
    var_dir = tmp_path / "variants" / "v_gb"
    base_dir.mkdir(parents=True)
    var_dir.mkdir(parents=True)
    base = {
        "schema_version": "1.0",
        "unit": "mm",
        "project_name": "GBDimDemo",
        "ceiling_height_mm": 2800.0,
        "outer_boundary": [[0.0, 0.0], [10000.0, 0.0], [10000.0, 7000.0], [0.0, 7000.0]],
        "walls": [
            {"id": "w_s", "start": [100.0, 100.0], "end": [9900.0, 100.0], "thickness_mm": 200.0, "load_bearing": True},
            {"id": "w_e", "start": [9900.0, 100.0], "end": [9900.0, 6900.0], "thickness_mm": 200.0, "load_bearing": True},
            {"id": "w_n", "start": [9900.0, 6900.0], "end": [100.0, 6900.0], "thickness_mm": 200.0, "load_bearing": True},
            {"id": "w_w", "start": [100.0, 6900.0], "end": [100.0, 100.0], "thickness_mm": 200.0, "load_bearing": True},
            {"id": "w_mid", "start": [5500.0, 100.0], "end": [5500.0, 6900.0], "thickness_mm": 160.0, "load_bearing": True},
        ],
        "openings": [
            {"id": "win_s", "kind": "window", "wall_id": "w_s", "offset_mm": 1200.0, "width_mm": 2800.0, "height_mm": 2100.0, "sill_mm": 300.0},
            {"id": "d_bed", "kind": "door", "wall_id": "w_mid", "offset_mm": 1200.0, "width_mm": 900.0, "height_mm": 2200.0, "swing": "in_left"},
        ],
        "fixed_obstacles": [],
        "rooms": [
            {"id": "r_living", "name": "客厅", "polygon": [[200.0, 200.0], [5420.0, 200.0], [5420.0, 6800.0], [200.0, 6800.0]]},
            {"id": "r_master", "name": "主卧", "polygon": [[5580.0, 200.0], [9800.0, 200.0], [9800.0, 6800.0], [5580.0, 6800.0]]},
        ],
    }
    (base_dir / "base_shell.json").write_text(json.dumps(base), encoding="utf-8")
    state = {
        "schema_version": "1.0",
        "variant_id": "v_gb",
        "base_shell_path": "../../base/base_shell.json",
        "new_walls": [{"id": "w_new", "start": [5580.0, 3600.0], "end": [9800.0, 3600.0], "thickness_mm": 120.0, "load_bearing": False}],
        "items": [],
    }
    sp = var_dir / "state.json"
    sp.write_text(json.dumps(state), encoding="utf-8")
    return sp


def test_gb_dimensions_axes_hatches_and_schedule(tmp_path: Path) -> None:
    scene = solve_scene(load_scene(_build_gb_state(tmp_path)))
    res = export_layered_dxf(scene, tmp_path / "exports")
    five_path = Path(str(res["five_sheet_dxf_path"]))
    doc = ezdxf.readfile(str(five_path))
    msp = doc.modelspace()

    assert "GB_ARCH" in doc.dimstyles
    assert {"A-AXIS", "A-AXIS-NUM", "A-DIM", "A-WALL-HATCH"}.issubset({l.dxf.name for l in doc.layers})
    assert doc.layers.get("A-WALL-BEAR").dxf.lineweight == 50
    assert doc.layers.get("A-DIM").dxf.lineweight == 13

    dims = [e for e in msp if e.dxftype() == "DIMENSION"]
    hatches = [e for e in msp if e.dxftype() == "HATCH"]
    axis_lines = [e for e in msp if e.dxf.layer == "A-AXIS"]
    texts = [e.dxf.text for e in msp if e.dxftype() == "TEXT"]

    assert len(dims) >= 12
    assert len(hatches) >= 6
    assert len(axis_lines) >= 6
    assert any("门窗表" in t for t in texts)
    assert any("C2821" in t for t in texts)

    # Round-trip check via hd's own parser on Sheet 01
    parsed = parse_dwg_sheet(five_path, "sheet_01", tmp_path / "roundtrip", gap_mm=800.0)
    scale_audit = parsed["fidelity_audit"]["scale_audit"]  # type: ignore[index]
    assert scale_audit["audited_dimensions"] >= 4
    assert scale_audit["is_1to1_mm"] is True
