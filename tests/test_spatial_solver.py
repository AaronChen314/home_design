"""Unit tests for spatial placement solver (5 relative modes + locks + fail-loud)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from hd.spatial.solver import load_scene, solve_scene


def _write_mini_project(tmp_path: Path, items: list[dict[str, object]], **variant_extra: object) -> Path:
    base_dir = tmp_path / "base"
    var_dir = tmp_path / "variants" / "v1"
    base_dir.mkdir(parents=True)
    var_dir.mkdir(parents=True)

    base = {
        "schema_version": "1.0",
        "unit": "mm",
        "outer_boundary": [[0.0, 0.0], [5000.0, 0.0], [5000.0, 4000.0], [0.0, 4000.0]],
        "walls": [
            {"id": "w_s", "start": [100.0, 100.0], "end": [4900.0, 100.0], "thickness_mm": 200.0, "load_bearing": True},
            {"id": "w_e", "start": [4900.0, 100.0], "end": [4900.0, 3900.0], "thickness_mm": 200.0, "load_bearing": True},
            {"id": "w_n", "start": [4900.0, 3900.0], "end": [100.0, 3900.0], "thickness_mm": 200.0, "load_bearing": True},
            {"id": "w_w", "start": [100.0, 3900.0], "end": [100.0, 100.0], "thickness_mm": 200.0, "load_bearing": True},
        ],
        "openings": [],
        "fixed_obstacles": [],
        "rooms": [
            {"id": "r1", "name": "客厅", "polygon": [[200.0, 200.0], [4800.0, 200.0], [4800.0, 3800.0], [200.0, 3800.0]]}
        ],
    }
    (base_dir / "base_shell.json").write_text(json.dumps(base), encoding="utf-8")

    state = {
        "schema_version": "1.0",
        "variant_id": "v1",
        "base_shell_path": "../../base/base_shell.json",
        "items": items,
        **variant_extra,
    }
    state_path = var_dir / "state.json"
    state_path.write_text(json.dumps(state), encoding="utf-8")
    return state_path


def test_five_placement_modes(tmp_path: Path) -> None:
    items = [
        {
            "id": "sofa",
            "name": "沙发",
            "category": "sofa",
            "room_id": "r1",
            "size_mm": [2000.0, 900.0, 800.0],
            "placement": {"mode": "against_wall", "wall_id": "w_w", "align": "center"},
        },
        {
            "id": "table",
            "name": "茶几",
            "category": "table",
            "room_id": "r1",
            "size_mm": [1000.0, 600.0, 400.0],
            "placement": {"mode": "in_front_of", "target_item_id": "sofa", "gap_mm": 400.0},
        },
        {
            "id": "cab_corner",
            "name": "角柜",
            "category": "cabinet",
            "room_id": "r1",
            "size_mm": [800.0, 400.0, 2000.0],
            "placement": {"mode": "corner", "wall_id": "w_n", "secondary_wall_id": "w_e", "offset_mm": 100.0},
        },
        {
            "id": "tv",
            "name": "电视柜",
            "category": "cabinet",
            "room_id": "r1",
            "size_mm": [2200.0, 400.0, 500.0],
            "placement": {"mode": "fill_wall", "wall_id": "w_s"},
        },
        {
            "id": "rug_stool",
            "name": "圆凳",
            "category": "chair",
            "room_id": "r1",
            "size_mm": [450.0, 450.0, 420.0],
            "placement": {"mode": "center", "offset_mm": 500.0},
        },
    ]
    state_path = _write_mini_project(tmp_path, items)
    solved = solve_scene(load_scene(state_path))
    by_id = {it.id: it.computed_transform for it in solved.items}

    # Sofa back flush to w_w inner face x=200 => center x = 200 + 450 = 650, faces East (270 deg)
    assert by_id["sofa"].x_mm == pytest.approx(650.0, abs=0.5)
    assert by_id["sofa"].y_mm == pytest.approx(2000.0, abs=0.5)
    assert by_id["sofa"].rot_deg == pytest.approx(270.0, abs=0.1)

    # Coffee table 400mm in front of sofa => x = 650 + 450 + 400 + 300 = 1800
    assert by_id["table"].x_mm == pytest.approx(1800.0, abs=0.5)
    assert by_id["table"].y_mm == pytest.approx(2000.0, abs=0.5)

    # Corner cabinet flush to w_n (y=3800-200=3600) and inset 100mm from w_e (x=4800-100-400=4300)
    assert by_id["cab_corner"].x_mm == pytest.approx(4300.0, abs=0.5)
    assert by_id["cab_corner"].y_mm == pytest.approx(3600.0, abs=0.5)
    assert by_id["cab_corner"].rot_deg == pytest.approx(180.0, abs=0.1)

    # Fill wall on w_s => centered x=2500, y=200+200=400, facing North (0 deg)
    assert by_id["tv"].x_mm == pytest.approx(2500.0, abs=0.5)
    assert by_id["tv"].y_mm == pytest.approx(400.0, abs=0.5)
    assert by_id["tv"].rot_deg == pytest.approx(0.0, abs=0.1)

    # Center + offset_mm=500 => (3000, 2000)
    assert by_id["rug_stool"].x_mm == pytest.approx(3000.0, abs=0.5)
    assert by_id["rug_stool"].y_mm == pytest.approx(2000.0, abs=0.5)


def test_locked_by_user_and_fail_loud_unknown_wall(tmp_path: Path) -> None:
    locked_item = [
        {
            "id": "locked_chair",
            "name": "锁定位单椅",
            "category": "chair",
            "room_id": "r1",
            "size_mm": [600.0, 600.0, 800.0],
            "locked_by_user": True,
            "placement": {"mode": "center"},
            "computed_transform": {"x_mm": 1234.0, "y_mm": 2345.0, "z_mm": 0.0, "rot_deg": 45.0},
        }
    ]
    solved = solve_scene(load_scene(_write_mini_project(tmp_path, locked_item)))
    assert solved.items[0].computed_transform.x_mm == 1234.0

    bad_item = [
        {
            "id": "bad",
            "name": "坏家具",
            "category": "sofa",
            "room_id": "r1",
            "size_mm": [1000.0, 800.0, 800.0],
            "placement": {"mode": "against_wall", "wall_id": "w_nonexistent"},
        }
    ]
    with pytest.raises(ValueError, match="w_nonexistent"):
        solve_scene(load_scene(_write_mini_project(tmp_path / "bad", bad_item)))
