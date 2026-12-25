"""Unit tests for 3D vertical solver, 3D validation rules, millwork elevations, and room_slice."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from hd.dwg.millwork_elevation_svg import render_millwork_elevations
from hd.spatial.room_slice import inspect_room_slice, patch_scene_item
from hd.spatial.solver import load_scene, room_target_soffit_mm, solve_scene
from hd.spatial.validator import run_solve_check, validate_scene


def _make_two_room_project(
    tmp_path: Path,
    items: list[dict[str, object]],
    *,
    obstacles: list[dict[str, object]] | None = None,
    openings: list[dict[str, object]] | None = None,
) -> Path:
    base_dir = tmp_path / "base"
    var_dir = tmp_path / "variants" / "v1"
    base_dir.mkdir(parents=True)
    var_dir.mkdir(parents=True)

    default_openings = [
        {
            "id": "win_bed_n",
            "kind": "window",
            "wall_id": "w_n",
            "offset_mm": 900.0,
            "width_mm": 1600.0,
            "height_mm": 1400.0,
            "sill_mm": 900.0,
        },
        {
            "id": "door_part",
            "kind": "door",
            "wall_id": "w_mid",
            "offset_mm": 300.0,
            "width_mm": 850.0,
            "height_mm": 2100.0,
            "swing": "in_left",
        },
    ]
    base = {
        "schema_version": "1.0",
        "unit": "mm",
        "ceiling_height_mm": 2800.0,
        "outer_boundary": [[0.0, 0.0], [8200.0, 0.0], [8200.0, 4200.0], [0.0, 4200.0]],
        "walls": [
            {"id": "w_s", "start": [100.0, 100.0], "end": [8100.0, 100.0], "thickness_mm": 200.0, "load_bearing": True, "room_ids": ["r_bed", "r_kit"]},
            {"id": "w_e", "start": [8100.0, 100.0], "end": [8100.0, 4100.0], "thickness_mm": 200.0, "load_bearing": True, "room_ids": ["r_kit"]},
            {"id": "w_n", "start": [8100.0, 4100.0], "end": [100.0, 4100.0], "thickness_mm": 200.0, "load_bearing": True, "room_ids": ["r_bed", "r_kit"]},
            {"id": "w_w", "start": [100.0, 4100.0], "end": [100.0, 100.0], "thickness_mm": 200.0, "load_bearing": True, "room_ids": ["r_bed"]},
            {"id": "w_mid", "start": [4500.0, 200.0], "end": [4500.0, 4000.0], "thickness_mm": 120.0, "load_bearing": False, "room_ids": ["r_bed", "r_kit"]},
        ],
        "openings": openings if openings is not None else default_openings,
        "fixed_obstacles": obstacles or [],
        "rooms": [
            {"id": "r_bed", "name": "主卧", "polygon": [[200.0, 200.0], [4440.0, 200.0], [4440.0, 4000.0], [200.0, 4000.0]]},
            {"id": "r_kit", "name": "厨房", "polygon": [[4560.0, 200.0], [8000.0, 200.0], [8000.0, 4000.0], [4560.0, 4000.0]]},
        ],
    }
    (base_dir / "base_shell.json").write_text(json.dumps(base), encoding="utf-8")

    state = {
        "schema_version": "1.0",
        "variant_id": "v1",
        "base_shell_path": "../../base/base_shell.json",
        "items": items,
    }
    state_path = var_dir / "state.json"
    state_path.write_text(json.dumps(state), encoding="utf-8")
    return state_path


def test_on_top_of_desk_and_bed_surfaces(tmp_path: Path) -> None:
    items = [
        {
            "id": "desk_1",
            "name": "书桌",
            "category": "desk",
            "room_id": "r_bed",
            "size_mm": [1400.0, 700.0, 750.0],
            "placement": {"mode": "against_wall", "wall_id": "w_w", "align": "center"},
        },
        {
            "id": "lamp_1",
            "name": "台灯",
            "category": "other",
            "room_id": "r_bed",
            "shape": "circle",
            "size_mm": [260.0, 260.0, 420.0],
            "placement": {"mode": "on_top_of", "target_item_id": "desk_1", "offset_mm": 400.0, "gap_mm": -100.0, "rot_deg": 15.0},
        },
        {
            "id": "bed_main",
            "name": "双人床",
            "category": "bed",
            "room_id": "r_bed",
            "size_mm": [1800.0, 2100.0, 1050.0],
            "placement": {"mode": "against_wall", "wall_id": "w_s", "align": "center"},
        },
        {
            "id": "duvet_main",
            "name": "羽绒被",
            "category": "other",
            "room_id": "r_bed",
            "size_mm": [1600.0, 1400.0, 120.0],
            "placement": {"mode": "on_top_of", "target_item_id": "bed_main", "gap_mm": 200.0},
        },
        {
            "id": "tatami_1",
            "name": "榻榻米",
            "category": "bed",
            "symbol": "tatami",
            "room_id": "r_kit",
            "size_mm": [1500.0, 2000.0, 420.0],
            "placement": {"mode": "against_wall", "wall_id": "w_e", "align": "center"},
        },
        {
            "id": "cushion_tatami",
            "name": "坐垫",
            "category": "other",
            "room_id": "r_kit",
            "size_mm": [450.0, 450.0, 60.0],
            "placement": {"mode": "on_top_of", "target_item_id": "tatami_1"},
        },
    ]
    solved = solve_scene(load_scene(_make_two_room_project(tmp_path, items)))
    by_id = {it.id: it.computed_transform for it in solved.items}

    # Desk against w_w (x=200 inner face, faces East 270 deg): center=(550, 2100)
    # Facing East: front=(+1, 0), right=(0, -1) => lamp x = 550 - 100 = 450, y = 2100 - 400 = 1700, z = 750
    assert by_id["lamp_1"].z_mm == pytest.approx(750.0)
    assert by_id["lamp_1"].x_mm == pytest.approx(450.0, abs=0.5)
    assert by_id["lamp_1"].y_mm == pytest.approx(1700.0, abs=0.5)
    assert by_id["lamp_1"].rot_deg == pytest.approx(285.0, abs=0.1)

    # Bed height=1050 => mattress top min(1050*0.56=588, 565.0) = 565.0
    assert by_id["duvet_main"].z_mm == pytest.approx(565.0)
    assert by_id["duvet_main"].y_mm == pytest.approx(by_id["bed_main"].y_mm + 200.0, abs=0.5)

    # Tatami bed uses full platform height 420.0
    assert by_id["cushion_tatami"].z_mm == pytest.approx(420.0)


def test_align_top_soffit_beam_cap_and_millwork_bay_autostretch(tmp_path: Path) -> None:
    obstacles = [
        {"id": "beam_bed", "kind": "beam", "room_id": "r_bed", "center": [2000.0, 3500.0], "width_mm": 3000.0, "depth_mm": 300.0, "soffit_z_mm": 2400.0}
    ]
    items = [
        {
            "id": "wardrobe_bed",
            "name": "主卧定制衣柜",
            "category": "wardrobe",
            "room_id": "r_bed",
            "size_mm": [2000.0, 600.0, 2100.0],
            "placement": {"mode": "against_wall", "wall_id": "w_w", "align": "center"},
            "lod200": {
                "door_count": 4,
                "toe_kick_mm": 100.0,
                "align_top": "soffit",
                "bays": [
                    {"kind": "drawers", "height_mm": 600.0},
                    {"kind": "open_niche", "height_mm": 400.0, "backlit": True},
                    {"kind": "upper_doors", "height_mm": None},
                    {"kind": "upper_doors", "height_mm": None},
                ],
            },
        },
        {
            "id": "tall_kit",
            "name": "厨房蒸烤高柜",
            "category": "cabinet",
            "room_id": "r_kit",
            "size_mm": [1200.0, 600.0, 2200.0],
            "placement": {"mode": "against_wall", "wall_id": "w_e", "align": "center"},
            "lod200": {
                "door_count": 2,
                "toe_kick_mm": 100.0,
                "align_top": "soffit",
                "bays": [
                    {"kind": "base_doors", "height_mm": 720.0},
                    {"kind": "appliance_slot", "height_mm": 600.0, "appliance": "steam_oven"},
                    {"kind": "upper_doors", "height_mm": None},
                ],
            },
        },
    ]
    scene = solve_scene(load_scene(_make_two_room_project(tmp_path, items, obstacles=obstacles)))
    by_id = {it.id: it for it in scene.items}

    # Bedroom default soffit is 2480, capped by beam_bed soffit_z_mm=2400
    assert room_target_soffit_mm("主卧", "r_bed", scene.base_shell) == pytest.approx(2400.0)
    assert by_id["wardrobe_bed"].size_mm[2] == pytest.approx(2400.0)
    # Remaining bay height = 2400 - 100 - (600 + 400) = 1300 across 2 stretch bays => 650 each
    bays_bed = by_id["wardrobe_bed"].lod200.bays
    assert bays_bed is not None
    assert [b.height_mm for b in bays_bed] == [600.0, 400.0, 650.0, 650.0]

    # Kitchen soffit = 2800 - 200 = 2600 => remaining = 2600 - 100 - 1320 = 1180
    assert by_id["tall_kit"].size_mm[2] == pytest.approx(2600.0)
    assert by_id["tall_kit"].lod200.bays[2].height_mm == pytest.approx(1180.0)


def test_vertical_3d_validation_rules(tmp_path: Path) -> None:
    # 1. Near-soffit gap (2480 - 2400 = 80mm warning), window block warning, and 3D elevated overlap error
    items = [
        {
            "id": "cab_dust_gap",
            "name": "积灰衣柜",
            "category": "wardrobe",
            "room_id": "r_bed",
            "size_mm": [1600.0, 600.0, 2400.0],
            "placement": {"mode": "against_wall", "wall_id": "w_w", "align": "center"},
        },
        {
            "id": "cab_low_base",
            "name": "矮地柜",
            "category": "cabinet",
            "room_id": "r_bed",
            "size_mm": [1200.0, 420.0, 850.0],
            "placement": {"mode": "against_wall", "wall_id": "w_s", "align": "end", "offset_mm": 300.0},
        },
        {
            "id": "wallcab_win_block",
            "name": "挡窗吊柜",
            "category": "cabinet",
            "room_id": "r_kit",
            "size_mm": [1200.0, 350.0, 900.0],
            # w_n goes from (8100,4100) to (100,4100); win_bed_n offset=900..2500 => X=[5600..7200]
            "placement": {"mode": "absolute", "position_mm": [6400.0, 3825.0, 1500.0], "rot_deg": 180.0},
        },
        {
            "id": "wallcab_overlap_b",
            "name": "重叠吊柜B",
            "category": "cabinet",
            "room_id": "r_kit",
            "size_mm": [900.0, 350.0, 700.0],
            "placement": {"mode": "absolute", "position_mm": [6600.0, 3825.0, 1650.0], "rot_deg": 180.0},
        },
    ]
    report = run_solve_check(_make_two_room_project(tmp_path, items))
    by_code = {iss.code: iss for iss in report.issues}

    assert "CABINET_NEAR_SOFFIT_GAP" in by_code
    gap_iss = by_code["CABINET_NEAR_SOFFIT_GAP"]
    assert gap_iss.severity == "warning"
    assert gap_iss.items == ["cab_dust_gap"]
    assert gap_iss.actual_mm == pytest.approx(80.0)
    assert any("soffit" in s for s in gap_iss.fix_suggestions)

    assert "WALL_CABINET_BLOCKS_WINDOW" in by_code
    win_iss = by_code["WALL_CABINET_BLOCKS_WINDOW"]
    assert win_iss.severity == "warning"
    assert "win_bed_n" in win_iss.items

    assert "VERTICAL_3D_OVERLAP" in by_code
    ov_iss = by_code["VERTICAL_3D_OVERLAP"]
    assert ov_iss.severity == "error"
    assert set(ov_iss.items) == {"wallcab_win_block", "wallcab_overlap_b"}


def test_wall_cabinet_blocks_door_and_overhangs_wall(tmp_path: Path) -> None:
    items = [
        {
            "id": "wallcab_door_blk",
            "name": "挡门吊柜",
            "category": "cabinet",
            "room_id": "r_kit",
            "size_mm": [900.0, 350.0, 800.0],
            # door_part on w_mid (x=4500, y=200..4000) spans y=[500..1350], z=[0..2100]
            "placement": {"mode": "absolute", "position_mm": [4735.0, 920.0, 1450.0], "rot_deg": 270.0},
        },
        {
            "id": "wallcab_overhang",
            "name": "悬空探出吊柜",
            "category": "cabinet",
            "room_id": "r_kit",
            "size_mm": [1100.0, 350.0, 800.0],
            # Back segment sits in free room air away from any solid backing wall
            "placement": {"mode": "absolute", "position_mm": [6200.0, 2200.0, 1550.0], "rot_deg": 0.0},
        },
    ]
    report = run_solve_check(_make_two_room_project(tmp_path, items))
    codes = {iss.code: iss for iss in report.issues}

    assert "WALL_CABINET_BLOCKS_DOOR" in codes
    door_iss = codes["WALL_CABINET_BLOCKS_DOOR"]
    assert door_iss.severity == "error"
    assert set(door_iss.items) == {"wallcab_door_blk", "door_part"}
    assert door_iss.actual_mm < -60.0

    assert "WALL_CABINET_OVERHANGS_WALL" in codes
    ovh_iss = codes["WALL_CABINET_OVERHANGS_WALL"]
    assert ovh_iss.severity == "error"
    assert "wallcab_overhang" in ovh_iss.items
    assert ovh_iss.actual_mm < -60.0


def test_millwork_elevation_svg_and_room_slice_patcher(tmp_path: Path) -> None:
    items = [
        {
            "id": "kit_tall_app",
            "name": "蒸烤一体高柜",
            "category": "cabinet",
            "room_id": "r_kit",
            "size_mm": [1200.0, 600.0, 2500.0],
            "placement": {"mode": "against_wall", "wall_id": "w_e", "align": "start", "offset_mm": 300.0},
            "lod200": {
                "door_count": 2,
                "toe_kick_mm": 100.0,
                "bays": [
                    {"kind": "drawers", "height_mm": 700.0},
                    {"kind": "appliance_slot", "height_mm": 600.0, "appliance": "steam_oven"},
                    {"kind": "open_niche", "height_mm": 420.0, "backlit": True},
                    {"kind": "upper_doors", "height_mm": 680.0},
                ],
            },
        },
        {
            "id": "kit_upper_shallow",
            "name": "烟机浅吊柜",
            "category": "cabinet",
            "symbol": "hood_wall_cab",
            "room_id": "r_kit",
            "size_mm": [1400.0, 350.0, 920.0],
            "placement": {"mode": "absolute", "position_mm": [7825.0, 2800.0, 1600.0], "rot_deg": 90.0},
            "lod200": {"door_count": 3, "toe_kick_mm": 0.0},
        },
    ]
    state_path = _make_two_room_project(tmp_path, items)
    scene = solve_scene(load_scene(state_path))

    out_dir = tmp_path / "elevations"
    res = render_millwork_elevations(scene, out_dir)
    assert res["ok"] is True
    assert res["room_count"] == 1
    assert res["elevation_wall_count"] >= 1
    kit_svg_path = out_dir / "r_kit_elevations.svg"
    comb_svg_path = out_dir / "all_millwork_elevations.svg"
    assert kit_svg_path.exists() and comb_svg_path.exists()

    svg_txt = kit_svg_path.read_text(encoding="utf-8")
    assert "±0.000" in svg_txt
    assert "SOFFIT +2600mm" in svg_txt
    assert "CEIL +2800mm" in svg_txt
    assert "STEAM" in svg_txt
    assert "HOOD" in svg_txt
    assert "D=350" in svg_txt
    assert "#E6E1DA" in svg_txt
    assert "1200×2500mm" in svg_txt
    assert "GAP 100mm" in svg_txt

    with pytest.raises(ValueError, match="no_such_room"):
        render_millwork_elevations(scene, out_dir, room_id="no_such_room")

    # Inspect room slice before patching: should report CABINET_NEAR_SOFFIT_GAP in r_kit
    slice_before = inspect_room_slice(state_path, "r_kit")
    assert slice_before["room_id"] == "r_kit"
    assert slice_before["soffit_z_mm"] == 2600.0
    assert any(iss["code"] == "CABINET_NEAR_SOFFIT_GAP" for iss in slice_before["room_issues"])

    with pytest.raises(ValueError, match="Available room IDs"):
        inspect_room_slice(state_path, "r_missing")

    # Patch kit_tall_app with align_top="soffit" => stretches height to 2600mm and clears gap warning
    patch_res = patch_scene_item(state_path, "kit_tall_app", {"lod200": {"align_top": "soffit"}})
    assert patch_res["ok"] is True
    assert patch_res["size_mm"][2] == pytest.approx(2600.0)
    assert not any(iss["code"] == "CABINET_NEAR_SOFFIT_GAP" for iss in patch_res["item_issues"])

    # Create a new item via patch_scene_item, and verify fail-loud on unknown item without category/room_id
    create_res = patch_scene_item(
        state_path,
        "bed_side_table",
        {
            "name": "新增边几",
            "category": "table",
            "room_id": "r_bed",
            "size_mm": [500.0, 500.0, 520.0],
            "placement": {"mode": "center"},
        },
    )
    assert create_res["ok"] is True
    assert create_res["computed_transform"] is not None

    with pytest.raises(ValueError, match="ghost_item"):
        patch_scene_item(state_path, "ghost_item", {"size_mm": [400.0, 400.0, 400.0]})

    # Single-column horizontal-drawer chest (斗柜) compiles to stacked Drawer_0..Drawer_4 fronts (not vertical doors)
    from hd.blender.sculta_items import compile_item_clay_parts
    from hd.schema import CabinetLOD200, MillworkBaySpec, PlacementSpec, SceneItem, Transform3D

    chest_item = SceneItem(
        id="ms_tallboy",
        name="主卧五斗柜",
        category="cabinet",
        room_id="r_bed",
        size_mm=(920.0, 450.0, 1080.0),
        placement=PlacementSpec(mode="absolute", position_mm=(600.0, 2000.0, 0.0), rot_deg=270.0),
        computed_transform=Transform3D(x_mm=600.0, y_mm=2000.0, z_mm=0.0, rot_deg=270.0),
        lod200=CabinetLOD200(door_count=1, toe_kick_mm=80.0, bays=[MillworkBaySpec(kind="drawers", door_count=1) for _ in range(5)]),
    )
    c_parts = compile_item_clay_parts(chest_item, "Room_r_bed")
    c_names = {p.display_name for p in c_parts}
    assert {"Drawer_0_ms_tallboy", "Drawer_4_ms_tallboy", "Drawer_Pull_0_ms_tallboy"}.issubset(c_names)
    assert not any(n.startswith("Door_") for n in c_names)


def test_project_01_v1_default_zero_errors() -> None:
    p01_state = Path(__file__).resolve().parent.parent / "projects" / "project_01" / "variants" / "v1_default" / "state.json"
    scene = solve_scene(load_scene(p01_state))
    issues = validate_scene(scene)
    errors = [iss for iss in issues if iss.severity == "error"]
    assert errors == [], f"Unexpected errors on project_01: {[e.model_dump() for e in errors]}"
