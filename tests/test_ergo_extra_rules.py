"""Tests for Slice 1.1 extended ergonomic, room-area, and snapshot-drop rules."""

from __future__ import annotations

import json
from pathlib import Path

from hd.spatial.validator import run_solve_check


def _build_base(
    tmp_path: Path,
    *,
    openings: list[dict[str, object]] | None = None,
    expected_area_m2: float | None = None,
) -> Path:
    base_dir = tmp_path / "base"
    var_dir = tmp_path / "variants" / "v1"
    base_dir.mkdir(parents=True)
    var_dir.mkdir(parents=True)
    room: dict[str, object] = {
        "id": "r1",
        "name": "客厅",
        "polygon": [[200.0, 200.0], [4200.0, 200.0], [4200.0, 3200.0], [200.0, 3200.0]],
    }
    if expected_area_m2 is not None:
        room["expected_area_m2"] = expected_area_m2
    base = {
        "schema_version": "1.0",
        "unit": "mm",
        "outer_boundary": [[0.0, 0.0], [4400.0, 0.0], [4400.0, 3400.0], [0.0, 3400.0]],
        "walls": [
            {"id": "w_s", "start": [100.0, 100.0], "end": [4300.0, 100.0], "thickness_mm": 200.0, "load_bearing": True},
            {"id": "w_e", "start": [4300.0, 100.0], "end": [4300.0, 3300.0], "thickness_mm": 200.0, "load_bearing": True},
            {"id": "w_n", "start": [4300.0, 3300.0], "end": [100.0, 3300.0], "thickness_mm": 200.0, "load_bearing": True},
            {"id": "w_w", "start": [100.0, 3300.0], "end": [100.0, 100.0], "thickness_mm": 200.0, "load_bearing": True},
        ],
        "openings": openings or [],
        "fixed_obstacles": [],
        "rooms": [room],
    }
    (base_dir / "base_shell.json").write_text(json.dumps(base), encoding="utf-8")
    return var_dir / "state.json"


def _write_state(state_path: Path, items: list[dict[str, object]]) -> None:
    payload = {
        "schema_version": "1.0",
        "variant_id": "v1",
        "base_shell_path": "../../base/base_shell.json",
        "items": items,
    }
    state_path.write_text(json.dumps(payload), encoding="utf-8")


def test_tall_item_blocks_window_and_curtain_zone(tmp_path: Path) -> None:
    sp = _build_base(
        tmp_path,
        openings=[
            {"id": "win_n", "kind": "window", "wall_id": "w_n", "offset_mm": 1200.0, "width_mm": 1800.0, "height_mm": 1500.0, "sill_mm": 900.0},
            {"id": "sd_e", "kind": "sliding_door", "wall_id": "w_e", "offset_mm": 800.0, "width_mm": 1400.0, "height_mm": 2200.0},
        ],
        expected_area_m2=18.0,  # actual is 12.0 m2 -> triggers ROOM_AREA_MISMATCH
    )
    items = [
        {
            "id": "fridge_01",
            "name": "冰箱",
            "category": "appliance",
            "room_id": "r1",
            "size_mm": [800.0, 650.0, 1900.0],
            "placement": {"mode": "absolute", "position_mm": [2200.0, 2750.0, 0.0]},
        },
        {
            "id": "curt_w",
            "name": "西窗帘",
            "category": "other",
            "symbol": "curtain",
            "room_id": "r1",
            "size_mm": [150.0, 1800.0, 2600.0],
            "placement": {"mode": "absolute", "position_mm": [300.0, 1700.0, 0.0]},
        },
        {
            "id": "desk_near_curt",
            "name": "书桌",
            "category": "desk",
            "room_id": "r1",
            "size_mm": [600.0, 1200.0, 750.0],
            "placement": {"mode": "absolute", "position_mm": [720.0, 1700.0, 0.0]},
        },
        {
            "id": "cab_block_sd",
            "name": "阳台高柜",
            "category": "cabinet",
            "room_id": "r1",
            "size_mm": [600.0, 500.0, 2000.0],
            "placement": {"mode": "absolute", "position_mm": [3800.0, 1500.0, 0.0]},
        },
    ]
    _write_state(sp, items)
    rep = run_solve_check(sp)
    codes = {iss.code for iss in rep.issues}
    assert "TALL_ITEM_BLOCKS_WINDOW" in codes
    assert "SLIDING_DOOR_BLOCKED" in codes
    assert "CURTAIN_ZONE_BLOCKED" in codes
    assert "ROOM_AREA_MISMATCH" in codes


def test_snapshot_count_drop_warning(tmp_path: Path) -> None:
    sp = _build_base(tmp_path)
    two_items = [
        {"id": "sofa_1", "name": "沙发", "category": "sofa", "room_id": "r1", "size_mm": [1600.0, 800.0, 800.0], "placement": {"mode": "absolute", "position_mm": [1500.0, 1000.0, 0.0]}},
        {"id": "tbl_1", "name": "边几", "category": "table", "room_id": "r1", "size_mm": [500.0, 500.0, 500.0], "placement": {"mode": "absolute", "position_mm": [3000.0, 1000.0, 0.0]}},
    ]
    _write_state(sp, two_items)
    rep1 = run_solve_check(sp)
    assert rep1.ok and rep1.snapshot_path is not None

    _write_state(sp, two_items[:1])
    rep2 = run_solve_check(sp)
    assert any(iss.code == "COUNT_DROP_WARNING" for iss in rep2.issues)


def test_waist_high_counter_under_sealed_balcony_low_sill_allowed(tmp_path: Path) -> None:
    sp = _build_base(
        tmp_path,
        openings=[
            {"id": "win_bal", "kind": "window", "wall_id": "w_w", "offset_mm": 600.0, "width_mm": 1200.0, "height_mm": 2060.0, "sill_mm": 310.0},
        ],
    )
    _write_state(
        sp,
        [
            {
                "id": "kit_u_west",
                "name": "西侧地柜",
                "category": "cabinet",
                "room_id": "r1",
                "size_mm": [1000.0, 550.0, 830.0],
                "placement": {"mode": "absolute", "position_mm": [480.0, 1200.0, 0.0], "rot_deg": 270.0},
            }
        ],
    )
    rep = run_solve_check(sp)
    assert not any(iss.code == "TALL_ITEM_BLOCKS_WINDOW" for iss in rep.issues)


def test_corner_bay_bookcase_on_low_sill_window_allowed(tmp_path: Path) -> None:
    sp = _build_base(
        tmp_path,
        openings=[
            {"id": "win_bay", "kind": "window", "wall_id": "w_n", "offset_mm": 0.0, "width_mm": 1500.0, "height_mm": 1900.0, "sill_mm": 420.0},
        ],
    )
    _write_state(
        sp,
        [
            {
                "id": "bay_bookcase",
                "name": "飘窗到顶书架",
                "category": "cabinet",
                "room_id": "r1",
                "size_mm": [380.0, 580.0, 2400.0],
                "placement": {"mode": "absolute", "position_mm": [395.0, 2905.0, 0.0], "rot_deg": 180.0},
            }
        ],
    )
    rep = run_solve_check(sp)
    assert not any(iss.code == "TALL_ITEM_BLOCKS_WINDOW" for iss in rep.issues)
