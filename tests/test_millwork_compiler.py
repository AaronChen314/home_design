"""Unit tests for deterministic LOD-350 millwork compiler, living-room presets, and cutlist CSV."""

from __future__ import annotations

import csv
import json
from pathlib import Path

import pytest

from hd.millwork.compiler import compile_millwork_unit, cut_dimensions_mm
from hd.millwork.presets_living import build_living_millwork_presets, export_cutlist_csv
from hd.millwork.spec import CabinetModuleSpec, MillworkUnitSpec

REPO_ROOT = Path(__file__).resolve().parent.parent
PROJECT_01_STATE = REPO_ROOT / "projects" / "project_01" / "variants" / "v1_default" / "state.json"


def _aabb_overlap_mm3(a_center: tuple[float, float, float], a_size: tuple[float, float, float], b_center: tuple[float, float, float], b_size: tuple[float, float, float]) -> float:
    ax0, ay0, az0 = a_center[0] - a_size[0] / 2.0, a_center[1] - a_size[1] / 2.0, a_center[2] - a_size[2] / 2.0
    ax1, ay1, az1 = a_center[0] + a_size[0] / 2.0, a_center[1] + a_size[1] / 2.0, a_center[2] + a_size[2] / 2.0
    bx0, by0, bz0 = b_center[0] - b_size[0] / 2.0, b_center[1] - b_size[1] / 2.0, b_center[2] - b_size[2] / 2.0
    bx1, by1, bz1 = b_center[0] + b_size[0] / 2.0, b_center[1] + b_size[1] / 2.0, b_center[2] + b_size[2] / 2.0
    dx = max(0.0, min(ax1, bx1) - max(ax0, bx0))
    dy = max(0.0, min(ay1, by1) - max(ay0, by0))
    dz = max(0.0, min(az1, bz1) - max(az0, bz0))
    return dx * dy * dz


def test_living_presets_compile_and_fit_envelope() -> None:
    presets_default = build_living_millwork_presets()
    presets_state = build_living_millwork_presets(PROJECT_01_STATE)
    assert len(presets_default) == 3
    assert [p.overall_mm for p in presets_default] == [p.overall_mm for p in presets_state]
    assert [p.unit_id for p in presets_state] == [
        "01_客厅北墙标准多宝柜_单品",
        "02_客厅南墙壁炉侧薄款多宝柜_单品",
        "03_客厅北墙主书柜与双多宝柜_三联整组",
    ]
    assert presets_state[0].overall_mm == (1076.0, 450.0, 2480.0)
    assert presets_state[1].overall_mm == (1000.0, 290.0, 2480.0)
    assert presets_state[2].overall_mm == (4298.0, 450.0, 2480.0)

    for spec in presets_state:
        assert spec.room_id == "r_living"
        compiled = compile_millwork_unit(spec)
        w_all, d_all, h_all = spec.overall_mm

        prev_x1 = -w_all / 2.0
        for _, x0, x1 in compiled.module_spans_x_mm:
            assert -w_all / 2.0 < x0 < x1 < w_all / 2.0
            assert x0 >= prev_x1 - 1e-3
            prev_x1 = x1

        front_roles = {p.role for p in compiled.parts if p.layer_group == "fronts"}
        carcass_roles = {p.role for p in compiled.parts if p.layer_group == "carcass"}
        assert front_roles <= {"door_front", "flute_slat", "brass_rail"}
        assert {"carcass", "back_panel", "wrap_pilaster", "shelf", "toe_kick", "ledge", "hinge_hw", "power_box", "led_channel"} <= carcass_roles

        for part in compiled.parts:
            sx, sy, sz = part.size_mm
            cx, cy, cz = part.center_mm
            assert sx > 0.0 and sy > 0.0 and sz > 0.0
            assert cx - sx / 2.0 >= -w_all / 2.0 - 0.5
            assert cx + sx / 2.0 <= w_all / 2.0 + 0.5
            assert cy - sy / 2.0 >= -d_all / 2.0 - 0.5
            assert cy + sy / 2.0 <= d_all / 2.0 + 25.0
            assert cz - sz / 2.0 >= -0.5
            assert cz + sz / 2.0 <= h_all + 0.5


def test_zero_rectilinear_joinery_board_overlap() -> None:
    for spec in build_living_millwork_presets(PROJECT_01_STATE):
        compiled = compile_millwork_unit(spec)
        boards = [p for p in compiled.parts if p.include_in_cutlist and p.cyl_axis is None]
        assert len(boards) >= 15
        for i in range(len(boards)):
            for j in range(i + 1, len(boards)):
                vol = _aabb_overlap_mm3(boards[i].center_mm, boards[i].size_mm, boards[j].center_mm, boards[j].size_mm)
                assert vol < 1e-2, f"Overlap {vol:.2f} mm3 between {boards[i].code} and {boards[j].code} in {spec.unit_id}"


def test_clear_openings_mep_and_hardware_accuracy() -> None:
    presets = build_living_millwork_presets(PROJECT_01_STATE)

    c1 = compile_millwork_unit(presets[0])
    assert len([o for o in c1.clear_openings if o.zone == "lower"]) == 2
    assert len([o for o in c1.clear_openings if o.zone == "upper"]) == 11
    assert c1.hardware.soft_close_hinges == 4
    assert c1.hardware.shelf_pins == 20
    assert c1.hardware.led_drivers_24v == 1
    assert c1.hardware.led_strip_m > 4.0
    assert c1.hardware.board_18mm_m2 > 1.5
    assert c1.hardware.board_25mm_m2 > 1.5
    assert c1.hardware.back_9mm_m2 > 1.5
    assert c1.hardware.door_front_m2 > 0.35
    assert len(c1.mep_points) == 1
    assert c1.mep_points[0]["kind"] == "220V_LED_DRIVER"

    c3 = compile_millwork_unit(presets[2])
    pilasters = [p for p in c3.parts if p.role == "wrap_pilaster"]
    assert len(pilasters) == 4
    assert [p.size_mm[0] for p in pilasters] == [64.0, 64.0, 72.0, 72.0]
    assert any(p.role == "back_panel" and p.material == "pearl_mosaic" for p in c3.parts)
    assert len([p for p in c3.parts if p.role == "glass_shelf"]) == 3
    hero_doors = [p for p in c3.parts if p.module_id == "M2_HERO" and p.role == "door_front" and p.include_in_cutlist]
    assert [d.material for d in hero_doors] == ["walnut", "door", "door", "walnut"]
    assert c3.hardware.soft_close_hinges == 16
    assert c3.hardware.led_drivers_24v == 3
    assert c3.hardware.glass_shelf_m2 > 2.0
    assert len(c3.mep_points) == 3


def test_only_living_room_used_and_validation_errors(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError):
        build_living_millwork_presets(tmp_path / "missing_state.json")

    raw = json.loads(PROJECT_01_STATE.read_text(encoding="utf-8"))
    for item in raw["items"]:
        if item["id"] == "cab_living_south_w":
            item["room_id"] = "r_dining"
            item["size_mm"] = [1888.0, 600.0, 2480.0]
    custom_state = tmp_path / "state.json"
    custom_state.write_text(json.dumps(raw, ensure_ascii=False), encoding="utf-8")
    presets = build_living_millwork_presets(custom_state)
    assert presets[1].overall_mm == (1000.0, 290.0, 2480.0)

    bad_spec = MillworkUnitSpec(
        unit_id="bad_overflow",
        title="宽度超限测试",
        overall_mm=(1000.0, 450.0, 2400.0),
        modules=[
            CabinetModuleSpec(id="A", name="左", width_mm=600.0),
            CabinetModuleSpec(id="B", name="右", width_mm=600.0),
        ],
    )
    with pytest.raises(ValueError, match="exceed usable width"):
        compile_millwork_unit(bad_spec)


def test_export_cutlist_csv_utf8_sig_and_grain_sorting(tmp_path: Path) -> None:
    presets = build_living_millwork_presets(PROJECT_01_STATE)
    c3 = compile_millwork_unit(presets[2])
    divider = next(p for p in c3.parts if p.role == "divider")
    l_mm, w_mm, t_mm = cut_dimensions_mm(divider)
    assert t_mm == 18.0
    assert l_mm == round(divider.size_mm[2], 1)

    csv_path = tmp_path / "cutlist_03.csv"
    summary = export_cutlist_csv(c3, csv_path)
    raw_bytes = csv_path.read_bytes()
    assert raw_bytes.startswith(b"\xef\xbb\xbf")

    with csv_path.open("r", encoding="utf-8-sig", newline="") as fp:
        rows = list(csv.DictReader(fp))

    assert len(rows) == int(summary["cutlist_board_rows"]) + int(summary["hardware_rows"])
    hw_rows = [r for r in rows if r["角色类别"] == "HARDWARE"]
    board_rows = [r for r in rows if r["角色类别"] != "HARDWARE"]
    assert len(hw_rows) == 10
    assert len(board_rows) == sum(1 for p in c3.parts if p.include_in_cutlist)
    assert not any(r["角色类别"] in {"flute_slat", "hinge_hw", "led_channel", "power_box"} for r in board_rows)
