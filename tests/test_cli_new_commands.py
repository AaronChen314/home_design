"""End-to-end CLI tests for new designer & low-token agent subcommands."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from hd.cli import main
from hd.cli_parser import build_parser


def _make_sample_project(tmp_path: Path) -> Path:
    base_dir = tmp_path / "base"
    var_dir = tmp_path / "variants" / "v1"
    base_dir.mkdir(parents=True)
    var_dir.mkdir(parents=True)

    base_shell = {
        "schema_version": "1.0",
        "unit": "mm",
        "project_name": "cli_demo",
        "ceiling_height_mm": 2800.0,
        "outer_boundary": [[0, 0], [5000, 0], [5000, 4000], [0, 4000]],
        "walls": [
            {"id": "w_s", "start": [0, 0], "end": [5000, 0], "thickness_mm": 200, "load_bearing": True, "room_ids": ["r_kit"]},
            {"id": "w_e", "start": [5000, 0], "end": [5000, 4000], "thickness_mm": 200, "load_bearing": True, "room_ids": ["r_kit"]},
            {"id": "w_n", "start": [5000, 4000], "end": [0, 4000], "thickness_mm": 200, "load_bearing": True, "room_ids": ["r_kit"]},
            {"id": "w_w", "start": [0, 4000], "end": [0, 0], "thickness_mm": 200, "load_bearing": True, "room_ids": ["r_kit"]},
        ],
        "openings": [
            {"id": "win_n", "kind": "window", "wall_id": "w_n", "offset_mm": 1200, "width_mm": 1600, "height_mm": 1300, "sill_mm": 900},
            {"id": "door_s", "kind": "door", "wall_id": "w_s", "offset_mm": 600, "width_mm": 900, "height_mm": 2150, "sill_mm": 0, "swing": "in_left"},
        ],
        "fixed_obstacles": [],
        "rooms": [
            {"id": "r_kit", "name": "西厨餐厅", "polygon": [[100, 100], [4900, 100], [4900, 3900], [100, 3900]]},
        ],
    }
    (base_dir / "base_shell.json").write_text(json.dumps(base_shell), encoding="utf-8")

    state = {
        "schema_version": "1.0",
        "variant_id": "v1",
        "base_shell_path": "../../base/base_shell.json",
        "style": {"palette_name": "old_money_emerald"},
        "items": [
            {
                "id": "cab_pantry",
                "name": "西厨水吧高柜",
                "category": "cabinet",
                "room_id": "r_kit",
                "size_mm": [1600, 600, 2200],
                "placement": {"mode": "against_wall", "wall_id": "w_w", "align": "center"},
                "lod200": {
                    "door_count": 3,
                    "align_top": "soffit",
                    "bays": [
                        {"kind": "base_doors", "height_mm": 850},
                        {"kind": "open_niche", "height_mm": 580, "backlit": True, "stone_backsplash": True},
                        {"kind": "upper_doors", "depth_mm": 350},
                    ],
                },
            }
        ],
    }
    state_path = var_dir / "state.json"
    state_path.write_text(json.dumps(state), encoding="utf-8")
    return state_path


def _run_cli_json(capsys: pytest.CaptureFixture[str], argv: list[str]) -> dict[str, object]:
    rc = main(argv)
    captured = capsys.readouterr().out.strip()
    lines = captured.splitlines()
    assert len(lines) < 25, f"CLI output exceeded 25 lines ({len(lines)}): {captured}"
    data = json.loads(captured)
    assert rc == (0 if data.get("ok") else 1)
    return data


def test_new_cli_subcommands_end_to_end(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    state_path = _make_sample_project(tmp_path)

    # 1. hd palettes
    pal = _run_cli_json(capsys, ["palettes", "--project", str(tmp_path)])
    assert pal["ok"] is True
    assert "french_cream" in pal["palettes"]  # type: ignore[operator]

    # 2. hd room-view (auto-solves align_top="soffit" -> 2600mm for kitchen!)
    rv = _run_cli_json(capsys, ["room-view", str(state_path), "--room", "r_kit"])
    assert rv["ok"] is True
    assert rv["soffit_z_mm"] == 2600.0

    # 3. hd item-patch (insert lamp on_top_of a new sideboard or patch cabinet)
    patched = _run_cli_json(
        capsys,
        [
            "item-patch",
            str(state_path),
            "--id",
            "tbl_island",
            "--set",
            json.dumps({
                "name": "中岛餐桌",
                "category": "table",
                "room_id": "r_kit",
                "size_mm": [1400, 800, 760],
                "placement": {"mode": "center"},
            }),
        ],
    )
    assert patched["ok"] is True

    top_item = _run_cli_json(
        capsys,
        [
            "item-patch",
            str(state_path),
            "--id",
            "lamp_island",
            "--set",
            json.dumps({
                "name": "中岛台灯",
                "category": "other",
                "room_id": "r_kit",
                "size_mm": [200, 200, 320],
                "placement": {"mode": "on_top_of", "target_item_id": "tbl_island"},
            }),
        ],
    )
    assert top_item["ok"] is True
    assert top_item["computed_transform"]["z_mm"] == 760.0  # type: ignore[index]

    # 4. hd millwork-elevations
    elev_dir = tmp_path / "elevations"
    me = _run_cli_json(capsys, ["millwork-elevations", str(state_path), "-o", str(elev_dir)])
    assert me["ok"] is True
    assert me["elevation_wall_count"] == 1
    assert (elev_dir / "all_millwork_elevations.svg").is_file()

    # 5. hd render-suite --script-only (single-angle & multi-angle --camera-style / --angles-per-room)
    rs_dir = tmp_path / "suite_out"
    rs = _run_cli_json(capsys, ["render-suite", str(state_path), "-o", str(rs_dir), "--stage", "both", "--script-only"])
    assert rs["ok"] is True
    assert rs["portal_count"] == 1
    assert (rs_dir / "suite_gallery.html").is_file()

    rs_multi_dir = tmp_path / "suite_multi_cli"
    rs_m = _run_cli_json(
        capsys,
        ["render-suite", str(state_path), "-o", str(rs_multi_dir), "--stage", "pbr", "--camera-style", "diagonal", "--angles-per-room", "2", "--script-only"],
    )
    assert rs_m["ok"] is True
    assert rs_m["camera_style"] == "diagonal"
    assert rs_m["angles_per_room"] == 2
    assert rs_m["view_count"] == 3  # birdseye + 2x r_kit

    # 6. hd asset-library list/register/use
    fake_asset = tmp_path / "assets" / "om_test_lamp"
    fake_asset.mkdir(parents=True)
    (fake_asset / "om_test_lamp_norm.glb").write_bytes(b"glTFMock")
    (fake_asset / "om_test_lamp_preview.png").write_bytes(b"PNGMock")
    (fake_asset / "meta.json").write_text(
        json.dumps({"asset_id": "om_test_lamp", "target_size_mm": [200.0, 200.0, 320.0]}),
        encoding="utf-8",
    )
    lib_dir = tmp_path / "lib"
    reg = _run_cli_json(
        capsys,
        ["asset-library", "register", "--asset-dir", str(fake_asset), "--category", "lamp", "--tags", "brass,table", "--lib", str(lib_dir)],
    )
    assert reg["ok"] is True
    listed = _run_cli_json(capsys, ["asset-library", "list", "--query", "brass", "--lib", str(lib_dir)])
    assert listed["count"] == 1
    dst_assets = tmp_path / "proj2_assets"
    used = _run_cli_json(capsys, ["asset-library", "use", "--id", "om_test_lamp", "-o", str(dst_assets), "--lib", str(lib_dir)])
    assert used["ok"] is True
    assert used["fast_copied"] is True
    assert (dst_assets / "om_test_lamp" / "om_test_lamp_norm.glb").is_file()

    # 7. hd quote (Shanghai 3-tier quotation) & hd export --format quote
    exp_help = build_parser()._subparsers._group_actions[0].choices["export"].format_help()  # type: ignore[union-attr]
    assert "Comma-separated: dwg,skp,bom,quote or all" in exp_help
    qt_dir = tmp_path / "quote_out"
    qt = _run_cli_json(capsys, ["quote", str(state_path), "-o", str(qt_dir), "--tier", "premium"])
    assert qt["ok"] is True
    assert qt["city"] == "上海"
    assert float(qt["grand_total"]) > 0  # type: ignore[arg-type]
    assert (qt_dir / "上海硬装主材定制报价工作台.html").is_file()

    exp_qt = _run_cli_json(capsys, ["export", str(state_path), "--format", "quote", "-o", str(tmp_path / "exp_qt")])
    assert exp_qt["ok"] is True and "quote" in exp_qt and "dwg" not in exp_qt


    # 7. hd millwork-studio --script-only (standalone decoupled cabinet studio, default human-verifiable gate)
    mw_dir = tmp_path / "mw_studio"
    mw = _run_cli_json(capsys, ["millwork-studio", "-o", str(mw_dir), "--unit", "01_", "--script-only"])
    assert mw["ok"] is True
    assert mw["unit_count"] == 1
    assert (mw_dir / "客厅木作独立深化工作台.html").is_file()

    # 8. hd render-suite --stage cutaway --script-only & hd bundle + --verify-only
    cut_dir = tmp_path / "cut_out"
    cut = _run_cli_json(capsys, ["render-suite", str(state_path), "-o", str(cut_dir), "--stage", "cutaway", "--script-only"])
    assert cut["ok"] is True
    assert cut["view_count"] >= 3

    bun_dir = tmp_path / "bundle_out"
    bun = _run_cli_json(capsys, ["bundle", str(state_path), "-o", str(bun_dir)])
    assert bun["ok"] is True
    ver = _run_cli_json(capsys, ["bundle", "--verify-only", str(bun_dir)])
    assert ver["ok"] is True
    assert ver["broken_links"] == []


def test_init_copies_bundled_skills_scripts_and_agents_md(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    proj = tmp_path / "fresh_ws"
    res = _run_cli_json(capsys, ["init", str(proj)])
    assert res["ok"] is True
    assert set(["skills", "scripts", "AGENTS.md"]).issubset(set(res["bundled_copied"]))  # type: ignore[arg-type]
    assert (proj / "skills" / "homedesign-master" / "SKILL.md").is_file()
    assert (proj / "scripts" / "arch_guard.py").is_file()
    assert (proj / "AGENTS.md").is_file()
