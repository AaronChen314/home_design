"""Unit tests for Blender decoupling, fused wall shells, frustum camera, and bpy_runner AST."""

from __future__ import annotations

import ast
import json
from pathlib import Path

from shapely.geometry import Point, Polygon

from hd.assets.bpy_norm_template import render_norm_bpy_script
from hd.blender.auto_render import _build_tall_occluders, _frustum_occlusion_area, compute_camera_pose, render_blend_view
from hd.blender.build_floor import build_floor_via_blender, build_fused_wall_data, build_fused_wall_shells
from hd.spatial.geom import item_polygon
from hd.spatial.solver import load_scene, solve_scene

REPO_ROOT = Path(__file__).resolve().parent.parent
BPY_RUNNER = REPO_ROOT / "src" / "hd" / "blender" / "bpy_runner.py"
BPY_HARDSCAPE = REPO_ROOT / "src" / "hd" / "blender" / "bpy_hardscape.py"
BPY_PBR = REPO_ROOT / "src" / "hd" / "blender" / "bpy_pbr.py"
BPY_ITEMS = REPO_ROOT / "src" / "hd" / "blender" / "bpy_items.py"
BPY_MILLWORK = REPO_ROOT / "src" / "hd" / "blender" / "bpy_millwork.py"
BPY_BESPOKE = REPO_ROOT / "src" / "hd" / "blender" / "bpy_bespoke.py"
BPY_BAYS = REPO_ROOT / "src" / "hd" / "blender" / "bpy_bays.py"
BPY_FINISHES = REPO_ROOT / "src" / "hd" / "blender" / "bpy_finishes.py"
BPY_ASSET_LOADER = REPO_ROOT / "src" / "hd" / "blender" / "bpy_asset_loader.py"
BPY_SKP = REPO_ROOT / "src" / "hd" / "blender" / "bpy_skp.py"
BPY_SUITE_RENDER = REPO_ROOT / "src" / "hd" / "blender" / "bpy_suite_render.py"
BPY_CABINET_STUDIO = REPO_ROOT / "src" / "hd" / "millwork" / "bpy_cabinet_studio.py"
BPY_NORM_TEMPLATE = REPO_ROOT / "src" / "hd" / "assets" / "bpy_norm_template.py"


def test_bpy_runner_imports_only_stdlib_and_blender() -> None:
    allowed_map = {
        BPY_RUNNER: {"__future__", "json", "math", "sys", "pathlib", "bpy", "bmesh", "mathutils", "bpy_items", "bpy_hardscape", "bpy_pbr", "bpy_finishes", "bpy_asset_loader"},
        BPY_HARDSCAPE: {"__future__", "math", "bmesh", "bpy"},
        BPY_FINISHES: {"__future__", "math"},
        BPY_PBR: {"__future__", "json", "pathlib", "bpy"},
        BPY_ITEMS: {"__future__", "math", "bmesh", "bpy", "bpy_millwork", "bpy_bespoke", "bpy_bays", "bpy_asset_loader"},
        BPY_MILLWORK: {"__future__", "math", "bpy_bespoke"},
        BPY_BESPOKE: {"__future__"},
        BPY_BAYS: {"__future__"},
        BPY_ASSET_LOADER: {"__future__", "pathlib", "bpy", "mathutils"},
        BPY_SKP: {"__future__", "re", "shutil", "sys", "html", "pathlib", "bmesh", "bpy"},
        BPY_SUITE_RENDER: {"__future__", "json", "math", "sys", "pathlib", "bpy", "mathutils"},
        BPY_CABINET_STUDIO: {"__future__", "html", "json", "math", "re", "shutil", "sys", "pathlib", "bmesh", "bpy", "mathutils"},
        BPY_NORM_TEMPLATE: {"__future__", "pathlib"},
    }
    assert set(allowed_map.keys()) == set((REPO_ROOT / "src").rglob("bpy_*.py"))
    for path, allowed in allowed_map.items():
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        imported: set[str] = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    imported.add(alias.name.split(".")[0])
            elif isinstance(node, ast.ImportFrom) and node.module:
                imported.add(node.module.split(".")[0])
        assert imported.issubset(allowed), f"Disallowed imports in {path.name}: {imported - allowed}"

    norm_code = render_norm_bpy_script(Path("raw.glb"), Path("a_norm.glb"), Path("a_preview.png"), (500.0, 500.0, 500.0), 0.0, False, 12000)
    norm_tree = ast.parse(norm_code, filename="rendered_bpy_norm.py")
    norm_imports = {
        alias.name.split(".")[0] for n in ast.walk(norm_tree) if isinstance(n, ast.Import) for alias in n.names
    } | {
        n.module.split(".")[0] for n in ast.walk(norm_tree) if isinstance(n, ast.ImportFrom) and n.module
    }
    assert norm_imports.issubset({"json", "math", "re", "pathlib", "bpy", "mathutils"})


def test_blender_build_and_lshape_camera_pose(tmp_path: Path) -> None:
    base_dir = tmp_path / "base"
    var_dir = tmp_path / "variants" / "v1"
    base_dir.mkdir(parents=True)
    var_dir.mkdir(parents=True)

    l_poly = [[2400.0, 200.0], [5200.0, 200.0], [5200.0, 4600.0], [200.0, 4600.0], [200.0, 2400.0], [2400.0, 2400.0]]
    bath_poly = [[200.0, 200.0], [2300.0, 200.0], [2300.0, 2300.0], [200.0, 2300.0]]

    base = {
        "schema_version": "1.0",
        "unit": "mm",
        "outer_boundary": [[0.0, 0.0], [5400.0, 0.0], [5400.0, 4800.0], [0.0, 4800.0]],
        "walls": [
            {"id": "w_s", "start": [100.0, 100.0], "end": [5300.0, 100.0], "thickness_mm": 200.0, "load_bearing": True},
            {"id": "w_e", "start": [5300.0, 100.0], "end": [5300.0, 4700.0], "thickness_mm": 200.0, "load_bearing": True},
            {"id": "w_n", "start": [5300.0, 4700.0], "end": [100.0, 4700.0], "thickness_mm": 200.0, "load_bearing": True},
            {"id": "w_w", "start": [100.0, 4700.0], "end": [100.0, 100.0], "thickness_mm": 200.0, "load_bearing": True},
        ],
        "openings": [
            {"id": "op_win", "kind": "window", "wall_id": "w_n", "offset_mm": 1200.0, "width_mm": 1800.0, "height_mm": 1500.0, "sill_mm": 600.0}
        ],
        "fixed_obstacles": [
            {"id": "obs_pipe", "kind": "pipe", "room_id": "r_bath", "center": [375.0, 375.0], "width_mm": 350.0, "depth_mm": 350.0}
        ],
        "rooms": [
            {"id": "r_lshape", "name": "客厅", "polygon": l_poly},
            {"id": "r_bath", "name": "主卫", "polygon": bath_poly},
        ],
    }
    (base_dir / "base_shell.json").write_text(json.dumps(base), encoding="utf-8")

    state = {
        "schema_version": "1.0",
        "variant_id": "v1",
        "base_shell_path": "../../base/base_shell.json",
        "items": [
            {
                "id": "sofa_01",
                "name": "沙发",
                "category": "sofa",
                "room_id": "r_lshape",
                "size_mm": [2200.0, 950.0, 820.0],
                "placement": {"mode": "against_wall", "wall_id": "w_e", "align": "end", "offset_mm": 500.0},
            },
            {
                "id": "cab_01",
                "name": "玄关柜",
                "category": "cabinet",
                "room_id": "r_lshape",
                "size_mm": [1600.0, 420.0, 2200.0],
                "placement": {"mode": "against_wall", "wall_id": "w_n", "align": "end", "offset_mm": 500.0},
                "lod200": {"door_count": 4, "toe_kick_mm": 100.0},
            },
        ],
    }
    state_path = var_dir / "state.json"
    state_path.write_text(json.dumps(state), encoding="utf-8")

    out_blend = tmp_path / "scene.blend"
    build_res = build_floor_via_blender(state_path, out_blend, script_only=True)
    assert build_res["ok"] is True
    assert "bpy_runner.py -- build" in str(build_res["command"])
    resolved_path = Path(str(build_res["resolved_scene_json"]))
    resolved_data = json.loads(resolved_path.read_text(encoding="utf-8"))
    assert len(resolved_data["fused_wall_shells"]) >= 1

    scene = solve_scene(load_scene(state_path))
    shells = build_fused_wall_shells(scene)
    assert all(len(s["outer"]) >= 3 for s in shells)

    pose_l = compute_camera_pose(scene, "r_lshape")
    eye_pt = Point(float(pose_l["eye_m"][0]) * 1000.0, float(pose_l["eye_m"][1]) * 1000.0)
    assert Polygon(l_poly).contains(eye_pt)
    assert not Polygon(bath_poly).contains(eye_pt)
    for it in scene.items:
        assert not item_polygon(it).contains(eye_pt)
    assert pose_l["two_point"] is True
    assert pose_l["shift_y"] == -0.05
    assert pose_l["focal_mm"] == 22.0
    assert pose_l["eye_m"][2] == 1.38 and pose_l["target_m"][2] == 1.38
    assert len(pose_l["room_light_centers_m"]) == 2

    pose_bird = compute_camera_pose(scene, "birdseye")
    assert pose_bird["hide_room_ceilings"] is True
    assert pose_bird["focal_mm"] == 36.0
    assert pose_bird["shift_y"] == 0.0

    ren_res = render_blend_view(out_blend, resolved_path, "r_lshape", "draft", tmp_path / "lshape.png", script_only=True)
    assert ren_res["ok"] is True
    assert "bpy_runner.py -- render" in str(ren_res["command"])
    assert Path(str(ren_res["camera_json"])).exists()


def test_camera_avoids_protruding_pillar_and_tall_cabinet(tmp_path: Path) -> None:
    base_dir = tmp_path / "base"
    var_dir = tmp_path / "variants" / "v1"
    base_dir.mkdir(parents=True)
    var_dir.mkdir(parents=True)

    # Room with a deep recessed pocket at SW (x=200..2200, y=200..2200) blocked by a protruding pillar at x=2200
    base = {
        "schema_version": "1.0",
        "unit": "mm",
        "outer_boundary": [[0.0, 0.0], [7200.0, 0.0], [7200.0, 5200.0], [0.0, 5200.0]],
        "walls": [
            {"id": "w_s", "start": [100.0, 100.0], "end": [7100.0, 100.0], "thickness_mm": 200.0, "load_bearing": True},
            {"id": "w_e", "start": [7100.0, 100.0], "end": [7100.0, 5100.0], "thickness_mm": 200.0, "load_bearing": True},
            {"id": "w_n", "start": [7100.0, 5100.0], "end": [100.0, 5100.0], "thickness_mm": 200.0, "load_bearing": True},
            {"id": "w_w", "start": [100.0, 5100.0], "end": [100.0, 100.0], "thickness_mm": 200.0, "load_bearing": True},
            {"id": "w_pillar", "start": [2200.0, 100.0], "end": [2200.0, 2600.0], "thickness_mm": 300.0, "load_bearing": True},
        ],
        "openings": [],
        "fixed_obstacles": [],
        "rooms": [
            {"id": "r_main", "name": "客厅", "polygon": [[200.0, 200.0], [7000.0, 200.0], [7000.0, 5000.0], [200.0, 5000.0]]}
        ],
    }
    (base_dir / "base_shell.json").write_text(json.dumps(base), encoding="utf-8")

    state = {
        "schema_version": "1.0",
        "variant_id": "v1",
        "base_shell_path": "../../base/base_shell.json",
        "items": [
            {
                "id": "sofa_main",
                "name": "主沙发",
                "category": "sofa",
                "room_id": "r_main",
                "size_mm": [2800.0, 950.0, 820.0],
                "placement": {"mode": "against_wall", "wall_id": "w_e", "align": "center"},
            },
            {
                "id": "tall_wardrobe",
                "name": "高柜",
                "category": "wardrobe",
                "room_id": "r_main",
                "size_mm": [1800.0, 600.0, 2400.0],
                "placement": {"mode": "against_wall", "wall_id": "w_w", "align": "start", "offset_mm": 2600.0},
            },
        ],
    }
    state_path = var_dir / "state.json"
    state_path.write_text(json.dumps(state), encoding="utf-8")

    scene = solve_scene(load_scene(state_path))
    pose = compute_camera_pose(scene, "r_main")
    ex_mm, ey_mm = float(pose["eye_m"][0]) * 1000.0, float(pose["eye_m"][1]) * 1000.0
    tx_mm, ty_mm = float(pose["target_m"][0]) * 1000.0, float(pose["target_m"][1]) * 1000.0
    occluders = _build_tall_occluders(scene)

    # Camera must NOT sit inside the blocked SW pocket (x < 2200, y < 2600) looking through w_pillar
    assert not (ex_mm < 2200.0 and ey_mm < 2600.0)
    assert _frustum_occlusion_area(ex_mm, ey_mm, tx_mm, ty_mm, occluders) < 1000.0


def test_zband_mitered_l_corner_window_cuts_stub_and_emits_glass(tmp_path: Path) -> None:
    base_dir = tmp_path / "base"
    var_dir = tmp_path / "variants" / "v1"
    base_dir.mkdir(parents=True)
    var_dir.mkdir(parents=True)

    base = {
        "schema_version": "1.0",
        "unit": "mm",
        "outer_boundary": [[0.0, 0.0], [5200.0, 0.0], [5200.0, 5200.0], [0.0, 5200.0]],
        "walls": [
            {"id": "w_s", "start": [120.0, 120.0], "end": [5000.0, 120.0], "thickness_mm": 240.0, "load_bearing": True},
            {"id": "w_n", "start": [2000.0, 5000.0], "end": [5120.0, 5000.0], "thickness_mm": 240.0, "load_bearing": True},
            {"id": "w_e", "start": [5000.0, 5120.0], "end": [5000.0, 1000.0], "thickness_mm": 240.0, "load_bearing": True},
        ],
        "openings": [
            {"id": "win_n", "kind": "window", "wall_id": "w_n", "offset_mm": 1200.0, "width_mm": 1800.0, "height_mm": 1500.0, "sill_mm": 500.0},
            {"id": "win_e", "kind": "window", "wall_id": "w_e", "offset_mm": 120.0, "width_mm": 2000.0, "height_mm": 1500.0, "sill_mm": 500.0},
            {"id": "sd_s", "kind": "sliding_door", "wall_id": "w_s", "offset_mm": 1000.0, "width_mm": 1800.0, "height_mm": 2100.0, "sill_mm": 0.0},
        ],
        "fixed_obstacles": [],
        "rooms": [
            {"id": "r_main", "name": "客厅", "polygon": [[240.0, 240.0], [4880.0, 240.0], [4880.0, 4880.0], [240.0, 4880.0]]},
            {"id": "r_bath", "name": "主卫", "polygon": [[240.0, 240.0], [2000.0, 240.0], [2000.0, 2000.0], [240.0, 2000.0]]},
        ],
    }
    (base_dir / "base_shell.json").write_text(json.dumps(base), encoding="utf-8")

    state = {
        "schema_version": "1.0",
        "variant_id": "v1",
        "base_shell_path": "../../base/base_shell.json",
        "items": [
            {"id": "rtbl", "name": "圆茶几", "category": "table", "shape": "circle", "room_id": "r_main", "size_mm": [900.0, 900.0, 450.0], "placement": {"mode": "absolute", "position_mm": [2200.0, 2200.0, 0.0]}},
            {"id": "rstool", "name": "圆凳", "category": "chair", "shape": "circle", "room_id": "r_main", "size_mm": [400.0, 400.0, 450.0], "placement": {"mode": "absolute", "position_mm": [3000.0, 2200.0, 0.0]}},
            {"id": "dchair", "name": "餐椅", "category": "chair", "room_id": "r_main", "size_mm": [480.0, 500.0, 820.0], "placement": {"mode": "absolute", "position_mm": [3600.0, 2200.0, 0.0]}},
            {"id": "tatami", "name": "榻榻米床", "category": "bed", "room_id": "r_main", "size_mm": [2000.0, 1800.0, 450.0], "placement": {"mode": "absolute", "position_mm": [1500.0, 3500.0, 0.0]}},
            {"id": "bench", "name": "换鞋凳", "category": "sofa", "room_id": "r_main", "size_mm": [1200.0, 420.0, 450.0], "placement": {"mode": "absolute", "position_mm": [3200.0, 1000.0, 0.0]}},
            {"id": "scr", "name": "中式屏风", "category": "other", "room_id": "r_main", "size_mm": [1400.0, 80.0, 2000.0], "placement": {"mode": "absolute", "position_mm": [3200.0, 3200.0, 0.0]}},
            {"id": "shw", "name": "淋浴隔断", "category": "sanitary", "room_id": "r_bath", "size_mm": [900.0, 900.0, 2000.0], "placement": {"mode": "absolute", "position_mm": [900.0, 900.0, 0.0]}},
            {"id": "wc", "name": "智能马桶", "category": "sanitary", "room_id": "r_bath", "size_mm": [420.0, 700.0, 760.0], "placement": {"mode": "absolute", "position_mm": [1600.0, 900.0, 0.0]}},
        ],
    }
    state_path = var_dir / "state.json"
    state_path.write_text(json.dumps(state), encoding="utf-8")

    scene = solve_scene(load_scene(state_path))
    wall_shells, glass_shells = build_fused_wall_data(scene)
    z_starts = sorted({float(s["z_min_mm"]) for s in wall_shells})
    assert z_starts == [0.0, 500.0, 2000.0, 2100.0]

    # Outer L-corner (5050, 5050) must be SOLID in sill [0, 500] and lintel [2000, 2800], and CUT OUT in [500, 2000]
    corner_pt = Point(5050.0, 5050.0)
    sill_polys = [Polygon(s["outer"]) for s in wall_shells if float(s["z_min_mm"]) == 0.0]
    win_band_polys = [Polygon(s["outer"]) for s in wall_shells if float(s["z_min_mm"]) == 500.0]
    lintel_polys = [Polygon(s["outer"]) for s in wall_shells if float(s["z_min_mm"]) == 2000.0]
    assert any(p.covers(corner_pt) for p in sill_polys)
    assert any(p.covers(corner_pt) for p in lintel_polys)
    assert not any(p.covers(corner_pt) for p in win_band_polys), "Corner stub left behind in window band!"

    # Continuous mitered window glass at z_min=500, height=1500 must cover (5000, 5000) seamlessly
    corner_win_glass = [Polygon(g["outer"]) for g in glass_shells if float(g["z_min_mm"]) == 500.0 and float(g["height_mm"]) == 1500.0]
    assert any(p.covers(Point(5000.0, 5000.0)) for p in corner_win_glass)

    build_res = build_floor_via_blender(state_path, tmp_path / "lcorner.blend", script_only=True)
    resolved = json.loads(Path(str(build_res["resolved_scene_json"])).read_text(encoding="utf-8"))
    assert len(resolved["window_glass_shells"]) == len(glass_shells)
    assert any(g["z_min_mm"] == 0.0 and g["height_mm"] == 2100.0 for g in resolved["window_glass_shells"])


def test_multi_item_camera_scoring_and_open_shelf_symbols(tmp_path: Path) -> None:
    import math

    base_dir, var_dir = tmp_path / "base", tmp_path / "variants" / "v1"
    base_dir.mkdir(parents=True)
    var_dir.mkdir(parents=True)
    base = {
        "schema_version": "1.0", "unit": "mm",
        "outer_boundary": [[0.0, 0.0], [3600.0, 0.0], [3600.0, 3200.0], [0.0, 3200.0]],
        "walls": [
            {"id": "w_s", "start": [100.0, 100.0], "end": [3500.0, 100.0], "thickness_mm": 200.0, "load_bearing": True},
            {"id": "w_e", "start": [3500.0, 100.0], "end": [3500.0, 3100.0], "thickness_mm": 200.0, "load_bearing": True},
            {"id": "w_n", "start": [3500.0, 3100.0], "end": [100.0, 3100.0], "thickness_mm": 200.0, "load_bearing": True},
            {"id": "w_w", "start": [100.0, 3100.0], "end": [100.0, 100.0], "thickness_mm": 200.0, "load_bearing": True},
        ],
        "rooms": [{"id": "r_bath", "name": "主卫", "polygon": [[200.0, 200.0], [3400.0, 200.0], [3400.0, 3000.0], [200.0, 3000.0]]}],
    }
    (base_dir / "base_shell.json").write_text(json.dumps(base), encoding="utf-8")
    sp = var_dir / "state.json"
    sp.write_text(json.dumps({
        "schema_version": "1.0", "variant_id": "v1", "base_shell_path": "../../base/base_shell.json",
        "items": [
            {"id": "van", "name": "台盆", "category": "sanitary", "room_id": "r_bath", "size_mm": [1000.0, 500.0, 820.0], "placement": {"mode": "against_wall", "wall_id": "w_e", "align": "start", "offset_mm": 300.0}},
            {"id": "wc", "name": "马桶", "category": "sanitary", "room_id": "r_bath", "size_mm": [420.0, 700.0, 760.0], "placement": {"mode": "against_wall", "wall_id": "w_e", "align": "center"}},
            {"id": "shw", "name": "Zone", "symbol": "shower_l", "category": "sanitary", "room_id": "r_bath", "size_mm": [1000.0, 1000.0, 2100.0], "placement": {"mode": "against_wall", "wall_id": "w_n", "align": "start", "offset_mm": 200.0}},
            {"id": "bk", "name": "Showcase", "symbol": "open_shelf", "category": "cabinet", "room_id": "r_bath", "size_mm": [900.0, 350.0, 2200.0], "lod200": {"front_style": "open_shelf"}, "placement": {"mode": "against_wall", "wall_id": "w_s", "align": "end", "offset_mm": 200.0}},
        ],
    }), encoding="utf-8")

    scene = solve_scene(load_scene(sp))
    pose = compute_camera_pose(scene, "r_bath")
    ex, ey = float(pose["eye_m"][0]) * 1000.0, float(pose["eye_m"][1]) * 1000.0
    tx, ty = float(pose["target_m"][0]) * 1000.0, float(pose["target_m"][1]) * 1000.0
    theta = math.atan2(ty - ey, tx - ex)
    vis = sum(
        1 for it in scene.items
        if math.hypot(it.computed_transform.x_mm - ex, it.computed_transform.y_mm - ey) >= 500.0
        and abs((math.atan2(it.computed_transform.y_mm - ey, it.computed_transform.x_mm - ex) - theta + math.pi) % (2.0 * math.pi) - math.pi) <= math.radians(38.0)
    )
    assert vis >= 3
    res = build_floor_via_blender(sp, tmp_path / "bath.blend", script_only=True)
    assert res["ok"] is True


def test_asset_catalog_search_and_resolved_glb_binding(tmp_path: Path, monkeypatch) -> None:
    import hd.assets.catalog as cat_mod
    from hd.blender.build_floor import _attach_asset_paths
    from hd.cli import main as cli_main

    def _fake_json(url: str, timeout: float = 20.0) -> dict[str, object]:
        if "search" in url:
            return {
                "results": [
                    {
                        "id": "11111111-2222-3333-4444-555555555555",
                        "name": "Old Money Sofa",
                        "isFree": True,
                        "assetType": "model",
                        "filesSize": 1_500_000,
                        "files": [{"fileType": "gltf", "downloadUrl": "https://example.com/dl"}],
                        "dictParameters": {"dimensionX": 2.1, "dimensionY": 0.9, "dimensionZ": 0.8, "faceCount": 4200},
                    }
                ]
            }
        if "/assets/" in url:
            return {"files": [{"fileType": "gltf", "downloadUrl": "https://example.com/dl"}]}
        return {"filePath": "https://cdn.example.com/sofa.glb"}

    monkeypatch.setattr(cat_mod, "_http_get_json", _fake_json)
    monkeypatch.setattr(cat_mod, "_http_get_bytes", lambda url, timeout=30.0: b"glTF_MOCK_BYTES_" * 32)

    hits = cat_mod.search_models("sofa", source="blenderkit", limit=3)
    assert len(hits) == 1 and hits[0]["ref"] == "blenderkit:11111111-2222-3333-4444-555555555555"

    dl_file = cat_mod.download_catalog_model(str(hits[0]["ref"]), tmp_path / "assets" / "om_sofa")
    assert dl_file.exists() and dl_file.suffix == ".glb"

    norm_glb = tmp_path / "assets" / "om_sofa" / "om_sofa_norm.glb"
    norm_glb.write_bytes(b"NORM_GLB")
    var_state = tmp_path / "variants" / "v1" / "state.json"
    var_state.parent.mkdir(parents=True)
    payload: dict[str, object] = {"items": [{"id": "s1", "asset_id": "om_sofa"}, {"id": "c1", "asset_id": None}]}
    matched = _attach_asset_paths(payload, var_state)
    assert matched == 1
    assert payload["items"][0]["asset_glb_path"] == str(norm_glb.resolve())  # type: ignore[index]
    assert cli_main(["asset-search", "sofa", "--limit", "2"]) == 0
