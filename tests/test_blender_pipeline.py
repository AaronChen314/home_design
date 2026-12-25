"""Unit tests for Blender decoupling, fused wall shells, frustum camera, and bpy_runner AST."""

from __future__ import annotations

import ast
import json
from pathlib import Path

from shapely.geometry import LineString, Point, Polygon

from hd.assets.bpy_norm_template import render_norm_bpy_script
from hd.blender.auto_render import _build_tall_occluders, _frustum_occlusion_area, compute_camera_pose, render_blend_view
from hd.blender.build_floor import build_floor_via_blender, build_fused_wall_data, build_fused_wall_shells
from hd.spatial.geom import item_polygon
from hd.spatial.solver import load_scene, solve_scene

REPO_ROOT = Path(__file__).resolve().parent.parent
BPY_RUNNER = REPO_ROOT / "src" / "hd" / "blender" / "bpy_runner.py"
BPY_BEVEL = REPO_ROOT / "src" / "hd" / "blender" / "bpy_bevel.py"
BPY_HARDSCAPE = REPO_ROOT / "src" / "hd" / "blender" / "bpy_hardscape.py"
BPY_PBR = REPO_ROOT / "src" / "hd" / "blender" / "bpy_pbr.py"
BPY_ITEMS = REPO_ROOT / "src" / "hd" / "blender" / "bpy_items.py"
BPY_MILLWORK = REPO_ROOT / "src" / "hd" / "blender" / "bpy_millwork.py"
BPY_BAYS = REPO_ROOT / "src" / "hd" / "blender" / "bpy_bays.py"
BPY_ASSET_LOADER = REPO_ROOT / "src" / "hd" / "blender" / "bpy_asset_loader.py"
BPY_GROUPS = REPO_ROOT / "src" / "hd" / "blender" / "bpy_groups.py"
BPY_SKP = REPO_ROOT / "src" / "hd" / "blender" / "bpy_skp.py"
BPY_SUITE_RENDER = REPO_ROOT / "src" / "hd" / "blender" / "bpy_suite_render.py"
BPY_CABINET_STUDIO = REPO_ROOT / "src" / "hd" / "millwork" / "bpy_cabinet_studio.py"
BPY_NORM_TEMPLATE = REPO_ROOT / "src" / "hd" / "assets" / "bpy_norm_template.py"


def test_bpy_runner_imports_only_stdlib_and_blender() -> None:
    allowed_map = {
        BPY_RUNNER: {"__future__", "json", "math", "sys", "pathlib", "bpy", "bmesh", "mathutils", "bpy_items", "bpy_hardscape", "bpy_pbr", "bpy_groups"},
        BPY_BEVEL: {"__future__", "math", "bpy"},
        BPY_HARDSCAPE: {"__future__", "math", "bmesh", "bpy", "bpy_bevel"},
        BPY_PBR: {"__future__", "json", "pathlib", "bpy"},
        BPY_ITEMS: {"__future__", "math", "bmesh", "bpy", "bpy_millwork", "bpy_bays", "bpy_asset_loader", "bpy_bevel"},
        BPY_MILLWORK: {"__future__", "math", "bpy_bevel"},
        BPY_BAYS: {"__future__", "bpy_bevel"},
        BPY_ASSET_LOADER: {"__future__", "math", "pathlib", "bpy", "mathutils"},
        BPY_GROUPS: {"__future__", "json", "re", "bpy"},
        BPY_SKP: {"__future__", "json", "re", "shutil", "sys", "html", "pathlib", "bmesh", "bpy", "bpy_groups"},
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
    assert pose_l["focal_mm"] == 26.0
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


def test_photorealism_4_pillars_bevel_pbr_agx_ies_and_asset_fallback(tmp_path: Path) -> None:
    import subprocess
    import sys

    from hd.assets.normalizer import find_blender_binary
    from hd.blender.render_suite import run_render_suite

    blender_src = REPO_ROOT / "src" / "hd" / "blender"
    if str(blender_src) not in sys.path:
        sys.path.insert(0, str(blender_src))
    import bpy_bays  # type: ignore[import-not-found]
    import bpy_millwork  # type: ignore[import-not-found]

    # Pillar 1: 2.0mm (0.002m) cabinet craft door reveal gap across all millwork modules
    assert bpy_millwork.DOOR_GAP_M == 0.002
    assert bpy_bays.DOOR_GAP_M == 0.002

    # Build a synthetic project with local assets/textures containing ONLY a dummy file
    # (testing per-file fallback to textures_library/textures/) and NO local assets/om_* copies
    # (testing automatic assets_library/ .blend & .glb fallback)
    base_dir = tmp_path / "proj" / "base"
    var_dir = tmp_path / "proj" / "variants" / "v1"
    local_tex = tmp_path / "proj" / "assets" / "textures"
    base_dir.mkdir(parents=True)
    var_dir.mkdir(parents=True)
    local_tex.mkdir(parents=True)
    (local_tex / "custom_only.txt").write_text("partial local dir", encoding="utf-8")

    base = {
        "schema_version": "1.0",
        "unit": "mm",
        "outer_boundary": [[0.0, 0.0], [5000.0, 0.0], [5000.0, 4200.0], [0.0, 4200.0]],
        "walls": [
            {"id": "w_s", "start": [100.0, 100.0], "end": [4900.0, 100.0], "thickness_mm": 200.0, "load_bearing": True},
            {"id": "w_e", "start": [4900.0, 100.0], "end": [4900.0, 4100.0], "thickness_mm": 200.0, "load_bearing": True},
            {"id": "w_n", "start": [4900.0, 4100.0], "end": [100.0, 4100.0], "thickness_mm": 200.0, "load_bearing": True},
            {"id": "w_w", "start": [100.0, 4100.0], "end": [100.0, 100.0], "thickness_mm": 200.0, "load_bearing": True},
        ],
        "openings": [
            {"id": "win_n", "kind": "window", "wall_id": "w_n", "offset_mm": 1200.0, "width_mm": 2000.0, "height_mm": 1600.0, "sill_mm": 500.0}
        ],
        "rooms": [
            {"id": "r_liv", "name": "客厅", "polygon": [[200.0, 200.0], [4800.0, 200.0], [4800.0, 4000.0], [200.0, 4000.0]]}
        ],
    }
    (base_dir / "base_shell.json").write_text(json.dumps(base), encoding="utf-8")

    state = {
        "schema_version": "1.0",
        "variant_id": "v1",
        "base_shell_path": "../../base/base_shell.json",
        "style": {"palette_name": "old_money_emerald", "color_temp_k": 2850},
        "items": [
            {
                "id": "hero_bookcase",
                "name": "客厅主书柜",
                "category": "cabinet",
                "symbol": "open_shelf",
                "room_id": "r_liv",
                "size_mm": [2000.0, 380.0, 2400.0],
                "placement": {"mode": "against_wall", "wall_id": "w_s", "align": "center"},
                "lod200": {"door_count": 4, "front_style": "open_shelf", "toe_kick_mm": 85.0},
            },
            {
                "id": "sofa_liv",
                "name": "三人沙发",
                "category": "sofa",
                "asset_id": "om_sofa_3seat",
                "room_id": "r_liv",
                "size_mm": [2100.0, 900.0, 800.0],
                "placement": {"mode": "against_wall", "wall_id": "w_e", "align": "center"},
            },
        ],
    }
    state_path = var_dir / "state.json"
    state_path.write_text(json.dumps(state), encoding="utf-8")

    # Pillar 3: render_suite discovers textures_library/ies/*.ies and emits cabinet_lights_m + downlights_m
    suite_dir = tmp_path / "suite_ies"
    s_res = run_render_suite(state_path, suite_dir, stage="pbr", samples=8, script_only=True)
    assert s_res["ok"] is True
    job = json.loads(Path(str(s_res["job_json"])).read_text(encoding="utf-8"))
    assert str(job["ies_downlight_path"]).endswith("textures_library/ies/downlight_cob_38deg.ies")
    assert Path(str(job["ies_downlight_path"])).is_file()
    assert str(job["ies_cabinet_path"]).endswith("textures_library/ies/cabinet_washer_fan.ies")
    assert Path(str(job["ies_cabinet_path"])).is_file()
    assert len(job["downlights_m"]) >= 2
    assert len(job["cabinet_lights_m"]) >= 2

    blender_bin = find_blender_binary()
    if blender_bin is None:
        return

    # Headless Blender verification across all 4 pillars in a single fast probe!
    resolved_json = suite_dir / "scene.resolved.json"
    probe_blend = tmp_path / "pillars_probe.blend"
    probe_code = f"""
import json, sys
from pathlib import Path
sys.path.insert(0, {str(blender_src)!r})
import bpy
import bpy_asset_loader, bpy_bevel, bpy_pbr, bpy_runner, bpy_suite_render

# Run full build (exercises per-file texture fallback, bevel_mesh_object, sheer, upgrade_imported_asset_materials & assets_library .blend/.glb fallback)
bpy_runner.run_build(Path({str(resolved_json)!r}), Path({str(probe_blend)!r}))

ceil = bpy.data.objects["Ceiling_r_liv_Soffit"]
ceil_mods = {{m.type: m for m in ceil.modifiers}}
skirt = bpy.data.objects["Obs_Skirting_r_liv"]
skirt_mods = {{m.type: m for m in skirt.modifiers}}
sheer_mat = bpy.data.materials["IvorySheer"]
sheer_types = {{n.type for n in sheer_mat.node_tree.nodes}}
mosaic_mat = bpy.data.materials["PearlMosaic"]
mosaic_types = {{n.type for n in mosaic_mat.node_tree.nodes}}
sofa_mat = bpy.data.materials["BoucleCream"]
sofa_bsdf = sofa_mat.node_tree.nodes["Principled BSDF"]

# Verify Asset_om_sofa_3seat (.glb fallback) and explicit place_sub_asset (.blend om_pillow_creased fallback, no forced auto-pillows!)
blend_resolved = bpy_asset_loader._resolve_asset_file("om_pillow_creased")
glb_resolved = bpy_asset_loader._resolve_asset_file("om_sofa_3seat")
sofa_obj = bpy.data.objects.get("Asset_sofa_liv")
bpy_asset_loader.place_sub_asset("ProbePil", "om_pillow_creased", (2.0, 2.0, 0.4), 0.0, (0.45, 0.31, 0.23))
pil_obj = bpy.data.objects.get("Asset_ProbePil")
sofa_asset_upgraded = False
if sofa_obj is not None:
    for am in sofa_obj.data.materials:
        if am and am.use_nodes:
            ab = am.node_tree.nodes.get("Principled BSDF")
            if ab and "Sheen Weight" in ab.inputs and ab.inputs["Sheen Weight"].default_value >= 0.9:
                sofa_asset_upgraded = True

# Configure AgX, decoupled Method-A World HDRI, & wire IES lights via bpy_suite_render helpers
scn = bpy.context.scene
bpy_suite_render._configure_cycles_gpu_and_agx(scn, 8)
bpy_suite_render._setup_world(scn, hdri_path={str(job["hdri_path"])!r}, strength=1.95, warm_rgba=(0.97, 0.95, 0.90, 1.0), cam_strength=1.18, rot_deg=35.0, horizon_z=-0.02)
world_nodes = {{n.name: n for n in scn.world.node_tree.nodes}}
has_method_a_world = "CamHdriBg" in world_nodes and any(n.type == "MAPPING" for n in scn.world.node_tree.nodes)
col = bpy_suite_render._reset_light_collection(scn)
_, dl_d = bpy_suite_render._add_light(col, "ProbeDL", "POINT", (1.0, 1.0, 2.5))
bpy_suite_render._wire_ies_point_light(dl_d, {str(job["ies_downlight_path"])!r}, 38.0, 2850.0, 0.022)
dl_nodes = {{n.type: n for n in dl_d.node_tree.nodes}}

print("PILLARS_PROBE=" + json.dumps({{
    "wall_has_bevel": "BEVEL" in ceil_mods and ceil_mods["BEVEL"].segments == 2 and "BEVEL" in skirt_mods,
    "wall_has_wn": "WEIGHTED_NORMAL" in ceil_mods and "WEIGHTED_NORMAL" in skirt_mods,
    "sheer_nodes": sorted(sheer_types),
    "mosaic_has_bevel_node": "BEVEL" in mosaic_types,
    "mosaic_coat": round(float(mosaic_mat.node_tree.nodes["Principled BSDF"].inputs["Coat Weight"].default_value), 3),
    "sofa_sheen": round(float(sofa_bsdf.inputs["Sheen Weight"].default_value), 3),
    "sofa_has_tex": any(n.type == "TEX_IMAGE" and n.image is not None for n in sofa_mat.node_tree.nodes),
    "blend_ext": blend_resolved.suffix if blend_resolved else "",
    "glb_ext": glb_resolved.suffix if glb_resolved else "",
    "has_sofa_obj": sofa_obj is not None,
    "has_pil_obj": pil_obj is not None,
    "sofa_asset_upgraded": sofa_asset_upgraded,
    "view_transform": scn.view_settings.view_transform,
    "look": scn.view_settings.look,
    "has_method_a_world": has_method_a_world,
    "dl_has_ies": "TEX_IES" in dl_nodes,
    "dl_kelvin": round(float(dl_nodes["BLACKBODY"].inputs["Temperature"].default_value), 1) if "BLACKBODY" in dl_nodes else 0.0,
}}))
"""
    proc = subprocess.run(
        [blender_bin, "-b", "--factory-startup", "--python-exit-code", "1", "--python-expr", probe_code],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    assert proc.returncode == 0, f"Pillars probe failed:\n{proc.stdout}\n{proc.stderr}"
    line = next(ln for ln in proc.stdout.splitlines() if ln.startswith("PILLARS_PROBE="))
    info = json.loads(line.split("=", 1)[1])
    assert info["wall_has_bevel"] is True
    assert info["wall_has_wn"] is True
    assert "BSDF_TRANSLUCENT" in info["sheer_nodes"] and "LIGHT_PATH" in info["sheer_nodes"]
    assert info["mosaic_has_bevel_node"] is True
    assert info["mosaic_coat"] >= 0.92
    assert info["sofa_sheen"] >= 0.90
    assert info["sofa_has_tex"] is True
    assert info["blend_ext"] == ".blend"
    assert info["glb_ext"] == ".glb"
    assert info["has_sofa_obj"] is True and info["has_pil_obj"] is True
    assert info["sofa_asset_upgraded"] is True
    assert info["view_transform"] == "AgX"
    assert "Medium High Contrast" in info["look"]
    assert info["has_method_a_world"] is True
    assert info["dl_has_ies"] is True
    assert 2700.0 <= info["dl_kelvin"] <= 3000.0


def test_curtain_pockets_monolithic_counter_wallback_cam_and_gobo(tmp_path: Path) -> None:
    import subprocess
    import sys

    from hd.assets.normalizer import find_blender_binary
    from hd.blender.hardscape_prep import build_hardscape_data
    from hd.blender.render_suite import run_render_suite

    base_dir = tmp_path / "base"
    var_dir = tmp_path / "variants" / "v1"
    base_dir.mkdir(parents=True)
    var_dir.mkdir(parents=True)

    liv_poly = [[200.0, 200.0], [5000.0, 200.0], [5000.0, 4400.0], [200.0, 4400.0]]
    study_poly = [[5200.0, 2400.0], [7100.0, 2400.0], [7100.0, 4400.0], [5200.0, 4400.0]]
    bath_poly = [[5200.0, 200.0], [7800.0, 200.0], [7800.0, 2200.0], [5200.0, 2200.0]]

    base = {
        "schema_version": "1.0",
        "unit": "mm",
        "ceiling_height_mm": 2800.0,
        "outer_boundary": [[0.0, 0.0], [8000.0, 0.0], [8000.0, 4600.0], [0.0, 4600.0]],
        "walls": [
            {"id": "w_s", "start": [100.0, 100.0], "end": [7900.0, 100.0], "thickness_mm": 200.0, "load_bearing": True},
            {"id": "w_e", "start": [7900.0, 100.0], "end": [7900.0, 4500.0], "thickness_mm": 200.0, "load_bearing": True},
            {"id": "w_n", "start": [7900.0, 4500.0], "end": [100.0, 4500.0], "thickness_mm": 200.0, "load_bearing": True},
            {"id": "w_w", "start": [100.0, 4500.0], "end": [100.0, 100.0], "thickness_mm": 200.0, "load_bearing": True},
            {"id": "w_div_v", "start": [5100.0, 100.0], "end": [5100.0, 4500.0], "thickness_mm": 200.0, "load_bearing": False},
            {"id": "w_div_h", "start": [5100.0, 2300.0], "end": [7900.0, 2300.0], "thickness_mm": 200.0, "load_bearing": False},
        ],
        "openings": [
            {"id": "win_liv", "kind": "window", "wall_id": "w_n", "offset_mm": 3600.0, "width_mm": 2600.0, "height_mm": 2100.0, "sill_mm": 300.0},
            {"id": "win_study", "kind": "window", "wall_id": "w_n", "offset_mm": 1000.0, "width_mm": 1300.0, "height_mm": 2000.0, "sill_mm": 400.0},
            {"id": "dr_bath", "kind": "door", "wall_id": "w_div_v", "offset_mm": 700.0, "width_mm": 800.0, "height_mm": 2200.0, "sill_mm": 0.0},
        ],
        "rooms": [
            {"id": "r_living", "name": "客厅", "polygon": liv_poly},
            {"id": "r_study", "name": "书房", "polygon": study_poly},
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
                "id": "kit_sink",
                "name": "水吧水槽柜",
                "category": "cabinet",
                "symbol": "sink_cabinet",
                "room_id": "r_living",
                "size_mm": [1200.0, 600.0, 880.0],
                "placement": {"mode": "against_wall", "wall_id": "w_s", "align": "center"},
                "lod200": {"door_count": 2, "toe_kick_mm": 90.0},
            },
            {
                "id": "lcab_a",
                "name": "西厨灶具地柜",
                "category": "cabinet",
                "symbol": "cooktop_cabinet",
                "room_id": "r_living",
                "size_mm": [1000.0, 600.0, 850.0],
                "placement": {"mode": "absolute", "position_mm": [500.0, 900.0, 0.0], "rot_deg": 270.0},
            },
            {
                "id": "lcab_b",
                "name": "西厨转角地柜",
                "category": "cabinet",
                "room_id": "r_living",
                "size_mm": [1000.0, 600.0, 850.0],
                "placement": {"mode": "absolute", "position_mm": [1300.0, 500.0, 0.0], "rot_deg": 0.0},
            },
            {
                "id": "fp_01",
                "name": "石材真火壁炉",
                "category": "other",
                "symbol": "fireplace",
                "room_id": "r_living",
                "size_mm": [1400.0, 380.0, 1080.0],
                "placement": {"mode": "against_wall", "wall_id": "w_w", "align": "end", "offset_mm": 600.0},
            },
            {
                "id": "desk_st",
                "name": "书桌",
                "category": "desk",
                "room_id": "r_study",
                "size_mm": [1100.0, 550.0, 750.0],
                "placement": {"mode": "against_wall", "wall_id": "w_div_v", "align": "start", "offset_mm": 2600.0},
            },
            {
                "id": "van_01",
                "name": "主卫浴室柜",
                "category": "sanitary",
                "room_id": "r_bath",
                "size_mm": [1100.0, 540.0, 850.0],
                "placement": {"mode": "against_wall", "wall_id": "w_s", "align": "end", "offset_mm": 5500.0},
            },
            {
                "id": "wc_01",
                "name": "智能马桶",
                "category": "sanitary",
                "room_id": "r_bath",
                "size_mm": [400.0, 680.0, 740.0],
                "placement": {"mode": "against_wall", "wall_id": "w_e", "align": "start", "offset_mm": 600.0},
            },
            {
                "id": "shw_01",
                "name": "三联动淋浴房",
                "category": "sanitary",
                "symbol": "shower_3panel",
                "room_id": "r_bath",
                "size_mm": [1600.0, 900.0, 2200.0],
                "placement": {"mode": "against_wall", "wall_id": "w_div_h", "align": "center"},
            },
        ],
    }
    state_path = var_dir / "state.json"
    state_path.write_text(json.dumps(state), encoding="utf-8")

    scene = solve_scene(load_scene(state_path))
    hs = build_hardscape_data(scene)
    ceil_by_room = {str(c["room_id"]): c for c in hs["ceilings"]}  # type: ignore[index]
    assert ceil_by_room["r_living"]["kind"] == "coffer"
    assert ceil_by_room["r_study"]["kind"] == "flat"
    for rid in ("r_living", "r_study"):
        c_entry = ceil_by_room[rid]
        assert len(c_entry["pocket_rings"]) >= 1
        assert len(c_entry["pocket_lip_rings"]) >= 1
        assert float(c_entry["pocket_top_mm"]) >= 2780.0
    spans_by_room = {str(sp["room_id"]): sp for sp in hs["curtain_spans"]}  # type: ignore[index]
    for rid in ("r_living", "r_study"):
        assert rid in spans_by_room
        assert float(spans_by_room[rid]["z_top_mm"]) >= 2770.0
        assert len(spans_by_room[rid]["track_rings"]) >= 1

    # Wall-back near-clipping camera poses on compact rooms (r_bath & r_study)
    pose_bath = compute_camera_pose(scene, "r_bath")
    assert float(pose_bath["clip_start"]) > 0.5
    assert float(pose_bath["focal_mm"]) >= 29.0
    assert float(pose_bath["shift_y"]) == -0.08
    assert not Polygon(bath_poly).contains(Point(float(pose_bath["eye_m"][0]) * 1000.0, float(pose_bath["eye_m"][1]) * 1000.0))
    van_it = next(it for it in scene.items if it.id == "van_01")
    shw_it = next(it for it in scene.items if it.id == "shw_01")
    bath_los = LineString([(float(pose_bath["eye_m"][0]) * 1000.0, float(pose_bath["eye_m"][1]) * 1000.0), (van_it.computed_transform.x_mm, van_it.computed_transform.y_mm)])  # type: ignore[union-attr]
    assert not bath_los.intersects(item_polygon(shw_it).buffer(-35.0)), "Bathroom camera must not shoot through shower mullions to vanity"

    pose_study = compute_camera_pose(scene, "r_study")
    assert float(pose_study["clip_start"]) > 0.5
    assert float(pose_study["focal_mm"]) >= 29.0

    suite_dir = tmp_path / "suite_round2"
    s_res = run_render_suite(state_path, suite_dir, stage="pbr", samples=8, script_only=True)
    assert s_res["ok"] is True
    job = json.loads(Path(str(s_res["job_json"])).read_text(encoding="utf-8"))
    assert int(job["bath_washer_count"]) >= 2
    assert len(job["fireplace_lights_m"]) == 0
    assert len(hs["fused_counters"]) == 1 and set(hs["fused_counters"][0]["item_ids"]) == {"lcab_a", "lcab_b"}  # type: ignore[index]

    blender_bin = find_blender_binary()
    if blender_bin is None:
        return

    blender_src = REPO_ROOT / "src" / "hd" / "blender"
    resolved_json = suite_dir / "scene.resolved.json"
    probe_blend = tmp_path / "round2_probe.blend"
    probe_code = f"""
import json, sys
from pathlib import Path
sys.path.insert(0, {str(blender_src)!r})
import bmesh, bpy, bpy_runner, bpy_suite_render

bpy_runner.run_build(Path({str(resolved_json)!r}), Path({str(probe_blend)!r}))

van = bpy.data.objects.get("VanCntMono_van_01")
kit = bpy.data.objects.get("KitCntMono_kit_sink")
fused_cnts = [o.name for o in bpy.data.objects if o.name.startswith("CounterMono_")]
flames = [o for o in bpy.data.objects if o.name.startswith("FireFlame_")]
ember = bpy.data.objects.get("FireEmberBed_fp_01")
legacy_four = [o.name for o in bpy.data.objects if o.name.startswith(("VanCntFront_", "VanCntBack_", "VanCntLeft_", "VanCntRight_", "KitCntFront_", "KitCntBack_", "KitCntLeft_", "KitCntRight_"))]

van_manifold = False
van_top_seam_faces = -1
if van is not None:
    bm = bmesh.new()
    bm.from_mesh(van.data)
    van_manifold = len(bm.verts) == 16 and len(bm.faces) == 16 and all(e.is_manifold for e in bm.edges)
    bm.free()

    dg = bpy.context.evaluated_depsgraph_get()
    ev_mesh = van.evaluated_get(dg).to_mesh()
    z_max = max(v.co.z for v in ev_mesh.vertices)
    # Count flat top faces vs any internal diagonal/orthogonal seam strips across top surface
    top_flat = [p for p in ev_mesh.polygons if p.normal.z > 0.999 and abs(p.center.z - z_max) < 1e-4]
    van_top_seam_faces = 0 if len(top_flat) == 4 else len(top_flat)
    van.evaluated_get(dg).to_mesh_clear()

scn = bpy.context.scene
col = bpy_suite_render._reset_light_collection(scn)
bpy_suite_render._spawn_gobo_canopies(col, {job["window_portals"]!r})
gobos = [o for o in col.objects if o.name.startswith("GoboCanopy_")]
gobo_shadow_only = bool(gobos) and all(
    (not o.visible_camera) and (not o.visible_diffuse) and (not o.visible_glossy)
    and (not o.visible_transmission) and o.visible_shadow
    for o in gobos
)

print("ROUND2_PROBE=" + json.dumps({{
    "has_coffer_pocket": "Ceiling_r_living_PocketTop" in bpy.data.objects and "Ceiling_r_living_PocketLip" in bpy.data.objects,
    "has_flat_pocket": "Ceiling_r_study_PocketTop" in bpy.data.objects and "Ceiling_r_study_PocketLip" in bpy.data.objects,
    "has_foundation_plinth": "FoundationPlinth" in bpy.data.objects,
    "pocket_cap_mat": bpy.data.objects["Ceiling_r_living_PocketTop"].data.materials[0].name if "Ceiling_r_living_PocketTop" in bpy.data.objects else "",
    "has_van_mono": van is not None,
    "has_kit_mono": kit is not None,
    "fused_cnt_count": len(fused_cnts),
    "flame_count": len(flames),
    "flame_no_shadow": bool(flames) and all((not o.visible_shadow) and any("FireFlameMat" in m.name for m in o.data.materials if m) for o in flames),
    "has_ember": ember is not None,
    "legacy_four": legacy_four,
    "van_manifold": van_manifold,
    "van_top_seam_faces": van_top_seam_faces,
    "gobo_count": len(gobos),
    "gobo_shadow_only": gobo_shadow_only,
}}))
"""
    proc = subprocess.run(
        [blender_bin, "-b", "--factory-startup", "--python-exit-code", "1", "--python-expr", probe_code],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    assert proc.returncode == 0, f"Round 2 probe failed:\\n{proc.stdout}\\n{proc.stderr}"
    line = next(ln for ln in proc.stdout.splitlines() if ln.startswith("ROUND2_PROBE="))
    info = json.loads(line.split("=", 1)[1])
    assert info["has_coffer_pocket"] is True
    assert info["has_flat_pocket"] is True
    assert info["has_foundation_plinth"] is True
    assert info["pocket_cap_mat"] == "WallCapMat"
    assert info["has_van_mono"] is True and info["has_kit_mono"] is True
    assert info["fused_cnt_count"] == 1
    assert info["flame_count"] >= 1 and info["flame_no_shadow"] is True and info["has_ember"] is True
    assert info["legacy_four"] == []
    assert info["van_manifold"] is True
    assert info["van_top_seam_faces"] == 0
    assert info["gobo_count"] >= 2
    assert info["gobo_shadow_only"] is True


def test_fast_workbench_clay_and_anticurtain_narrow_cameras(tmp_path: Path) -> None:
    import math

    suite_src = (REPO_ROOT / "src" / "hd" / "blender" / "bpy_suite_render.py").read_text(encoding="utf-8")
    assert "PURE_CLAY_COLORS" in suite_src
    assert 'job.get("clay_engine", "workbench")' in suite_src
    assert "_configure_workbench_cutaway(scene, pure_clay=True)" in suite_src

    base_dir, var_dir = tmp_path / "base", tmp_path / "variants" / "v1"
    base_dir.mkdir(parents=True)
    var_dir.mkdir(parents=True)
    base = {
        "schema_version": "1.0",
        "unit": "mm",
        "outer_boundary": [[0.0, 0.0], [5000.0, 0.0], [5000.0, 4200.0], [0.0, 4200.0]],
        "walls": [
            {"id": "w_s", "start": [100.0, 100.0], "end": [4900.0, 100.0], "thickness_mm": 200.0, "load_bearing": True},
            {"id": "w_e", "start": [4900.0, 100.0], "end": [4900.0, 4100.0], "thickness_mm": 200.0, "load_bearing": True},
            {"id": "w_n", "start": [4900.0, 4100.0], "end": [100.0, 4100.0], "thickness_mm": 200.0, "load_bearing": True},
            {"id": "w_w", "start": [100.0, 4100.0], "end": [100.0, 100.0], "thickness_mm": 200.0, "load_bearing": True},
            {"id": "w_mid", "start": [100.0, 1500.0], "end": [4900.0, 1500.0], "thickness_mm": 120.0, "load_bearing": False},
        ],
        "openings": [
            {"id": "win_s", "kind": "window", "wall_id": "w_s", "offset_mm": 400.0, "width_mm": 3800.0, "height_mm": 1800.0, "sill_mm": 400.0},
            {"id": "sd_mid", "kind": "sliding_door", "wall_id": "w_mid", "offset_mm": 800.0, "width_mm": 2600.0, "height_mm": 2200.0, "sill_mm": 0.0},
        ],
        "rooms": [
            {"id": "r_balc", "name": "南阳台", "polygon": [[200.0, 200.0], [4800.0, 200.0], [4800.0, 1440.0], [200.0, 1440.0]]},
            {"id": "r_bed", "name": "次卧", "polygon": [[200.0, 1560.0], [4800.0, 1560.0], [4800.0, 4000.0], [200.0, 4000.0]]},
        ],
    }
    (base_dir / "base_shell.json").write_text(json.dumps(base), encoding="utf-8")
    sp = var_dir / "state.json"
    sp.write_text(json.dumps({
        "schema_version": "1.0",
        "variant_id": "v1",
        "base_shell_path": "../../base/base_shell.json",
        "items": [
            {"id": "laundry_cab", "name": "阳台洗烘柜", "category": "cabinet", "room_id": "r_balc", "size_mm": [1100.0, 620.0, 2400.0], "placement": {"mode": "against_wall", "wall_id": "w_w", "align": "start", "offset_mm": 200.0}},
            {"id": "bed_01", "name": "1.5m床", "category": "bed", "room_id": "r_bed", "size_mm": [1500.0, 2000.0, 900.0], "placement": {"mode": "against_wall", "wall_id": "w_n", "align": "center"}},
            {"id": "curt_s", "name": "窗帘", "category": "other", "symbol": "curtain", "room_id": "r_bed", "size_mm": [2600.0, 150.0, 2600.0], "placement": {"mode": "against_wall", "wall_id": "w_mid", "align": "center"}},
        ],
    }), encoding="utf-8")

    scene = solve_scene(load_scene(sp))
    # 1. Elongated narrow balcony must aim along its long X-axis
    p_balc = compute_camera_pose(scene, "r_balc")
    assert abs(math.cos(math.radians(float(p_balc["azimuth_deg"])))) >= 0.70

    # 2. Bedroom camera must NOT back outside the south sliding-door / curtain wall (y < 1560)
    p_bed = compute_camera_pose(scene, "r_bed")
    assert float(p_bed["eye_m"][1]) * 1000.0 >= 1560.0




