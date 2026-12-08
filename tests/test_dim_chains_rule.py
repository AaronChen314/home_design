"""Tests for Slice 1.2 structured dimension-chain tick reconciliation and conflict detection."""

from __future__ import annotations

import json
from pathlib import Path

from hd.spatial.validator import run_solve_check


def _make_dim_project(tmp_path: Path, dim_chains: list[dict[str, object]]) -> Path:
    base_dir = tmp_path / "base"
    var_dir = tmp_path / "variants" / "v1"
    base_dir.mkdir(parents=True)
    var_dir.mkdir(parents=True)
    base = {
        "schema_version": "1.0",
        "unit": "mm",
        "outer_boundary": [[0.0, 0.0], [6200.0, 0.0], [6200.0, 4200.0], [0.0, 4200.0]],
        "walls": [
            {"id": "w_s", "start": [100.0, 100.0], "end": [6100.0, 100.0], "thickness_mm": 200.0, "load_bearing": True},
            {"id": "w_e", "start": [6100.0, 100.0], "end": [6100.0, 4100.0], "thickness_mm": 200.0, "load_bearing": True},
            {"id": "w_n", "start": [6100.0, 4100.0], "end": [100.0, 4100.0], "thickness_mm": 200.0, "load_bearing": True},
            {"id": "w_w", "start": [100.0, 4100.0], "end": [100.0, 100.0], "thickness_mm": 200.0, "load_bearing": True},
            {"id": "w_mid", "start": [3100.0, 100.0], "end": [3100.0, 4100.0], "thickness_mm": 200.0, "load_bearing": False},
        ],
        "openings": [],
        "fixed_obstacles": [],
        "rooms": [
            {"id": "r1", "name": "客厅", "polygon": [[200.0, 200.0], [3000.0, 200.0], [3000.0, 4000.0], [200.0, 4000.0]]},
            {"id": "r2", "name": "主卧", "polygon": [[3200.0, 200.0], [6000.0, 200.0], [6000.0, 4000.0], [3200.0, 4000.0]]},
        ],
        "dim_chains": dim_chains,
    }
    (base_dir / "base_shell.json").write_text(json.dumps(base), encoding="utf-8")
    sp = var_dir / "state.json"
    sp.write_text(json.dumps({"schema_version": "1.0", "variant_id": "v1", "base_shell_path": "../../base/base_shell.json", "items": []}), encoding="utf-8")
    return sp


def test_dim_chain_exact_match_passes(tmp_path: Path) -> None:
    sp = _make_dim_project(
        tmp_path,
        [{"name": "南向轴线", "axis": "x", "scan_coord_mm": 2000.0, "start_mm": 100.0, "segments_mm": [3000.0, 3000.0], "ref": "center"}],
    )
    rep = run_solve_check(sp)
    assert rep.ok
    assert not any(iss.code.startswith("DIM_CHAIN_") for iss in rep.issues)


def test_dim_chain_center_ref_catches_shift_and_conflict(tmp_path: Path) -> None:
    sp = _make_dim_project(
        tmp_path,
        [
            {"name": "南向轴线", "axis": "x", "scan_coord_mm": 2000.0, "start_mm": 100.0, "segments_mm": [3100.0, 2900.0], "ref": "center"},
            {"name": "北向轴线", "axis": "x", "scan_coord_mm": 2000.0, "start_mm": 100.0, "segments_mm": [3140.0, 2860.0], "ref": "center"},
        ],
    )
    rep = run_solve_check(sp)
    codes = {iss.code for iss in rep.issues}
    assert "DIM_CHAIN_MISMATCH" in codes
    assert "DIM_CHAIN_CONFLICT" in codes
