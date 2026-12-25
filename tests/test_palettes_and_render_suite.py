"""Unit tests for declarative style palettes, MillworkBaySpec 3D builder, and render-suite."""

from __future__ import annotations

import ast
import json
import math
import sys
from pathlib import Path

import pytest
from shapely.geometry import Point, Polygon

from hd.assets.normalizer import find_blender_binary
from hd.blender.build_floor import build_floor_via_blender
from hd.blender.palettes import BUILTIN_PALETTES, list_palettes, resolve_palette_spec
from hd.blender.render_suite import run_render_suite
from hd.schema import StyleSpec

REPO_ROOT = Path(__file__).resolve().parent.parent
BLENDER_SRC = REPO_ROOT / "src" / "hd" / "blender"


def test_pure_blender_modules_import_only_stdlib_and_bpy() -> None:
    stdlib_names = set(sys.stdlib_module_names) | {"__future__"}
    bpy_builtins = {"bpy", "bmesh", "mathutils"}
    sibling_bpy = {p.stem for p in BLENDER_SRC.glob("bpy_*.py")}
    allowed = stdlib_names | bpy_builtins | sibling_bpy
    forbidden_roots = {"hd", "pydantic", "shapely", "ezdxf"}

    for fname in ("bpy_bays.py", "bpy_suite_render.py", "bpy_pbr.py", "bpy_items.py"):
        fpath = BLENDER_SRC / fname
        tree = ast.parse(fpath.read_text(encoding="utf-8"), filename=str(fpath))
        imported: set[str] = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    imported.add(alias.name.split(".")[0])
            elif isinstance(node, ast.ImportFrom) and node.module:
                imported.add(node.module.split(".")[0])
        assert imported.isdisjoint(forbidden_roots), f"Forbidden .venv import in {fname}: {imported & forbidden_roots}"
        assert imported.issubset(allowed), f"Unexpected import in {fname}: {imported - allowed}"


def test_builtin_and_custom_style_palettes(tmp_path: Path) -> None:
    names = list_palettes()
    assert names == ["neutral_studio", "old_money_emerald", "french_cream", "minimal_microcement", "oriental_quiet_luxury"]
    assert set(BUILTIN_PALETTES) == set(names)

    # Neutral baseline has zero old-money parquet / smoked-walnut / emerald / boucle bindings
    for n_alias in ("neutral_studio", "neutral", "default", "clean_neutral"):
        ns = resolve_palette_spec(StyleSpec(palette_name=n_alias))
        assert ns["name"] == "neutral_studio"
        assert ns["overrides"]["oak_floor"]["tex_stem"] == ""  # type: ignore[index]
        assert ns["overrides"]["walnut"]["tex_stem"] == ""  # type: ignore[index]
        assert ns["overrides"]["jade_marble"]["tex_stem"] == "warm_calacatta"  # type: ignore[index]
        assert ns["overrides"]["sofa"]["tex_stem"] == "linen_voile"  # type: ignore[index]

    # Legacy aliases map cleanly to old_money_emerald for 100% backward compatibility
    for alias in ("old_money_emerald", "old_money", "old_money_quiet_luxury", "midcentury_walnut"):
        spec = resolve_palette_spec(StyleSpec(palette_name=alias))
        assert spec["name"] == "old_money_emerald"
        ovr = spec["overrides"]  # type: ignore[index]
        assert ovr["wall"]["hex"] == "#EAE2D5"  # type: ignore[index]
        assert ovr["door"]["hex"] == "#DDD0BC"  # type: ignore[index]
        assert ovr["brass"]["hex"] == "#C29B5C"  # type: ignore[index]
        assert ovr["jade_marble"]["tex_stem"] == "cold_emerald_marble"  # type: ignore[index]

    fc = resolve_palette_spec(StyleSpec(palette_name="french_cream"))
    assert fc["overrides"]["wall"]["hex"] == "#F5EFE6"  # type: ignore[index]
    assert fc["overrides"]["walnut"]["hex"] == "#8C6747"  # type: ignore[index]
    assert fc["overrides"]["walnut"]["tex_stem"] == ""  # type: ignore[index]
    assert fc["overrides"]["jade_marble"]["tex_stem"] == "warm_calacatta"  # type: ignore[index]
    assert fc["overrides"]["brass"]["hex"] == "#D1B178"  # type: ignore[index]

    mm = resolve_palette_spec(StyleSpec(palette_name="minimal_microcement"))
    assert mm["overrides"]["wall"]["hex"] == "#DFDCD6"  # type: ignore[index]
    assert mm["overrides"]["oak_floor"]["tex_stem"] == "limewash_plaster"  # type: ignore[index]
    assert mm["overrides"]["walnut"]["tex_stem"] == ""  # type: ignore[index]
    assert mm["overrides"]["sofa"]["tex_stem"] == "linen_voile"  # type: ignore[index]
    assert mm["overrides"]["brass"]["hex"] == "#332E2B"  # type: ignore[index]

    oq = resolve_palette_spec(StyleSpec(palette_name="oriental_quiet_luxury", color_temp_k=3000))
    assert oq["overrides"]["wall"]["hex"] == "#EDE6DA"  # type: ignore[index]
    assert oq["overrides"]["oak_floor"]["hex"] == "#AD8762"  # type: ignore[index]
    assert oq["overrides"]["oak_floor"]["tex_stem"] == ""  # type: ignore[index]
    assert oq["overrides"]["jade_marble"]["tex_stem"] == "roman_travertine"  # type: ignore[index]
    assert oq["overrides"]["sofa"]["tex_stem"] == "linen_voile"  # type: ignore[index]
    assert oq["overrides"]["brass"]["hex"] == "#A8844C"  # type: ignore[index]
    assert oq["color_temp_k"] == 3000

    # Explicit wall_color override when changed from default #F5F2EB
    wc_ovr = resolve_palette_spec(StyleSpec(palette_name="french_cream", wall_color="#E2EAE5"))
    assert wc_ovr["overrides"]["wall"]["hex"] == "#E2EAE5"  # type: ignore[index]

    # Custom JSON palette supporting 7-channel semantic `channels` + fine-grained `overrides`
    pdir = tmp_path / "assets" / "palettes"
    pdir.mkdir(parents=True)
    (pdir / "nordic_birch.json").write_text(
        json.dumps({
            "extends": "french_cream",
            "label": "Nordic Birch Studio",
            "channels": {
                "ceiling": {"hex": "#FAF9F5", "rough": 0.88},
                "wood": {"hex": "#C8A97E", "rough": 0.35, "tex_stem": ""},
            },
            "overrides": {"wall": {"hex": "#F7F6F2"}},
        }),
        encoding="utf-8",
    )
    state_fp = tmp_path / "variants" / "v1" / "state.json"
    state_fp.parent.mkdir(parents=True)
    state_fp.write_text("{}", encoding="utf-8")

    assert "nordic_birch" in list_palettes(tmp_path)
    custom = resolve_palette_spec(StyleSpec(palette_name="nordic_birch"), state_fp)
    assert custom["name"] == "nordic_birch"
    assert custom["overrides"]["wall"]["hex"] == "#F7F6F2"  # type: ignore[index]
    assert custom["overrides"]["ceiling"]["hex"] == "#FAF9F5"  # type: ignore[index]
    assert custom["overrides"]["walnut"]["hex"] == "#C8A97E"  # type: ignore[index]
    assert custom["overrides"]["door"]["hex"] == "#C8A97E"  # type: ignore[index]
    assert custom["overrides"]["brass"]["hex"] == "#D1B178"  # type: ignore[index]

    with pytest.raises(ValueError, match="available palettes"):
        resolve_palette_spec(StyleSpec(palette_name="nonexistent_cyberpunk"), state_fp)


def test_bpy_bays_stepback_and_all_compartment_kinds() -> None:
    sys.path.insert(0, str(BLENDER_SRC))
    from bpy_bays import build_stacked_bays_cabinet_3d  # type: ignore[import-not-found]
    from bpy_millwork import _bevel_door  # type: ignore[import-not-found]

    calls: list[tuple[str, float, float, float, float, float, float, str]] = []
    sub_calls: list[tuple[str, str]] = []

    def mock_part(tag: str, lx: float, ly: float, lz: float, sx: float, sy: float, sz: float, mk: str, da: float = 0.0):
        calls.append((tag, lx, ly, lz, sx, sy, sz, mk))
        return tag

    def mock_cyl(tag: str, lx: float, ly: float, lz: float, r: float, dep: float, mk: str):
        calls.append((tag, lx, ly, lz, r * 2, r * 2, dep, mk))
        return tag

    def mock_sub(tag: str, aid: str, lx: float, ly: float, lz_bot: float, sw: float, sd: float, sh: float, da: float = 0.0, mk_ovr=None, *, keep_xy: bool = True) -> bool:
        sub_calls.append((tag, aid))
        return False  # Exercise procedural fallbacks too!

    # Empty / absent bays MUST return False immediately for 100% project_01 compatibility
    assert build_stacked_bays_cabinet_3d(mock_part, mock_cyl, mock_sub, _bevel_door, {"lod200": {}}, 1.2, 0.6, 2.4) is False
    assert len(calls) == 0

    tall_item: dict[str, object] = {
        "id": "west_bar",
        "name": "西厨餐边柜",
        "category": "cabinet",
        "room_id": "r_din",
        "computed_transform": {"x_mm": 1200.0, "y_mm": 400.0, "z_mm": 0.0, "rot_deg": 0.0},
        "lod200": {
            "toe_kick_mm": 100.0,
            "door_count": 2,
            "bays": [
                {"kind": "base_doors", "height_mm": 760.0, "depth_mm": 600.0, "door_count": 2},
                {"kind": "open_niche", "height_mm": 540.0, "depth_mm": 600.0, "appliance": "coffee", "backlit": True, "stone_backsplash": True},
                {"kind": "upper_doors", "height_mm": 1000.0, "depth_mm": 350.0, "door_count": 3, "backlit": True},
            ],
        },
    }
    assert build_stacked_bays_cabinet_3d(mock_part, mock_cyl, mock_sub, _bevel_door, tall_item, 1.2, 0.6, 2.4) is True
    by_tag = {c[0]: c for c in calls}
    assert "BayToe" in by_tag
    assert "BayCnt_0" in by_tag and by_tag["BayCnt_0"][7] == "jade_marble"
    assert by_tag["BayNicheBack_1"][7] == "jade_lit"
    assert "BayNicheLED_1" in by_tag and by_tag["BayNicheLED_1"][7] == "led_warm"
    assert ("BayCoffee_1", "om_coffee_maker") in sub_calls
    # 350mm upper cabinet stepped back on 600mm base -> ly_off = -0.30 + 0.175 = -0.125 (carcass at ly_off - 0.008)
    assert math.isclose(by_tag["BayBox_2"][2], -0.125 - 0.008, abs_tol=1e-4)

    # Also test drawers, appliance_slot, and mirror_cabinet
    calls.clear()
    aux_item: dict[str, object] = {
        "id": "tower_mir",
        "category": "cabinet",
        "room_id": "r_bath",
        "computed_transform": {"x_mm": 800.0, "y_mm": 300.0, "z_mm": 0.0, "rot_deg": 0.0},
        "lod200": {
            "toe_kick_mm": 80.0,
            "bays": [
                {"kind": "drawers", "height_mm": 660.0, "depth_mm": 550.0},
                {"kind": "appliance_slot", "height_mm": 580.0, "depth_mm": 550.0, "appliance": "steam_oven"},
                {"kind": "mirror_cabinet", "height_mm": 880.0, "depth_mm": 180.0, "door_count": 2},
            ],
        },
    }
    assert build_stacked_bays_cabinet_3d(mock_part, mock_cyl, mock_sub, _bevel_door, aux_item, 0.9, 0.55, 2.2) is True
    tags = {c[0] for c in calls}
    mats_used = {c[0]: c[7] for c in calls}
    assert "BayDrw_0_0" in tags and "BayDrwPull_0_0" in tags
    assert "BayAppGlass_1" in tags and mats_used["BayAppGlass_1"] == "glass"
    assert mats_used["BayMirGlass_2_0"] == "mirror"
    for side in ("T", "B", "L", "R"):
        assert mats_used[f"BayMirHalo{side}_2"] == "led_warm"


def _make_sample_project(tmp_path: Path) -> Path:
    base_dir = tmp_path / "base"
    var_dir = tmp_path / "variants" / "v1"
    hdri_dir = tmp_path / "assets" / "hdri"
    base_dir.mkdir(parents=True)
    var_dir.mkdir(parents=True)
    hdri_dir.mkdir(parents=True)
    (hdri_dir / "studio_daylight.hdr").write_bytes(b"HDR_STUB")

    base = {
        "schema_version": "1.0",
        "unit": "mm",
        "outer_boundary": [[0.0, 0.0], [6400.0, 0.0], [6400.0, 4600.0], [0.0, 4600.0]],
        "walls": [
            {"id": "w_s", "start": [100.0, 100.0], "end": [6300.0, 100.0], "thickness_mm": 200.0, "load_bearing": True},
            {"id": "w_e", "start": [6300.0, 100.0], "end": [6300.0, 4500.0], "thickness_mm": 200.0, "load_bearing": True},
            {"id": "w_n", "start": [6300.0, 4500.0], "end": [100.0, 4500.0], "thickness_mm": 200.0, "load_bearing": True},
            {"id": "w_w", "start": [100.0, 4500.0], "end": [100.0, 100.0], "thickness_mm": 200.0, "load_bearing": True},
            {"id": "w_mid", "start": [3800.0, 100.0], "end": [3800.0, 4500.0], "thickness_mm": 150.0, "load_bearing": False},
        ],
        "openings": [
            {"id": "win_n", "kind": "window", "wall_id": "w_n", "offset_mm": 2800.0, "width_mm": 2000.0, "height_mm": 1500.0, "sill_mm": 600.0},
            {"id": "sd_s", "kind": "sliding_door", "wall_id": "w_s", "offset_mm": 900.0, "width_mm": 1800.0, "height_mm": 2200.0, "sill_mm": 0.0},
            {"id": "dr_mid", "kind": "door", "wall_id": "w_mid", "offset_mm": 1600.0, "width_mm": 850.0, "height_mm": 2100.0, "sill_mm": 0.0},
        ],
        "rooms": [
            {"id": "r_living", "name": "客厅", "polygon": [[200.0, 200.0], [3725.0, 200.0], [3725.0, 4400.0], [200.0, 4400.0]]},
            {"id": "r_bed", "name": "主卧", "polygon": [[3875.0, 200.0], [6200.0, 200.0], [6200.0, 4400.0], [3875.0, 4400.0]]},
        ],
    }
    (base_dir / "base_shell.json").write_text(json.dumps(base), encoding="utf-8")

    state = {
        "schema_version": "1.0",
        "variant_id": "v1_french",
        "base_shell_path": "../../base/base_shell.json",
        "style": {"palette_name": "french_cream", "color_temp_k": 3300},
        "items": [
            {
                "id": "sideboard_bays",
                "name": "法式餐边柜",
                "category": "cabinet",
                "room_id": "r_living",
                "size_mm": [1600.0, 600.0, 2400.0],
                "placement": {"mode": "against_wall", "wall_id": "w_w", "align": "center"},
                "lod200": {
                    "toe_kick_mm": 100.0,
                    "door_count": 3,
                    "bays": [
                        {"kind": "base_doors", "height_mm": 760.0, "depth_mm": 600.0},
                        {"kind": "open_niche", "height_mm": 540.0, "depth_mm": 600.0, "appliance": "coffee", "backlit": True, "stone_backsplash": True},
                        {"kind": "upper_doors", "depth_mm": 350.0, "backlit": True},
                    ],
                },
            },
            {
                "id": "bed_01",
                "name": "双人床",
                "category": "bed",
                "room_id": "r_bed",
                "size_mm": [1800.0, 2000.0, 1100.0],
                "placement": {"mode": "against_wall", "wall_id": "w_e", "align": "center"},
            },
        ],
    }
    state_path = var_dir / "state.json"
    state_path.write_text(json.dumps(state), encoding="utf-8")
    return state_path


def test_render_suite_portals_views_gallery_and_headless_build(tmp_path: Path) -> None:
    state_path = _make_sample_project(tmp_path)
    out_dir = tmp_path / "suite_out"

    with pytest.raises(ValueError, match="Invalid render-suite stage"):
        run_render_suite(state_path, out_dir, stage="wireframe", script_only=True)

    res = run_render_suite(state_path, out_dir, stage="both", samples=24, write_gallery=True, script_only=True)
    assert res["ok"] is True
    assert res["palette_name"] == "french_cream"
    assert res["view_count"] == 3  # birdseye + r_living + r_bed
    assert res["portal_count"] == 2  # win_n + sd_s

    job_path = Path(str(res["job_json"]))
    job = json.loads(job_path.read_text(encoding="utf-8"))
    assert str(job["hdri_path"]).endswith("studio_daylight.hdr")
    assert [v["view"] for v in job["views"]] == ["birdseye", "r_living", "r_bed"]
    assert job["views"][0]["hide_room_ceilings"] is True
    assert job["views"][1]["hide_room_ceilings"] is False
    assert "clay" in job["views"][0]["outputs"] and "pbr" in job["views"][0]["outputs"]

    # Verify exterior window portals sit >= 600mm (650mm) OUTSIDE window centerlines & OUTSIDE rooms
    outer_poly = Polygon([[0.0, 0.0], [6400.0, 0.0], [6400.0, 4600.0], [0.0, 4600.0]])
    for wp in job["window_portals"]:
        wc = wp["wall_center_mm"]
        pc = wp["center_mm"]
        dist_mm = math.hypot(pc[0] - wc[0], pc[1] - wc[1])
        assert dist_mm >= 600.0 and math.isclose(dist_mm, 650.0, abs_tol=0.5)
        assert not outer_poly.contains(Point(pc[0], pc[1])), f"Portal {wp['opening_id']} clipped interior!"
        assert wp["is_exterior"] is True

    # Verify self-contained HTML gallery
    gal_path = Path(str(res["gallery_html"]))
    assert gal_path.is_file()
    gal_html = gal_path.read_text(encoding="utf-8")
    assert "french_cream" in gal_html
    assert "clay_00_birdseye.png" in gal_html
    assert "pbr_01_r_living.png" in gal_html

    # Verify resolved JSON embeds palette_spec & headless Blender build succeeds when installed
    resolved_doc = json.loads((out_dir / "scene.resolved.json").read_text(encoding="utf-8"))
    assert resolved_doc["palette_spec"]["name"] == "french_cream"

    if find_blender_binary() is not None:
        import subprocess

        blend_out = tmp_path / "headless_bays.blend"
        b_res = build_floor_via_blender(state_path, blend_out, script_only=False)
        assert b_res["ok"] is True and b_res["blender_executed"] is True
        assert blend_out.is_file() and blend_out.stat().st_size > 10_000

        # Smoke-test real headless Blender execution of bpy_suite_render.py (both clay & pbr stages!)
        smoke_job = dict(job)
        smoke_job["hdri_path"] = None
        smoke_job["samples"] = 4
        smoke_job["resolution"] = [160, 90]
        smoke_job["views"] = [job["views"][0]]
        smoke_job_fp = tmp_path / "smoke_suite_job.json"
        smoke_job_fp.write_text(json.dumps(smoke_job), encoding="utf-8")
        proc = subprocess.run(
            [find_blender_binary(), "-b", "--python-exit-code", "1", str(blend_out), "-P", str(BLENDER_SRC / "bpy_suite_render.py"), "--", str(smoke_job_fp)],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
        assert proc.returncode == 0, f"bpy_suite_render failed:\n{proc.stdout}\n{proc.stderr}"
        assert Path(job["views"][0]["outputs"]["clay"]).is_file()
        assert Path(job["views"][0]["outputs"]["pbr"]).is_file()


def test_multi_angle_camera_styles_and_suite_angles_per_room(tmp_path: Path) -> None:
    from hd.blender.auto_render import compute_camera_pose, compute_room_camera_poses
    from hd.spatial.solver import load_scene, solve_scene

    state_path = _make_sample_project(tmp_path)
    scene = solve_scene(load_scene(state_path))

    p_diag = compute_camera_pose(scene, "r_living", angle="diagonal")
    p_rev = compute_camera_pose(scene, "r_living", angle="reverse")
    p_int = compute_camera_pose(scene, "r_living", angle="intimate")
    assert p_diag["camera_style"] == "diagonal" and 28.0 <= float(p_diag["focal_mm"]) <= 32.0
    assert p_rev["camera_style"] == "reverse"
    assert p_int["camera_style"] == "intimate" and 35.0 <= float(p_int["focal_mm"]) <= 42.0
    assert float(p_int["clip_start"]) == pytest.approx(0.12)

    two_poses = compute_room_camera_poses(scene, "r_living", count=2, style="diagonal")
    assert len(two_poses) == 2
    assert [p["camera_style"] for p in two_poses] == ["diagonal", "reverse"]
    az_diff = abs((float(two_poses[0]["azimuth_deg"]) - float(two_poses[1]["azimuth_deg"]) + 180.0) % 360.0 - 180.0)
    assert az_diff >= 55.0

    multi_dir = tmp_path / "suite_multi_2x"
    m_res = run_render_suite(
        state_path,
        multi_dir,
        stage="pbr",
        samples=16,
        camera_style="diagonal",
        angles_per_room=2,
        write_gallery=True,
        script_only=True,
    )
    assert m_res["ok"] is True
    assert m_res["camera_style"] == "diagonal"
    assert m_res["angles_per_room"] == 2
    assert m_res["view_count"] == 5  # birdseye + 2*(r_living, r_bed)
    gal_txt = Path(str(m_res["gallery_html"])).read_text(encoding="utf-8")
    assert "V1 · DIAGONAL" in gal_txt
    assert "V2 · REVERSE" in gal_txt
    assert "pbr_01_r_living_v2.png" in gal_txt


def test_presentation_camera_style_frontal_and_macro_dof(tmp_path: Path) -> None:
    state_path = _make_sample_project(tmp_path)
    out_dir = tmp_path / "suite_presentation"
    res = run_render_suite(
        state_path,
        out_dir,
        stage="pbr",
        samples=32,
        camera_style="presentation",
        angles_per_room=2,
        write_gallery=True,
        script_only=True,
    )
    assert res["ok"] is True
    assert res["camera_style"] == "presentation"
    job = json.loads(Path(str(res["job_json"])).read_text(encoding="utf-8"))
    views = job["views"]
    frontals = [v for v in views if str(v.get("shot_role", "")).startswith("frontal_")]
    macros = [v for v in views if v.get("shot_role") == "macro_45"]
    assert len(frontals) >= 2
    assert len(macros) >= 2
    for v in frontals:
        assert float(v["azimuth_deg"]) % 90.0 == pytest.approx(0.0)
        assert v["two_point"] is True
        assert v["eye_m"][2] == pytest.approx(v["target_m"][2])
        assert 24.0 <= float(v["focal_mm"]) <= 28.0
    for v in macros:
        assert 48.0 <= float(v["focal_mm"]) <= 58.0
        assert float(v["dof_fstop"]) == pytest.approx(3.2)
        assert float(v["focus_distance_m"]) > 0.5
    gal_txt = Path(str(res["gallery_html"])).read_text(encoding="utf-8")
    assert "正视大场景" in gal_txt
    assert "45° 微距 · f/3.2" in gal_txt
