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


def test_group_id_clearance_and_chair_tuck_exemptions(tmp_path: Path) -> None:
    # 1. Dining table + chair tucked 120mm under table edge in same group => PASS
    dining_items = [
        {
            "id": "dining_table",
            "name": "餐桌",
            "category": "table",
            "group_id": "dining_set",
            "room_id": "r1",
            "size_mm": [1600.0, 900.0, 750.0],
            "placement": {"mode": "center"},
        },
        {
            "id": "dining_chair",
            "name": "餐椅",
            "category": "chair",
            "group_id": "dining_set",
            "room_id": "r1",
            "size_mm": [480.0, 480.0, 820.0],
            "placement": {"mode": "in_front_of", "target_item_id": "dining_table", "gap_mm": -120.0, "rot_deg": 180.0},
        },
    ]
    report_dining = run_solve_check(_make_rule_project(tmp_path / "ok_dining", items=dining_items))
    assert report_dining.ok, f"Unexpected dining issues: {[i.model_dump() for i in report_dining.issues]}"

    # 2. Desk + chair in same group_id => exempt from desk front clearance (150mm < 700mm)
    study_items = [
        {
            "id": "desk_01",
            "name": "书桌",
            "category": "desk",
            "group_id": "study_set",
            "room_id": "r1",
            "size_mm": [1400.0, 700.0, 750.0],
            "placement": {"mode": "against_wall", "wall_id": "w_n", "align": "center"},
        },
        {
            "id": "desk_chair",
            "name": "书椅",
            "category": "chair",
            "group_id": "study_set",
            "room_id": "r1",
            "size_mm": [520.0, 520.0, 900.0],
            "placement": {"mode": "in_front_of", "target_item_id": "desk_01", "gap_mm": 150.0, "rot_deg": 180.0},
        },
    ]
    report_study = run_solve_check(_make_rule_project(tmp_path / "ok_study", items=study_items))
    assert report_study.ok, f"Unexpected study issues: {[i.model_dump() for i in report_study.issues]}"

    # Chair overlapped >200mm (300mm) or ungrouped must still fail
    bad_items = [
        {
            "id": "dining_table",
            "name": "餐桌",
            "category": "table",
            "group_id": "dining_set",
            "room_id": "r1",
            "size_mm": [1600.0, 900.0, 750.0],
            "placement": {"mode": "center"},
        },
        {
            "id": "dining_chair",
            "name": "餐椅",
            "category": "chair",
            "group_id": "dining_set",
            "room_id": "r1",
            "size_mm": [480.0, 480.0, 820.0],
            "placement": {"mode": "in_front_of", "target_item_id": "dining_table", "gap_mm": -300.0, "rot_deg": 180.0},
        },
    ]
    report_bad = run_solve_check(_make_rule_project(tmp_path / "bad_tuck", items=bad_items))
    assert not report_bad.ok
    assert any(i.code == "ITEM_COLLISION" for i in report_bad.issues)

    # Vertical Z non-overlap: bay-window curtain at z_mm=450 above 450mm sill must NOT collide
    stacked_items = [
        {
            "id": "bay_sill",
            "name": "主卧飘窗",
            "category": "other",
            "room_id": "r1",
            "size_mm": [2000.0, 500.0, 450.0],
            "placement": {"mode": "absolute", "position_mm": [2000.0, 2000.0, 0.0]},
        },
        {
            "id": "bay_curtain",
            "name": "飘窗窗帘",
            "category": "other",
            "room_id": "r1",
            "size_mm": [2000.0, 120.0, 2200.0],
            "placement": {"mode": "absolute", "position_mm": [2000.0, 1850.0, 450.0]},
        },
    ]
    report_stacked = run_solve_check(_make_rule_project(tmp_path / "ok_stacked_z", items=stacked_items))
    assert report_stacked.ok, f"Unexpected stacked Z issues: {[i.model_dump() for i in report_stacked.issues]}"

    # Recessed window-niche curtain inside opening Z-span passes; item below sill_mm still fails WALL_COLLISION
    base_win = {
        "schema_version": "1.0", "unit": "mm",
        "outer_boundary": [[0.0, 0.0], [5000.0, 0.0], [5000.0, 5000.0], [0.0, 5000.0]],
        "walls": [
            {"id": "w_s", "start": [140.0, 140.0], "end": [4860.0, 140.0], "thickness_mm": 280.0, "load_bearing": True},
            {"id": "w_e", "start": [4860.0, 140.0], "end": [4860.0, 4860.0], "thickness_mm": 280.0, "load_bearing": True},
            {"id": "w_n", "start": [4860.0, 4860.0], "end": [140.0, 4860.0], "thickness_mm": 280.0, "load_bearing": True},
            {"id": "w_w", "start": [140.0, 4860.0], "end": [140.0, 140.0], "thickness_mm": 280.0, "load_bearing": True},
        ],
        "openings": [{"id": "win_e", "kind": "window", "wall_id": "w_e", "offset_mm": 1200.0, "width_mm": 2000.0, "height_mm": 1950.0, "sill_mm": 450.0}],
        "fixed_obstacles": [],
        "rooms": [{"id": "r1", "name": "次卧", "polygon": [[280.0, 280.0], [4720.0, 280.0], [4720.0, 4720.0], [280.0, 4720.0]]}],
    }
    niche_dir = tmp_path / "niche_ok"
    (niche_dir / "base").mkdir(parents=True)
    (niche_dir / "variants" / "v1").mkdir(parents=True)
    (niche_dir / "base" / "base_shell.json").write_text(json.dumps(base_win), encoding="utf-8")
    ok_niche = {
        "schema_version": "1.0", "variant_id": "v1", "base_shell_path": "../../base/base_shell.json",
        "items": [{"id": "curt_niche", "name": "窗帘", "category": "other", "room_id": "r1", "size_mm": [100.0, 1800.0, 1940.0],
                   "placement": {"mode": "absolute", "position_mm": [4860.0, 2340.0, 452.0]}}],
    }
    ok_sp = niche_dir / "variants" / "v1" / "state.json"
    ok_sp.write_text(json.dumps(ok_niche), encoding="utf-8")
    assert run_solve_check(ok_sp).ok

    bad_niche = {
        "schema_version": "1.0", "variant_id": "v1", "base_shell_path": "../../base/base_shell.json",
        "items": [{"id": "low_box", "name": "踢脚柜", "category": "cabinet", "room_id": "r1", "size_mm": [100.0, 1800.0, 400.0],
                   "placement": {"mode": "absolute", "position_mm": [4860.0, 2340.0, 0.0]}}],
    }
    bad_sp = niche_dir / "variants" / "v1" / "bad_state.json"
    bad_sp.write_text(json.dumps(bad_niche), encoding="utf-8")
    bad_rep = run_solve_check(bad_sp)
    assert not bad_rep.ok and any(i.code == "WALL_COLLISION" for i in bad_rep.issues)


def test_overhead_beam_3d_z_clearance_and_dashed_svg(tmp_path: Path) -> None:
    """Overhead beam (kind='beam' with soffit_z_mm) must render dashed and only collide when item_top_z > soffit_z_mm."""
    proj_dir = tmp_path / "beam_case"
    (proj_dir / "base").mkdir(parents=True)
    (proj_dir / "variants" / "v1").mkdir(parents=True)
    base = {
        "schema_version": "1.0",
        "unit": "mm",
        "ceiling_height_mm": 2700.0,
        "outer_boundary": [[0.0, 0.0], [5000.0, 0.0], [5000.0, 5000.0], [0.0, 5000.0]],
        "walls": [
            {"id": "w_s", "start": [100.0, 100.0], "end": [4900.0, 100.0], "thickness_mm": 200.0, "load_bearing": True},
            {"id": "w_e", "start": [4900.0, 100.0], "end": [4900.0, 4900.0], "thickness_mm": 200.0, "load_bearing": True},
            {"id": "w_n", "start": [4900.0, 4900.0], "end": [100.0, 4900.0], "thickness_mm": 200.0, "load_bearing": True},
            {"id": "w_w", "start": [100.0, 4900.0], "end": [100.0, 100.0], "thickness_mm": 200.0, "load_bearing": True},
        ],
        "openings": [],
        "fixed_obstacles": [
            {
                "id": "obs_beam_01",
                "kind": "beam",
                "room_id": "r1",
                "center": [2500.0, 2500.0],
                "width_mm": 240.0,
                "depth_mm": 4000.0,
                "height_mm": 310.0,
                "soffit_z_mm": 2390.0,
            }
        ],
        "rooms": [{"id": "r1", "name": "客厅", "polygon": [[200.0, 200.0], [4800.0, 200.0], [4800.0, 4800.0], [200.0, 4800.0]]}],
    }
    (proj_dir / "base" / "base_shell.json").write_text(json.dumps(base), encoding="utf-8")

    # 1. Sofa under beam (top 820 <= 2390) passes and beam renders as dashed outline (fill="none")
    ok_state = {
        "schema_version": "1.0",
        "variant_id": "v1",
        "base_shell_path": "../../base/base_shell.json",
        "items": [
            {
                "id": "sofa_under_beam",
                "name": "沙发",
                "category": "sofa",
                "room_id": "r1",
                "size_mm": [2000.0, 900.0, 820.0],
                "placement": {"mode": "center"},
            }
        ],
    }
    sp_ok = proj_dir / "variants" / "v1" / "state.json"
    sp_ok.write_text(json.dumps(ok_state), encoding="utf-8")
    rep_ok = run_solve_check(sp_ok)
    assert rep_ok.ok, f"Unexpected beam issues: {[i.model_dump() for i in rep_ok.issues]}"
    svg_text = Path(rep_ok.layout_svg_path).read_text(encoding="utf-8")
    assert 'id="obs_beam_01"' in svg_text
    assert 'fill="none" stroke="#94A3B8"' in svg_text

    # 2. Tall cabinet penetrating beam soffit (top 2500 > 2390) fails OBSTACLE_COLLISION
    bad_state = {
        "schema_version": "1.0",
        "variant_id": "v1",
        "base_shell_path": "../../base/base_shell.json",
        "items": [
            {
                "id": "tall_hit_beam",
                "name": "通顶高柜",
                "category": "cabinet",
                "room_id": "r1",
                "size_mm": [1000.0, 600.0, 2500.0],
                "placement": {"mode": "center"},
            }
        ],
    }
    sp_bad = proj_dir / "variants" / "v1" / "bad_state.json"
    sp_bad.write_text(json.dumps(bad_state), encoding="utf-8")
    rep_bad = run_solve_check(sp_bad)
    assert not rep_bad.ok and any(i.code == "OBSTACLE_COLLISION" for i in rep_bad.issues)
