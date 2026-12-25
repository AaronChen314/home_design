"""Unit tests for shared `textures_library/` fallbacks, `scripts/build_pbr_maps.py`, and `--stage cutaway`."""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from hd.assets.normalizer import find_blender_binary
from hd.blender.bpy_pbr import find_textures_dir
from hd.blender.render_suite import _discover_hdri_path, compute_cutaway_views, run_render_suite
from hd.millwork.compiler import compile_millwork_unit
from hd.millwork.spec import CabinetModuleSpec, MillworkUnitSpec
from hd.millwork.studio_runner import build_standalone_cabinet_studio
from hd.spatial.solver import load_scene, solve_scene

REPO_ROOT = Path(__file__).resolve().parent.parent
SHARED_TEXTURES_DIR = REPO_ROOT / "textures_library" / "textures"
SHARED_HDRI_DIR = REPO_ROOT / "textures_library" / "hdri"
BUILD_PBR_SCRIPT = REPO_ROOT / "scripts" / "build_pbr_maps.py"


def _make_fresh_project_without_assets(tmp_path: Path) -> Path:
    """Create a minimal project in `tmp_path` with NO local `assets/` folder (simulating `hd init`)."""
    proj_dir = tmp_path / "fresh_proj"
    base_dir = proj_dir / "base"
    var_dir = proj_dir / "variants" / "v1"
    base_dir.mkdir(parents=True)
    var_dir.mkdir(parents=True)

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
            {"id": "win_n", "kind": "window", "wall_id": "w_n", "offset_mm": 2800.0, "width_mm": 1800.0, "height_mm": 1400.0, "sill_mm": 700.0},
            {"id": "dr_mid", "kind": "door", "wall_id": "w_mid", "offset_mm": 1600.0, "width_mm": 850.0, "height_mm": 2100.0, "sill_mm": 0.0},
        ],
        "rooms": [
            {"id": "r_living", "name": "客厅", "polygon": [[200.0, 200.0], [3725.0, 200.0], [3725.0, 4400.0], [200.0, 4400.0]]},
            {"id": "r_bed", "name": "次卧", "polygon": [[3875.0, 1400.0], [6200.0, 1400.0], [6200.0, 4400.0], [3875.0, 4400.0]]},
            # Tiny 1.16 m² utility closet (< 2.2 m² cutaway threshold)
            {"id": "r_pipe_closet", "name": "设备井", "polygon": [[3875.0, 200.0], [5035.0, 200.0], [5035.0, 1200.0], [3875.0, 1200.0]]},
        ],
    }
    (base_dir / "base_shell.json").write_text(json.dumps(base), encoding="utf-8")

    state = {
        "schema_version": "1.0",
        "variant_id": "v1_fresh",
        "base_shell_path": "../../base/base_shell.json",
        "style": {"palette_name": "old_money_emerald", "color_temp_k": 3400},
        "items": [
            {
                "id": "sofa_01",
                "name": "三人沙发",
                "category": "sofa",
                "room_id": "r_living",
                "size_mm": [2200.0, 920.0, 820.0],
                "placement": {"mode": "against_wall", "wall_id": "w_w", "align": "center"},
            },
            {
                "id": "bed_01",
                "name": "双人床",
                "category": "bed",
                "room_id": "r_bed",
                "size_mm": [1600.0, 2000.0, 1050.0],
                "placement": {"mode": "against_wall", "wall_id": "w_e", "align": "center"},
            },
        ],
    }
    state_path = var_dir / "state.json"
    state_path.write_text(json.dumps(state), encoding="utf-8")
    return state_path


def test_shared_textures_and_hdri_auto_fallback(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    assert SHARED_TEXTURES_DIR.is_dir()
    assert SHARED_HDRI_DIR.is_dir()

    state_path = _make_fresh_project_without_assets(tmp_path)
    proj_dir = state_path.parents[2]
    assert not (proj_dir / "assets").exists()

    resolved_stub = state_path.parent / "exports" / "scene.resolved.json"
    tex_dir = find_textures_dir(resolved_stub, str(state_path))
    assert tex_dir == SHARED_TEXTURES_DIR.resolve()
    assert (tex_dir / "limewash_plaster.jpg").is_file()
    assert (tex_dir / "limewash_plaster_nor.jpg").is_file()

    hdri_path = _discover_hdri_path(state_path)
    assert hdri_path is not None
    assert Path(hdri_path) == (SHARED_HDRI_DIR / "residential_garden_4k.hdr").resolve()

    # Verify standalone cabinet studio also falls back to shared textures_library (not project_01)
    monkeypatch.chdir(tmp_path)
    unit = MillworkUnitSpec(
        unit_id="test_sideboard",
        title="测试餐边柜",
        overall_mm=(1200.0, 420.0, 2200.0),
        modules=[CabinetModuleSpec(id="m1", name="单列")],
    )
    compiled = compile_millwork_unit(unit)
    cab_out = tmp_path / "cab_studio"
    cab_res = build_standalone_cabinet_studio(compiled, cab_out, script_only=True)
    cab_job = json.loads(Path(str(cab_res["job_json"])).read_text(encoding="utf-8"))
    assert Path(str(cab_job["textures_dir"])) == SHARED_TEXTURES_DIR.resolve()
    assert "project_01" not in str(cab_job["textures_dir"])

    # Local project assets/textures & assets/hdri still take precedence when present
    local_tex = proj_dir / "assets" / "textures"
    local_hdri = proj_dir / "assets" / "hdri"
    local_tex.mkdir(parents=True)
    local_hdri.mkdir(parents=True)
    custom_hdr = local_hdri / "custom_local.hdr"
    custom_hdr.write_bytes(b"HDR")
    assert find_textures_dir(resolved_stub, str(state_path)) == local_tex.resolve()
    assert Path(str(_discover_hdri_path(state_path))) == custom_hdr.resolve()


def test_cutaway_stage_bidirectional_views_and_live_workbench(tmp_path: Path) -> None:
    state_path = _make_fresh_project_without_assets(tmp_path)
    scene = solve_scene(load_scene(state_path))
    poses = compute_cutaway_views(scene, [r.id for r in scene.rooms])
    # 00_birdseye + 2 views for r_living (14.8 m²) + 2 views for r_bed (6.98 m²); r_pipe_closet (1.16 m²) skipped
    assert len(poses) == 5
    assert poses[0]["view"] == "birdseye"
    assert poses[0]["slug"] == "00_birdseye"

    out_dir = tmp_path / "cutaway_suite"
    res = run_render_suite(state_path, out_dir, stage="cutaway", write_gallery=True, script_only=True)
    assert res["ok"] is True
    assert res["stage"] == "cutaway"
    assert res["view_count"] == 5

    job = json.loads(Path(str(res["job_json"])).read_text(encoding="utf-8"))
    assert Path(str(job["hdri_path"])).name == "residential_garden_4k.hdr"
    views = job["views"]
    assert [v["direction"] for v in views] == [
        "top_down",
        "south_to_north",
        "north_to_south",
        "south_to_north",
        "north_to_south",
    ]
    for v in views:
        assert v["hide_room_ceilings"] is True
        assert float(v["clip_start"]) > 0.0
        assert "cutaway" in v["outputs"]

    s2n, n2s = views[1], views[2]
    assert s2n["room_id"] == "r_living" and n2s["room_id"] == "r_living"
    assert s2n["focal_mm"] == 26.0 and n2s["focal_mm"] == 26.0
    assert s2n["target_m"][2] == 0.95 and n2s["target_m"][2] == 0.95
    assert s2n["eye_m"][1] < s2n["target_m"][1] < n2s["eye_m"][1]
    assert float(s2n["clip_start"]) >= 0.35

    gallery_html = Path(str(res["gallery_html"])).read_text(encoding="utf-8")
    assert "cutaway_00_birdseye.png" in gallery_html
    assert "cutaway_01_r_living_south_to_north.png" in gallery_html
    assert "cutaway_02_r_living_north_to_south.png" in gallery_html

    if find_blender_binary() is not None:
        live_dir = tmp_path / "cutaway_live"
        live_res = run_render_suite(state_path, live_dir, stage="cutaway", rooms=["r_living"], script_only=False)
        assert live_res["ok"] is True and live_res["blender_executed"] is True
        assert live_res["view_count"] == 3
        for img_str in live_res["output_images"]:  # type: ignore[union-attr]
            img_fp = Path(str(img_str))
            assert img_fp.is_file() and img_fp.stat().st_size > 5_000


def test_build_pbr_maps_cli_script_only_and_live_synthesis(tmp_path: Path) -> None:
    help_proc = subprocess.run(
        [sys.executable, str(BUILD_PBR_SCRIPT), "--help"],
        capture_output=True,
        text=True,
        check=True,
    )
    assert "--res" in help_proc.stdout and "--strength" in help_proc.stdout and "--script-only" in help_proc.stdout

    tex_dir = tmp_path / "custom_tex"
    tex_dir.mkdir(parents=True)
    shutil.copyfile(SHARED_TEXTURES_DIR / "cognac_leather.jpg", tex_dir / "swatch.jpg")
    # Pre-existing *_nor / *_rough files for another stem must NOT be treated as BaseColor inputs
    (tex_dir / "orphan_nor.jpg").write_bytes(b"\xff\xd8\xff\xd9")
    (tex_dir / "orphan_rough.jpg").write_bytes(b"\xff\xd8\xff\xd9")

    so_proc = subprocess.run(
        [sys.executable, str(BUILD_PBR_SCRIPT), str(tex_dir), "--res", "64", "--strength", "2.4", "--script-only"],
        capture_output=True,
        text=True,
        check=True,
    )
    so_doc = json.loads(so_proc.stdout)
    assert so_doc["ok"] is True
    assert so_doc["base_color_count"] == 1
    assert so_doc["blender_executed"] is False
    assert so_doc["planned_normals"] == ["swatch_nor.jpg"]
    assert so_doc["planned_roughness"] == ["swatch_rough.jpg"]
    assert Path(str(so_doc["script_path"])).is_file()

    if find_blender_binary() is not None:
        live_proc = subprocess.run(
            [sys.executable, str(BUILD_PBR_SCRIPT), str(tex_dir), "--res", "64", "--strength", "2.4"],
            capture_output=True,
            text=True,
            check=True,
        )
        live_doc = json.loads(live_proc.stdout)
        assert live_doc["ok"] is True and live_doc["blender_executed"] is True
        assert live_doc["generated_normals"] == ["swatch_nor.jpg"]
        assert live_doc["generated_roughness"] == ["swatch_rough.jpg"]
        assert live_doc["skipped_existing"] == []
        for fn in ("swatch_nor.jpg", "swatch_rough.jpg"):
            fp = tex_dir / fn
            assert fp.is_file() and fp.read_bytes()[:3] == b"\xff\xd8\xff"

        # Second run without --overwrite skips existing maps cleanly
        skip_proc = subprocess.run(
            [sys.executable, str(BUILD_PBR_SCRIPT), str(tex_dir), "--res", "64"],
            capture_output=True,
            text=True,
            check=True,
        )
        skip_doc = json.loads(skip_proc.stdout)
        assert skip_doc["generated_normals"] == []
        assert skip_doc["generated_roughness"] == []
        assert skip_doc["skipped_existing"] == ["swatch_nor.jpg", "swatch_rough.jpg"]
