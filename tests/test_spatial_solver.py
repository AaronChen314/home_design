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


def test_beside_behind_and_circle_polygon(tmp_path: Path) -> None:
    from hd.spatial.geom import item_polygon

    items = [
        # Put nightstands BEFORE bed to verify topological dependency resolution
        {
            "id": "ns_left",
            "name": "左床头柜",
            "category": "cabinet",
            "room_id": "r1",
            "size_mm": [500.0, 450.0, 500.0],
            "placement": {"mode": "beside_left", "target_item_id": "bed", "gap_mm": 20.0},
        },
        {
            "id": "ns_right",
            "name": "右床头柜",
            "category": "cabinet",
            "room_id": "r1",
            "size_mm": [500.0, 450.0, 500.0],
            "placement": {"mode": "beside_right", "target_item_id": "bed", "gap_mm": 20.0},
        },
        {
            "id": "bed",
            "name": "双人床",
            "category": "bed",
            "room_id": "r1",
            "size_mm": [1800.0, 2100.0, 1000.0],
            "placement": {"mode": "against_wall", "wall_id": "w_n", "align": "center"},
        },
        {
            "id": "sofa_c",
            "name": "居中沙发",
            "category": "sofa",
            "room_id": "r1",
            "size_mm": [2000.0, 900.0, 800.0],
            "placement": {"mode": "center", "rot_deg": 0.0},
        },
        {
            "id": "screen_back",
            "name": "沙发背屏风",
            "category": "other",
            "room_id": "r1",
            "size_mm": [1800.0, 80.0, 1600.0],
            "placement": {"mode": "behind", "target_item_id": "sofa_c", "gap_mm": 50.0, "rot_deg": 180.0},
        },
        {
            "id": "round_tea",
            "name": "圆茶桌",
            "category": "table",
            "room_id": "r1",
            "shape": "circle",
            "size_mm": [1000.0, 1000.0, 740.0],
            "placement": {"mode": "absolute", "position_mm": [1000.0, 1000.0, 0.0]},
        },
    ]
    solved = solve_scene(load_scene(_write_mini_project(tmp_path, items)))
    by_id = {it.id: it for it in solved.items}

    # Bed back at y=3800 facing South (180 deg) => bed center y = 3800 - 1050 = 2750
    # Nightstand depth=450, back aligned flush to y=3800 => nightstand center y = 3800 - 225 = 3575
    assert by_id["bed"].computed_transform.y_mm == pytest.approx(2750.0, abs=0.5)
    assert by_id["ns_left"].computed_transform.y_mm == pytest.approx(3575.0, abs=0.5)
    assert by_id["ns_right"].computed_transform.y_mm == pytest.approx(3575.0, abs=0.5)
    # Facing South (180 deg), local +X (right) is West (-X) and local -X (left) is East (+X)
    assert by_id["ns_right"].computed_transform.x_mm == pytest.approx(2500.0 - 900.0 - 250.0 - 20.0, abs=0.5)
    assert by_id["ns_left"].computed_transform.x_mm == pytest.approx(2500.0 + 900.0 + 250.0 + 20.0, abs=0.5)

    # Behind sofa_c (rot=0, facing +Y) => screen y = 2000 - (450 + 40 + 50) = 1460, rot=180
    assert by_id["screen_back"].computed_transform.y_mm == pytest.approx(1460.0, abs=0.5)
    assert by_id["screen_back"].computed_transform.rot_deg == pytest.approx(180.0, abs=0.1)

    # Circle polygon area ~ pi * 500^2, strictly smaller than 1000x1000 square
    c_poly = item_polygon(by_id["round_tea"])
    assert c_poly.area == pytest.approx(3.14159 * 500.0 * 500.0, rel=0.02)


def test_in_opening_placement_and_fail_loud(tmp_path: Path) -> None:
    proj = tmp_path / "open_proj"
    base_dir, var_dir = proj / "base", proj / "variants" / "v1"
    base_dir.mkdir(parents=True)
    var_dir.mkdir(parents=True)
    base = {
        "schema_version": "1.0", "unit": "mm",
        "outer_boundary": [[0.0, 0.0], [5000.0, 0.0], [5000.0, 4000.0], [0.0, 4000.0]],
        "walls": [
            {"id": "w_s", "start": [140.0, 140.0], "end": [4860.0, 140.0], "thickness_mm": 280.0, "load_bearing": True},
            {"id": "w_e", "start": [4860.0, 140.0], "end": [4860.0, 3860.0], "thickness_mm": 280.0, "load_bearing": True},
            {"id": "w_n", "start": [4860.0, 3860.0], "end": [140.0, 3860.0], "thickness_mm": 280.0, "load_bearing": True},
            {"id": "w_w", "start": [140.0, 3860.0], "end": [140.0, 140.0], "thickness_mm": 280.0, "load_bearing": True},
        ],
        "openings": [
            {"id": "win_e", "kind": "window", "wall_id": "w_e", "offset_mm": 1000.0, "width_mm": 1800.0, "height_mm": 1950.0, "sill_mm": 450.0},
            {"id": "sd_s", "kind": "sliding_door", "wall_id": "w_s", "offset_mm": 1000.0, "width_mm": 2000.0, "height_mm": 2200.0, "sill_mm": 0.0},
        ],
        "rooms": [{"id": "r1", "name": "次卧", "polygon": [[280.0, 280.0], [4720.0, 280.0], [4720.0, 3720.0], [280.0, 3720.0]]}],
    }
    (base_dir / "base_shell.json").write_text(json.dumps(base), encoding="utf-8")
    sp = var_dir / "state.json"
    sp.write_text(json.dumps({
        "schema_version": "1.0", "variant_id": "v1", "base_shell_path": "../../base/base_shell.json",
        "items": [
            {"id": "curt_e", "name": "C1", "symbol": "curtain", "category": "other", "room_id": "r1",
             "size_mm": [850.0, 100.0, 1940.0], "placement": {"mode": "in_opening", "opening_id": "win_e", "align": "start", "offset_mm": 20.0}},
            {"id": "sheer_s", "name": "S1", "symbol": "sheer", "category": "other", "room_id": "r1",
             "size_mm": [1800.0, 80.0, 2200.0], "placement": {"mode": "in_opening", "opening_id": "sd_s", "align": "center"}},
        ],
    }), encoding="utf-8")
    solved = solve_scene(load_scene(sp))
    by_id = {it.id: it.computed_transform for it in solved.items}
    # w_e: start=(4860,140), inward normal=(-1,0), thickness=280 -> n_off = 140 - 50 - 20 = 70 -> x = 4790
    assert by_id["curt_e"].x_mm == pytest.approx(4790.0, abs=0.5)
    assert by_id["curt_e"].y_mm == pytest.approx(140.0 + 1000.0 + 425.0 + 20.0, abs=0.5)
    assert by_id["curt_e"].z_mm == pytest.approx(452.0, abs=0.1)
    assert by_id["sheer_s"].z_mm == pytest.approx(0.0, abs=0.1)
    assert by_id["sheer_s"].x_mm == pytest.approx(140.0 + 1000.0 + 1000.0, abs=0.5)

    bad_sp = var_dir / "bad.json"
    bad_sp.write_text(json.dumps({
        "schema_version": "1.0", "variant_id": "v1", "base_shell_path": "../../base/base_shell.json",
        "items": [{"id": "bad", "name": "X", "category": "other", "room_id": "r1", "size_mm": [800, 100, 1000], "placement": {"mode": "in_opening", "opening_id": "no_such_op"}}],
    }), encoding="utf-8")
    with pytest.raises(ValueError, match="no_such_op"):
        solve_scene(load_scene(bad_sp))


def test_full_repartition_merges_base_rooms(tmp_path: Path) -> None:
    proj = tmp_path / "merge_proj"
    (proj / "base").mkdir(parents=True)
    (proj / "variants" / "v1").mkdir(parents=True)
    base = {
        "schema_version": "1.0", "unit": "mm",
        "outer_boundary": [[0.0, 0.0], [4000.0, 0.0], [4000.0, 3000.0], [0.0, 3000.0]],
        "walls": [
            {"id": "w_s", "start": [100.0, 100.0], "end": [3900.0, 100.0], "thickness_mm": 200.0, "load_bearing": True},
            {"id": "w_e", "start": [3900.0, 100.0], "end": [3900.0, 2900.0], "thickness_mm": 200.0, "load_bearing": True},
            {"id": "w_n", "start": [3900.0, 2900.0], "end": [100.0, 2900.0], "thickness_mm": 200.0, "load_bearing": True},
            {"id": "w_w", "start": [100.0, 2900.0], "end": [100.0, 100.0], "thickness_mm": 200.0, "load_bearing": True},
            {"id": "w_mid", "start": [2000.0, 200.0], "end": [2000.0, 2800.0], "thickness_mm": 120.0, "load_bearing": False},
        ],
        "rooms": [
            {"id": "r_a", "name": "厨房", "polygon": [[200.0, 200.0], [1940.0, 200.0], [1940.0, 2800.0], [200.0, 2800.0]]},
            {"id": "r_b", "name": "生活阳台", "polygon": [[2060.0, 200.0], [3800.0, 200.0], [3800.0, 2800.0], [2060.0, 2800.0]]},
        ],
    }
    (proj / "base" / "base_shell.json").write_text(json.dumps(base), encoding="utf-8")
    sp = proj / "variants" / "v1" / "state.json"
    sp.write_text(json.dumps({
        "schema_version": "1.0", "variant_id": "v1", "base_shell_path": "../../base/base_shell.json",
        "demolished_wall_ids": ["w_mid"],
        "rooms": [{"id": "r_a", "name": "合并大厨房", "polygon": [[200.0, 200.0], [3800.0, 200.0], [3800.0, 2800.0], [200.0, 2800.0]]}],
    }), encoding="utf-8")
    scene = load_scene(sp)
    assert [r.id for r in scene.rooms] == ["r_a"]
    assert scene.rooms[0].name == "合并大厨房"

