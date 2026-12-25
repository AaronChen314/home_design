"""Unit tests for 1:1 alpha overlay rendering and hd overlay CLI subcommand."""

from __future__ import annotations

import json
import shutil
from pathlib import Path

import ezdxf

from hd.cli import main as cli_main
from hd.dwg.overlay import render_alpha_overlay


def _build_overlay_fixture(tmp_path: Path) -> tuple[Path, Path, Path]:
    ox, oy = 5000.0, 3000.0
    doc = ezdxf.new("R2018")
    doc.units = ezdxf.units.MM
    for lname in ("Y原始墙体", "M门窗", "H活动家具"):
        doc.layers.add(lname)
    msp = doc.modelspace()

    # Outer 8000x6000 building with 200mm walls: CAD HATCH polygons for 4 walls
    wall_rects = [
        [(ox, oy), (ox + 8000, oy), (ox + 8000, oy + 200), (ox, oy + 200)],
        [(ox + 7800, oy + 200), (ox + 8000, oy + 200), (ox + 8000, oy + 5800), (ox + 7800, oy + 5800)],
        [(ox, oy + 5800), (ox + 8000, oy + 5800), (ox + 8000, oy + 6000), (ox, oy + 6000)],
        [(ox, oy + 200), (ox + 200, oy + 200), (ox + 200, oy + 5800), (ox, oy + 5800)],
    ]
    for rect in wall_rects:
        hatch = msp.add_hatch(color=256, dxfattribs={"layer": "Y原始墙体"})
        hatch.paths.add_polyline_path(rect, is_closed=True)
        msp.add_lwpolyline(rect, close=True, dxfattribs={"layer": "Y原始墙体"})

    msp.add_arc((ox + 500, oy + 200), radius=900, start_angle=0, end_angle=90, dxfattribs={"layer": "M门窗"})
    msp.add_lwpolyline([(ox + 200, oy + 2000), (ox + 1150, oy + 2000), (ox + 1150, oy + 4600), (ox + 200, oy + 4600)], close=True, dxfattribs={"layer": "H活动家具"})

    dxf_path = tmp_path / "inputs" / "raw.dxf"
    dxf_path.parent.mkdir(parents=True)
    doc.saveas(str(dxf_path))

    base_path = tmp_path / "base" / "base_shell.json"
    base_path.parent.mkdir(parents=True)
    base = {
        "schema_version": "1.0",
        "unit": "mm",
        "outer_boundary": [[0.0, 0.0], [8000.0, 0.0], [8000.0, 6000.0], [0.0, 6000.0]],
        "walls": [
            {"id": "w_s", "start": [100.0, 100.0], "end": [7900.0, 100.0], "thickness_mm": 200.0, "load_bearing": True},
            {"id": "w_e", "start": [7900.0, 100.0], "end": [7900.0, 5900.0], "thickness_mm": 200.0, "load_bearing": True},
            {"id": "w_n", "start": [7900.0, 5900.0], "end": [100.0, 5900.0], "thickness_mm": 200.0, "load_bearing": True},
            {"id": "w_w", "start": [100.0, 5900.0], "end": [100.0, 100.0], "thickness_mm": 200.0, "load_bearing": True},
        ],
        "openings": [
            {"id": "op_door", "kind": "door", "wall_id": "w_s", "offset_mm": 400.0, "width_mm": 900.0, "height_mm": 2100.0, "swing": "in_left"},
            {"id": "op_win", "kind": "window", "wall_id": "w_n", "offset_mm": 2000.0, "width_mm": 2400.0, "height_mm": 1500.0, "sill_mm": 600.0},
        ],
        "fixed_obstacles": [
            {"id": "obs_pipe", "kind": "pipe", "room_id": "r1", "center": [7625.0, 5625.0], "width_mm": 350.0, "depth_mm": 350.0}
        ],
        "rooms": [
            {"id": "r1", "name": "客厅", "polygon": [[200.0, 200.0], [7800.0, 200.0], [7800.0, 5800.0], [200.0, 5800.0]]}
        ],
    }
    base_path.write_text(json.dumps(base), encoding="utf-8")

    state_path = tmp_path / "variants" / "v1" / "state.json"
    state_path.parent.mkdir(parents=True)
    state = {
        "schema_version": "1.0",
        "variant_id": "v1",
        "base_shell_path": "../../base/base_shell.json",
        "items": [
            {
                "id": "sofa_01",
                "name": "主沙发",
                "category": "sofa",
                "room_id": "r1",
                "size_mm": [2600.0, 950.0, 820.0],
                "placement": {"mode": "against_wall", "wall_id": "w_w", "align": "center", "offset_mm": 300.0},
            },
            {
                "id": "elev_01",
                "name": "家用电梯井",
                "category": "other",
                "room_id": "r1",
                "size_mm": [1000.0, 1200.0, 2600.0],
                "placement": {"mode": "absolute", "position_mm": [5200.0, 3200.0, 0.0], "rot_deg": 90.0},
                "min_front_clearance_mm": 0.0,
            }
        ],
    }
    state_path.write_text(json.dumps(state), encoding="utf-8")
    return dxf_path, base_path, state_path


def test_overlay_base_and_cli_with_state(tmp_path: Path, capsys) -> None:
    dxf_path, base_path, state_path = _build_overlay_fixture(tmp_path)
    out_base = tmp_path / "base_overlay"
    res = render_alpha_overlay(dxf_path, "sheet_01", base_path, out_base)

    assert res["ok"] is True
    assert res["anchor_raw_mm"] == [5000.0, 3000.0]
    assert res["metrics"]["wall_hatch_recall"] >= 0.95
    assert res["metrics"]["shell_coverage_ratio"] >= 0.99
    assert Path(str(res["base_overlay_svg"])).exists()
    assert res["layout_overlay_svg"] is None
    for q in ("q1_nw", "q2_ne", "q3_sw", "q4_se"):
        assert (out_base / f"{q}.svg").exists()

    # Now invoke CLI with --state
    out_full = tmp_path / "full_overlay"
    rc = cli_main([
        "overlay", str(dxf_path), "--sheet", "sheet_01", "--base", str(base_path), "--state", str(state_path), "-o", str(out_full)
    ])
    assert rc == 0
    stdout = capsys.readouterr().out.strip()
    assert len(stdout.splitlines()) < 25
    cli_json = json.loads(stdout)
    assert cli_json["ok"] is True
    assert Path(cli_json["layout_overlay_svg"]).exists()
    assert cli_json["unmodeled_audit"] is not None
    assert Path(cli_json["unmodeled_audit"]["unmodeled_diff_svg"]).exists()
    assert cli_json["unmodeled_audit"]["unmodeled_stroke_count"] == 0

    # Add an explicit unmodeled curtain DXF line and confirm diff detects it inside 客厅
    doc = ezdxf.readfile(str(dxf_path))
    doc.layers.add("F-窗帘")
    doc.modelspace().add_line((5000.0 + 3000.0, 3000.0 + 5000.0), (5000.0 + 4800.0, 3000.0 + 5000.0), dxfattribs={"layer": "F-窗帘"})
    doc.saveas(str(dxf_path))
    res_unmod = render_alpha_overlay(dxf_path, "sheet_01", base_path, tmp_path / "unmod_overlay", state_path=state_path)
    assert res_unmod["unmodeled_audit"]["unmodeled_stroke_count"] == 1
    assert res_unmod["unmodeled_audit"]["unmodeled_by_room"].get("客厅") == 1
    assert "#A855F7" in Path(str(res_unmod["unmodeled_audit"]["unmodeled_diff_svg"])).read_text(encoding="utf-8")
    assert "主沙发" in Path(cli_json["layout_overlay_svg"]).read_text(encoding="utf-8")
    ovl_svg = Path(cli_json["layout_overlay_svg"]).read_text(encoding="utf-8")
    assert "#38BDF8" in ovl_svg
    assert 'fill="#F59E0B" fill-opacity="0.22"' in ovl_svg
    assert 'stroke="#FDE047" stroke-opacity="0.92"' in ovl_svg
    assert "<polyline points=" in ovl_svg  # symbol-level U-sofa interior lines in overlay

    if shutil.which("rsvg-convert"):
        assert Path(cli_json["base_overlay_png"]).exists()
        assert Path(cli_json["layout_overlay_png"]).exists()
        for q in ("q1_nw", "q2_ne", "q3_sw", "q4_se"):
            assert (out_full / f"{q}.png").exists()


def test_overlay_l_corner_windows_and_sliding_door_fused(tmp_path: Path) -> None:
    dxf_path, base_path, _ = _build_overlay_fixture(tmp_path)
    base = json.loads(base_path.read_text(encoding="utf-8"))
    base["openings"] = [
        {"id": "op_door", "kind": "door", "wall_id": "w_s", "offset_mm": 400.0, "width_mm": 900.0, "height_mm": 2100.0, "swing": "in_left"},
        # Connected L-corner windows meeting at (7900, 5900)
        {"id": "op_win_e", "kind": "window", "wall_id": "w_e", "offset_mm": 3800.0, "width_mm": 2000.0, "height_mm": 1500.0, "sill_mm": 600.0},
        {"id": "op_win_n", "kind": "window", "wall_id": "w_n", "offset_mm": 0.0, "width_mm": 2400.0, "height_mm": 1500.0, "sill_mm": 600.0},
        # Sliding door on w_w
        {"id": "op_slide", "kind": "sliding_door", "wall_id": "w_w", "offset_mm": 1500.0, "width_mm": 1600.0, "height_mm": 2100.0},
    ]
    base_path.write_text(json.dumps(base), encoding="utf-8")

    out_dir = tmp_path / "ovl_corner"
    res = render_alpha_overlay(dxf_path, "sheet_01", base_path, out_dir)
    svg_text = Path(str(res["base_overlay_svg"])).read_text(encoding="utf-8")

    # Expect exactly 2 magenta fused paths: 1 merged L-corner window + 1 sliding door
    magenta_paths = [ln for ln in svg_text.splitlines() if 'stroke="#E879F9"' in ln and ln.startswith("<path ")]
    assert len(magenta_paths) == 2
