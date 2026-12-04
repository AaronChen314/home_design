"""Unit tests for validation rules and multi-room variant pass/snapshot behavior."""

from __future__ import annotations

import json
from pathlib import Path

from hd.spatial.validator import run_solve_check


def _make_rule_project(
    tmp_path: Path,
    *,
    demolished: list[str] | None = None,
    items: list[dict[str, object]] | None = None,
) -> Path:
    base_dir = tmp_path / "base"
    var_dir = tmp_path / "variants" / "v1"
    base_dir.mkdir(parents=True)
    var_dir.mkdir(parents=True)

    base = {
        "schema_version": "1.0",
        "unit": "mm",
        "outer_boundary": [[0.0, 0.0], [4200.0, 0.0], [4200.0, 3600.0], [0.0, 3600.0]],
        "walls": [
            {"id": "w_s", "start": [100.0, 100.0], "end": [4100.0, 100.0], "thickness_mm": 200.0, "load_bearing": True},
            {"id": "w_e", "start": [4100.0, 100.0], "end": [4100.0, 3500.0], "thickness_mm": 200.0, "load_bearing": True},
            {"id": "w_n", "start": [4100.0, 3500.0], "end": [100.0, 3500.0], "thickness_mm": 200.0, "load_bearing": False},
            {"id": "w_w", "start": [100.0, 3500.0], "end": [100.0, 100.0], "thickness_mm": 200.0, "load_bearing": True},
        ],
        "openings": [
            {"id": "op_door", "kind": "door", "wall_id": "w_s", "offset_mm": 200.0, "width_mm": 900.0, "height_mm": 2100.0, "swing": "in_left"}
        ],
        "fixed_obstacles": [],
        "rooms": [
            {"id": "r1", "name": "主卧", "polygon": [[200.0, 200.0], [4000.0, 200.0], [4000.0, 3400.0], [200.0, 3400.0]]}
        ],
    }
    (base_dir / "base_shell.json").write_text(json.dumps(base), encoding="utf-8")

    state = {
        "schema_version": "1.0",
        "variant_id": "v1",
        "base_shell_path": "../../base/base_shell.json",
        "demolished_wall_ids": demolished or [],
        "items": items or [],
    }
    state_path = var_dir / "state.json"
    state_path.write_text(json.dumps(state), encoding="utf-8")
    return state_path


def test_load_bearing_demolition_blocked(tmp_path: Path) -> None:
    state_path = _make_rule_project(tmp_path, demolished=["w_s"])
    report = run_solve_check(state_path)
    assert not report.ok
    assert any(iss.code == "LOAD_BEARING_DEMOLITION" for iss in report.issues)


def test_door_swing_and_clearance_diagnostics(tmp_path: Path) -> None:
    items = [
        {
            "id": "bed_01",
            "name": "双人床",
            "category": "bed",
            "room_id": "r1",
            "size_mm": [1800.0, 2100.0, 950.0],
            "placement": {"mode": "against_wall", "wall_id": "w_w", "align": "end", "offset_mm": 200.0},
        },
        {
            "id": "wardrobe_01",
            "name": "衣柜",
            "category": "wardrobe",
            "room_id": "r1",
            "size_mm": [2000.0, 600.0, 2400.0],
            "placement": {"mode": "against_wall", "wall_id": "w_n", "align": "end", "offset_mm": 300.0},
        },
    ]
    state_path = _make_rule_project(tmp_path, items=items)
    report = run_solve_check(state_path)
    codes = {iss.code for iss in report.issues}
    assert not report.ok
    assert "DOOR_SWING_COLLISION" in codes
    assert "CLEARANCE_INSUFFICIENT" in codes
    clr_issue = next(i for i in report.issues if i.code == "CLEARANCE_INSUFFICIENT")
    assert clr_issue.actual_mm is not None and clr_issue.required_mm == 750.0
    assert len(clr_issue.fix_suggestions) >= 1


def test_multi_room_variants_pass_and_snapshot(tmp_path: Path) -> None:
    base_dir = tmp_path / "base"
    base_dir.mkdir(parents=True)
    base = {
        "schema_version": "1.0",
        "unit": "mm",
        "outer_boundary": [[0.0, 0.0], [9000.0, 0.0], [9000.0, 5000.0], [0.0, 5000.0]],
        "walls": [
            {"id": "w_s", "start": [100.0, 100.0], "end": [8900.0, 100.0], "thickness_mm": 200.0, "load_bearing": True},
            {"id": "w_e", "start": [8900.0, 100.0], "end": [8900.0, 4900.0], "thickness_mm": 200.0, "load_bearing": True},
            {"id": "w_n", "start": [8900.0, 4900.0], "end": [100.0, 4900.0], "thickness_mm": 200.0, "load_bearing": True},
            {"id": "w_w", "start": [100.0, 4900.0], "end": [100.0, 100.0], "thickness_mm": 200.0, "load_bearing": True},
            {"id": "w_part", "start": [5000.0, 200.0], "end": [5000.0, 4800.0], "thickness_mm": 120.0, "load_bearing": False},
        ],
        "openings": [
            {"id": "op_part_door", "kind": "door", "wall_id": "w_part", "offset_mm": 3500.0, "width_mm": 850.0, "height_mm": 2100.0, "swing": "out_right"}
        ],
        "fixed_obstacles": [
            {"id": "obs_pipe", "kind": "pipe", "room_id": "r_study", "center": [8625.0, 4625.0], "width_mm": 350.0, "depth_mm": 350.0}
        ],
        "rooms": [
            {"id": "r_living", "name": "客厅", "polygon": [[200.0, 200.0], [4940.0, 200.0], [4940.0, 4800.0], [200.0, 4800.0]]},
            {"id": "r_study", "name": "书房", "polygon": [[5060.0, 200.0], [8800.0, 200.0], [8800.0, 4800.0], [5060.0, 4800.0]]},
        ],
    }
    (base_dir / "base_shell.json").write_text(json.dumps(base), encoding="utf-8")

    variants = {
        "v1_closed": {
            "demolished_wall_ids": [],
            "items": [
                {"id": "sofa_01", "name": "沙发", "category": "sofa", "room_id": "r_living", "size_mm": [2600.0, 950.0, 820.0], "placement": {"mode": "against_wall", "wall_id": "w_w", "align": "center"}},
                {"id": "table_01", "name": "茶几", "category": "table", "room_id": "r_living", "size_mm": [1200.0, 650.0, 420.0], "placement": {"mode": "in_front_of", "target_item_id": "sofa_01", "gap_mm": 450.0}},
                {"id": "desk_01", "name": "书桌", "category": "desk", "room_id": "r_study", "size_mm": [1600.0, 750.0, 750.0], "placement": {"mode": "against_wall", "wall_id": "w_e", "align": "start", "offset_mm": 1200.0}},
            ],
        },
        "v2_open": {
            "demolished_wall_ids": ["w_part"],
            "demolished_opening_ids": ["op_part_door"],
            "room_overrides": {"r_study": "开放式书房"},
            "items": [
                {"id": "sofa_01", "name": "沙发", "category": "sofa", "room_id": "r_living", "size_mm": [2600.0, 950.0, 820.0], "placement": {"mode": "against_wall", "wall_id": "w_w", "align": "center"}},
                {"id": "bookcase_01", "name": "整墙书柜", "category": "cabinet", "room_id": "r_study", "size_mm": [2400.0, 380.0, 2400.0], "placement": {"mode": "corner", "wall_id": "w_s", "secondary_wall_id": "w_e", "offset_mm": 400.0}, "lod200": {"door_count": 4, "finish": "walnut"}},
            ],
        },
    }

    for var_name, payload in variants.items():
        var_dir = tmp_path / "variants" / var_name
        var_dir.mkdir(parents=True)
        state = {"schema_version": "1.0", "variant_id": var_name, "base_shell_path": "../../base/base_shell.json", **payload}
        state_path = var_dir / "state.json"
        state_path.write_text(json.dumps(state), encoding="utf-8")

        report = run_solve_check(state_path)
        assert report.ok, f"{var_name} failed: {[i.model_dump() for i in report.issues]}"
        assert report.error_count == 0
        assert report.snapshot_path and Path(report.snapshot_path).exists()
        svg = Path(report.layout_svg_path)
        assert svg.exists() and "<svg" in svg.read_text(encoding="utf-8")
