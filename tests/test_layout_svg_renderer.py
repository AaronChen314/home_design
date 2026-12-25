"""Unit tests for upgraded 2D layout SVG renderer (walls, openings, polylabel)."""

from __future__ import annotations

import json
import re
import shutil
from pathlib import Path

from shapely.geometry import Point, Polygon

from hd.spatial.geom import door_swing_polygon, item_polygon
from hd.spatial.solver import load_scene, solve_scene
from hd.spatial.validator import run_solve_check


def test_layout_svg_white_bg_fused_walls_cad_openings_and_polylabel(tmp_path: Path) -> None:
    base_dir = tmp_path / "base"
    var_dir = tmp_path / "variants" / "v1"
    base_dir.mkdir(parents=True)
    var_dir.mkdir(parents=True)

    # Compact bathroom (2000x2600 interior) + angled 3-segment bay window wall
    base = {
        "schema_version": "1.0",
        "unit": "mm",
        "outer_boundary": [[0.0, 0.0], [4200.0, 0.0], [4200.0, 3200.0], [0.0, 3200.0]],
        "walls": [
            {"id": "w_s", "start": [100.0, 100.0], "end": [2200.0, 100.0], "thickness_mm": 200.0, "load_bearing": True},
            {"id": "w_bay1", "start": [2200.0, 100.0], "end": [2900.0, 400.0], "thickness_mm": 200.0, "load_bearing": True},
            {"id": "w_bay2", "start": [2900.0, 400.0], "end": [4100.0, 400.0], "thickness_mm": 200.0, "load_bearing": True},
            {"id": "w_e", "start": [4100.0, 400.0], "end": [4100.0, 3100.0], "thickness_mm": 200.0, "load_bearing": True},
            {"id": "w_n", "start": [4100.0, 3100.0], "end": [100.0, 3100.0], "thickness_mm": 200.0, "load_bearing": True},
            {"id": "w_w", "start": [100.0, 3100.0], "end": [100.0, 100.0], "thickness_mm": 200.0, "load_bearing": True},
            {"id": "w_bath", "start": [2200.0, 100.0], "end": [2200.0, 3100.0], "thickness_mm": 120.0, "load_bearing": False},
        ],
        "openings": [
            {"id": "op_bath_door", "kind": "door", "wall_id": "w_bath", "offset_mm": 300.0, "width_mm": 800.0, "height_mm": 2100.0, "swing": "in_left"},
            {"id": "op_bay_win", "kind": "window", "wall_id": "w_bay2", "offset_mm": 100.0, "width_mm": 900.0, "height_mm": 1500.0, "sill_mm": 500.0},
            {"id": "op_arch", "kind": "arch", "wall_id": "w_bath", "offset_mm": 1800.0, "width_mm": 800.0, "height_mm": 2200.0, "swing": "none"},
        ],
        "fixed_obstacles": [
            {"id": "obs_pipe", "kind": "pipe", "room_id": "r_bath", "center": [375.0, 2825.0], "width_mm": 350.0, "depth_mm": 350.0}
        ],
        "rooms": [
            {"id": "r_bath", "name": "主卫", "polygon": [[200.0, 200.0], [2140.0, 200.0], [2140.0, 3000.0], [200.0, 3000.0]]},
            {"id": "r_hall", "name": "过厅", "polygon": [[2260.0, 500.0], [4000.0, 500.0], [4000.0, 3000.0], [2260.0, 3000.0]]},
        ],
    }
    (base_dir / "base_shell.json").write_text(json.dumps(base), encoding="utf-8")

    state = {
        "schema_version": "1.0",
        "variant_id": "v1",
        "base_shell_path": "../../base/base_shell.json",
        "items": [
            {
                "id": "vanity_01",
                "name": "洗手台",
                "category": "sanitary",
                "room_id": "r_bath",
                "size_mm": [900.0, 500.0, 850.0],
                "placement": {"mode": "against_wall", "wall_id": "w_w", "align": "end", "offset_mm": 300.0},
            }
        ],
    }
    state_path = var_dir / "state.json"
    state_path.write_text(json.dumps(state), encoding="utf-8")

    report = run_solve_check(state_path)
    svg_path = Path(report.layout_svg_path)
    svg_text = svg_path.read_text(encoding="utf-8")

    # 1. Explicit white background rect as first child of <svg>
    lines = svg_text.splitlines()
    assert lines[0].startswith("<svg ")
    assert 'fill="#FFFFFF"/>' in lines[1] and lines[1].startswith("<rect ")

    # 2. Fused wall group <path> with fill-rule="evenodd" (single seamless path for connected load-bearing + bay walls)
    assert '<path id="walls_bearing_1"' in svg_text
    assert 'fill-rule="evenodd"' in svg_text

    # 3. Standard CAD fused mitered window, door leaf + dashed arc, and arch symbols
    assert 'id="windows_frame_200_1"' in svg_text and 'id="windows_glass_200_1"' in svg_text
    assert 'fill="#E0F2FE" stroke="#0284C7" stroke-width="11" fill-rule="evenodd"' in svg_text
    assert 'id="swing_op_bath_door_fill"' in svg_text
    assert 'id="door_leaf_op_bath_door"' in svg_text and 'stroke-width="34"' in svg_text
    assert '<polyline id="swing_op_bath_door_arc"' in svg_text
    assert 'id="op_arch_gap"' in svg_text and 'stroke="#64748B"' in svg_text
    assert 'id="obs_pipe"' in svg_text and '<line x1="200.0" y1="200.0" x2="550.0" y2="550.0" stroke="#0F172A" stroke-width="14"/>' in svg_text

    # 4. Polylabel two-line room label placed outside door swing & vanity
    m = re.search(
        r'<text x="([^"]+)" y="([^"]+)"[^>]*font-size="([^"]+)"[^>]*>'
        r'<tspan[^>]*>主卫</tspan><tspan[^>]*>\(([\d.]+)m²\)</tspan></text>',
        svg_text,
    )
    assert m is not None
    lx_svg = float(m.group(1))
    ly_svg = float(m.group(2)) + float(m.group(3)) * 0.25
    # sy(y) = max_y - (y - min_y) with min_y=0.0, max_y=3200.0 => y = 3200.0 - ly_svg
    pt = Point(lx_svg, 3200.0 - ly_svg)
    scene = solve_scene(load_scene(state_path))
    bath_wall = next(w for w in scene.active_walls if w.id == "w_bath")
    door_op = next(op for op in scene.active_openings if op.id == "op_bath_door")
    swing_poly = door_swing_polygon(door_op, bath_wall)
    vanity_poly = item_polygon(scene.items[0])
    bath_poly = Polygon(scene.rooms[0].polygon)
    assert bath_poly.contains(pt)
    assert swing_poly is not None and not swing_poly.contains(pt)
    assert not vanity_poly.contains(pt)

    if shutil.which("rsvg-convert"):
        png_path = svg_path.with_suffix(".png")
        assert png_path.exists() and png_path.stat().st_size > 1000


def test_layout_svg_professional_furniture_symbols(tmp_path: Path) -> None:
    base_dir = tmp_path / "base"
    var_dir = tmp_path / "variants" / "v1"
    base_dir.mkdir(parents=True)
    var_dir.mkdir(parents=True)

    base = {
        "schema_version": "1.0",
        "unit": "mm",
        "outer_boundary": [[0.0, 0.0], [10000.0, 0.0], [10000.0, 7000.0], [0.0, 7000.0]],
        "walls": [
            {"id": "w_s", "start": [100.0, 100.0], "end": [9900.0, 100.0], "thickness_mm": 200.0, "load_bearing": True},
            {"id": "w_e", "start": [9900.0, 100.0], "end": [9900.0, 6900.0], "thickness_mm": 200.0, "load_bearing": True},
            {"id": "w_n", "start": [9900.0, 6900.0], "end": [100.0, 6900.0], "thickness_mm": 200.0, "load_bearing": True},
            {"id": "w_w", "start": [100.0, 6900.0], "end": [100.0, 100.0], "thickness_mm": 200.0, "load_bearing": True},
        ],
        "openings": [],
        "fixed_obstacles": [],
        "rooms": [
            {"id": "r1", "name": "客厅", "polygon": [[200.0, 200.0], [9800.0, 200.0], [9800.0, 6800.0], [200.0, 6800.0]]}
        ],
    }
    (base_dir / "base_shell.json").write_text(json.dumps(base), encoding="utf-8")

    state = {
        "schema_version": "1.0",
        "variant_id": "v1",
        "base_shell_path": "../../base/base_shell.json",
        "items": [
            {"id": "bed1", "name": "床", "category": "bed", "room_id": "r1", "size_mm": [1800.0, 2100.0, 1000.0], "placement": {"mode": "against_wall", "wall_id": "w_n", "align": "center", "offset_mm": -1200.0}},
            {"id": "sofa1", "name": "沙发", "category": "sofa", "room_id": "r1", "size_mm": [2400.0, 950.0, 820.0], "placement": {"mode": "against_wall", "wall_id": "w_w", "align": "end", "offset_mm": 1200.0}},
            {"id": "cab1", "name": "衣柜", "category": "wardrobe", "room_id": "r1", "size_mm": [2000.0, 600.0, 2400.0], "placement": {"mode": "against_wall", "wall_id": "w_e", "align": "center"}},
            {"id": "tea1", "name": "圆茶桌", "category": "table", "shape": "circle", "group_id": "tea", "room_id": "r1", "size_mm": [1000.0, 1000.0, 740.0], "placement": {"mode": "center"}},
            {"id": "chair1", "name": "茶椅", "category": "chair", "group_id": "tea", "room_id": "r1", "size_mm": [520.0, 520.0, 800.0], "placement": {"mode": "in_front_of", "target_item_id": "tea1", "gap_mm": 100.0, "rot_deg": 180.0}},
            {"id": "san1", "name": "台盆", "category": "sanitary", "room_id": "r1", "size_mm": [800.0, 500.0, 850.0], "placement": {"mode": "against_wall", "wall_id": "w_s", "align": "start", "offset_mm": 400.0}},
            {"id": "app1", "name": "冰箱", "category": "appliance", "room_id": "r1", "size_mm": [800.0, 700.0, 1900.0], "placement": {"mode": "against_wall", "wall_id": "w_s", "align": "end", "offset_mm": 400.0}},
        ],
    }
    state_path = var_dir / "state.json"
    state_path.write_text(json.dumps(state), encoding="utf-8")

    report = run_solve_check(state_path)
    assert report.ok, f"Unexpected issues: {[i.model_dump() for i in report.issues]}"
    svg_text = Path(report.layout_svg_path).read_text(encoding="utf-8")

    # Verify each distinct symbol marker
    assert '<circle cx="0" cy="0" r="500.0"' in svg_text and "⌀1000" in svg_text  # circle table
    assert 'id="item_bed1"' in svg_text and 'stroke-dasharray="60,40"' in svg_text  # bed blanket fold + pillows
    assert 'id="item_sofa1"' in svg_text and "<polyline points=" in svg_text  # sofa U-frame
    assert 'id="item_cab1"' in svg_text and 'stroke-dasharray="45,30"' in svg_text  # wardrobe rod & hangers
    assert 'id="item_chair1"' in svg_text and 'rx="45"' in svg_text  # chair rounded seat + curved back
    assert "#ECFEFF" in svg_text  # sanitary tint
    assert "#E2E8F0" in svg_text  # appliance tint


def test_layout_svg_l_corner_window_and_sliding_door(tmp_path: Path) -> None:
    base_dir = tmp_path / "base"
    var_dir = tmp_path / "variants" / "v1"
    base_dir.mkdir(parents=True)
    var_dir.mkdir(parents=True)

    base = {
        "schema_version": "1.0",
        "unit": "mm",
        "outer_boundary": [[0.0, 0.0], [6000.0, 0.0], [6000.0, 5000.0], [0.0, 5000.0]],
        "walls": [
            {"id": "w_s", "start": [100.0, 100.0], "end": [5900.0, 100.0], "thickness_mm": 200.0, "load_bearing": True},
            {"id": "w_e", "start": [5900.0, 100.0], "end": [5900.0, 4900.0], "thickness_mm": 200.0, "load_bearing": True},
            {"id": "w_n", "start": [5900.0, 4900.0], "end": [100.0, 4900.0], "thickness_mm": 200.0, "load_bearing": True},
            {"id": "w_w", "start": [100.0, 4900.0], "end": [100.0, 100.0], "thickness_mm": 200.0, "load_bearing": True},
        ],
        "openings": [
            # Two connected windows meeting at NE corner (5900, 4900) => must fuse into 1 mitered path
            {"id": "op_win_e", "kind": "window", "wall_id": "w_e", "offset_mm": 2800.0, "width_mm": 2000.0, "height_mm": 1500.0, "sill_mm": 500.0},
            {"id": "op_win_n", "kind": "window", "wall_id": "w_n", "offset_mm": 0.0, "width_mm": 2200.0, "height_mm": 1500.0, "sill_mm": 500.0},
            # Double-track sliding door
            {"id": "op_slide", "kind": "sliding_door", "wall_id": "w_s", "offset_mm": 1500.0, "width_mm": 1800.0, "height_mm": 2100.0},
        ],
        "fixed_obstacles": [],
        "rooms": [
            {"id": "r1", "name": "客厅", "polygon": [[200.0, 200.0], [5800.0, 200.0], [5800.0, 4800.0], [200.0, 4800.0]]}
        ],
    }
    (base_dir / "base_shell.json").write_text(json.dumps(base), encoding="utf-8")
    state_path = var_dir / "state.json"
    state_path.write_text(
        json.dumps({"schema_version": "1.0", "variant_id": "v1", "base_shell_path": "../../base/base_shell.json", "items": []}),
        encoding="utf-8",
    )

    report = run_solve_check(state_path)
    assert report.ok
    svg_text = Path(report.layout_svg_path).read_text(encoding="utf-8")

    # Connected L-corner windows fused into exactly ONE frame path and ONE glass path
    assert svg_text.count('id="windows_frame_200_') == 1
    assert svg_text.count('id="windows_glass_200_') == 1
    # Double-track sliding door frame + 2 offset leaves
    assert 'id="op_slide_frame"' in svg_text
    assert 'id="op_slide_leaf1"' in svg_text and 'id="op_slide_leaf2"' in svg_text


def test_cad_item_symbols_all_subtypes_and_overlay_mode() -> None:
    from hd.dwg.item_symbols import render_item_symbol
    from hd.schema import PlacementSpec, SceneItem, Transform3D

    sy = lambda y: 5000.0 - y  # noqa: E731
    sx = lambda x: x + 1000.0  # noqa: E731

    def _item(iid: str, name: str, cat: str, size: tuple[float, float, float]) -> SceneItem:
        return SceneItem(
            id=iid, name=name, category=cat, room_id="r1", size_mm=size,
            placement=PlacementSpec(mode="center"),
            computed_transform=Transform3D(x_mm=500.0, y_mm=600.0, rot_deg=0.0),
        )

    ward = "\n".join(render_item_symbol(_item("w1", "主卧衣柜", "wardrobe", (2400, 600, 2400)), False, sy))
    assert ward.count("<line ") >= 10  # longitudinal rod + hanger lines + door line

    sink = "\n".join(render_item_symbol(_item("c1", "厨房水槽柜", "cabinet", (1200, 600, 850)), False, sy))
    assert 'rx="45"' in sink and 'r="22"' in sink  # sink basin + drain

    stove = "\n".join(render_item_symbol(_item("c2", "灶台柜", "cabinet", (1200, 600, 850)), False, sy))
    assert stove.count("<circle ") == 4  # 2 concentric burners * 2

    low_cab = "\n".join(render_item_symbol(_item("c3", "电视柜", "cabinet", (2000, 400, 500)), False, sy))
    tall_cab = "\n".join(render_item_symbol(_item("c4", "玄关高柜", "cabinet", (1600, 450, 2400)), False, sy))
    wall_cab = "\n".join(render_item_symbol(SceneItem(
        id="c5", name="厨房东吊柜", category="cabinet", room_id="r1", size_mm=(1200, 350, 850),
        symbol="wall_cabinet", placement=PlacementSpec(mode="center"),
        computed_transform=Transform3D(x_mm=500.0, y_mm=600.0, z_mm=1550.0, rot_deg=0.0),
    ), False, sy))
    assert low_cab.count('stroke-dasharray="55,35"') == 1
    assert tall_cab.count('stroke-dasharray="55,35"') == 2
    assert 'stroke="#C2410C"' in wall_cab and 'stroke-dasharray="48,26"' in wall_cab and "translate(0.0,77.0)" in wall_cab

    wc = "\n".join(render_item_symbol(_item("s1", "智能马桶", "sanitary", (450, 700, 780)), False, sy))
    shower = "\n".join(render_item_symbol(_item("s2", "淋浴区", "sanitary", (1000, 1000, 2200)), False, sy))
    assert "<ellipse " in wc and "A " in wc
    assert 'r="28"' in shower and 'r="78"' in shower and "A 560 560" in shower

    washer = "\n".join(render_item_symbol(_item("a1", "洗烘机", "appliance", (600, 600, 850)), False, sy))
    fridge = "\n".join(render_item_symbol(_item("a2", "双门冰箱", "appliance", (850, 700, 1900)), False, sy))
    assert 'stroke-dasharray="45,30"' in washer and "<circle " in washer
    assert fridge.count('stroke-dasharray="55,35"') == 2

    tatami = "\n".join(render_item_symbol(_item("b1", "书房榻榻米", "bed", (2000, 1800, 400)), False, sy))
    assert 'rx="40"' not in tatami and tatami.count('stroke-dasharray="55,35"') == 2

    bench = "\n".join(render_item_symbol(_item("sf1", "床尾凳", "sofa", (1400, 420, 450)), False, sy))
    sofa3 = "\n".join(render_item_symbol(_item("sf2", "三人沙发", "sofa", (2400, 950, 820)), False, sy))
    screen = "\n".join(render_item_symbol(_item("sc1", "玄关屏风", "other", (1600, 100, 2000)), False, sy))
    assert "<polyline " not in bench
    assert sofa3.count("<line ") == 2  # 3-seat cushion dividers
    assert "<polyline " in screen  # 6-fold zig-zag

    ovl = "\n".join(render_item_symbol(_item("sf_ovl", "三人沙发", "sofa", (2400, 950, 820)), False, sy, sx=sx, overlay_mode=True))
    assert 'translate(1500.0,4400.0)' in ovl
    assert 'fill="#F59E0B" fill-opacity="0.22"' in ovl
    assert 'stroke="#FDE047" stroke-opacity="0.92"' in ovl
    assert 'fill="#FEF08A"' in ovl


def test_fused_countertops_showers_sills_curtains_and_feature_wall() -> None:
    from hd.dwg.item_symbols import render_fused_countertops, render_item_symbol
    from hd.schema import PlacementSpec, SceneItem, Transform3D

    sy = lambda y: 5000.0 - y  # noqa: E731
    sx = lambda x: x + 200.0  # noqa: E731

    def _mk(iid: str, name: str, cat: str, size: tuple[float, float, float], x: float, y: float, *, gid: str | None = None, aid: str | None = None) -> SceneItem:
        return SceneItem(
            id=iid, name=name, category=cat, room_id="r1", size_mm=size, group_id=gid, asset_id=aid,
            placement=PlacementSpec(mode="center"), computed_transform=Transform3D(x_mm=x, y_mm=y, rot_deg=0.0),
        )

    c_sink = _mk("ck1", "水槽操作台", "cabinet", (1200, 600, 850), 1000.0, 1000.0, gid="kitchen_counter")
    c_corner = _mk("ck2", "L型转角", "cabinet", (550, 550, 850), 1875.0, 1025.0, gid="kitchen_counter")
    c_hob = _mk("ck3", "燃气灶台", "cabinet", (1000, 600, 850), 1875.0, 1600.0, gid="kitchen_counter")
    paths, fused_ids = render_fused_countertops([c_sink, c_corner, c_hob], set(), sy, sx=sx, overlay_mode=False)
    assert len(paths) == 1 and 'id="fused_kitchen_counter_1"' in paths[0]
    assert fused_ids == {"ck1", "ck2", "ck3"}

    corner_sup = "\n".join(render_item_symbol(c_corner, False, sy, sx=sx, suppress_rect=True))
    assert "<rect " not in corner_sup and "L型转角" not in corner_sup  # suppressed outer border & filler label
    sink_sup = "\n".join(render_item_symbol(c_sink, False, sy, sx=sx, suppress_rect=True))
    assert 'rx="45"' in sink_sup and 'width="1200.0"' not in sink_sup  # keeps sink symbol without outer box border

    fw = "\n".join(render_item_symbol(_mk("fw1", "客厅背景墙", "other", (2400, 120, 2600), 500, 500), False, sy))
    assert "#FDE68A" in fw and "#92400E" in fw and fw.count("<line ") >= 10
    sill = "\n".join(render_item_symbol(_mk("sl1", "主卧飘窗", "other", (2200, 220, 500), 500, 500), False, sy))
    assert "#F1F5F9" in sill and "2200x220" not in sill  # narrow sill skips 2nd dim line
    curt = "\n".join(render_item_symbol(_mk("ct1", "客厅窗帘", "other", (2600, 120, 2600), 500, 500), False, sy))
    assert "#EDE9FE" in curt and " Q " in curt and "客厅窗帘" not in curt  # narrow drape wave without clutter label

    sh_l = "\n".join(render_item_symbol(_mk("sh1", "淋浴房", "sanitary", (1000, 1000, 2100), 500, 500, aid="l_left_head_r"), False, sy))
    sh_a = "\n".join(render_item_symbol(_mk("sh2", "弧形淋浴", "sanitary", (1000, 1000, 2100), 500, 500, aid="arc_head_l"), False, sy))
    assert "A 520 520" in sh_l and 'cx="290.0"' in sh_l
    assert " Q " in sh_a and 'cx="-290.0"' in sh_a


def test_polygon_mm_wedge_walls_feature_slats_and_exporters(tmp_path: Path) -> None:
    from hd.dwg.item_symbols import render_item_symbol
    from hd.exporters.to_dwg import export_layered_dxf
    from hd.exporters.to_skp import export_skp_bridge
    from hd.schema import PlacementSpec, SceneItem, Transform3D

    sy = lambda y: 5000.0 - y  # noqa: E731
    # Trapezoidal slatted headboard feature wall (slanted north edge from y=2200 down to y=2050)
    wedge_fw = SceneItem(
        id="fw_trap", name="主卧背景墙", category="other", room_id="r1", size_mm=(1600.0, 200.0, 2800.0),
        placement=PlacementSpec(mode="absolute", position_mm=(1800.0, 2000.0, 0.0), rot_deg=180.0),
        computed_transform=Transform3D(x_mm=1800.0, y_mm=2000.0, rot_deg=180.0),
        polygon_mm=[(1000.0, 1900.0), (2600.0, 1900.0), (2600.0, 2050.0), (1000.0, 2200.0)],
    )
    svg_fw = "\n".join(render_item_symbol(wedge_fw, False, sy))
    assert "<polygon points=" in svg_fw and svg_fw.count("<line ") >= 8
    # Slanted edge cuts shorter right-side slat than left-side slat
    y2_vals = [float(m) for m in re.findall(r'y2="([^"]+)"', svg_fw)]
    assert y2_vals[0] != y2_vals[-1]

    # Thin triangular cabinet filler must render polygon without text clutter
    thin_tri = SceneItem(
        id="fill_tri", name="衣柜北找平封板", category="cabinet", room_id="r1", size_mm=(1800.0, 110.0, 2400.0),
        placement=PlacementSpec(mode="absolute", position_mm=(1900.0, 1950.0, 0.0)),
        computed_transform=Transform3D(x_mm=1900.0, y_mm=1950.0, rot_deg=0.0),
        polygon_mm=[(1000.0, 1900.0), (2800.0, 1900.0), (1000.0, 2010.0)],
    )
    svg_tri = "\n".join(render_item_symbol(thin_tri, False, sy))
    assert "<polygon points=" in svg_tri and "衣柜北找平封板" not in svg_tri

    # Full solve_check + exporters on Wall.polygon_mm + SceneItem.polygon_mm
    base_dir, var_dir = tmp_path / "base", tmp_path / "variants" / "v1"
    base_dir.mkdir(parents=True)
    var_dir.mkdir(parents=True)
    base = {
        "schema_version": "1.0", "unit": "mm",
        "outer_boundary": [[0.0, 0.0], [4000.0, 0.0], [4000.0, 3000.0], [0.0, 3000.0]],
        "walls": [
            {"id": "w_wedge", "start": [200.0, 2800.0], "end": [3800.0, 2600.0], "thickness_mm": 200.0, "load_bearing": True,
             "polygon_mm": [[200.0, 2700.0], [3800.0, 2500.0], [3800.0, 2900.0], [200.0, 2900.0]]},
            {"id": "w_s", "start": [100.0, 100.0], "end": [3900.0, 100.0], "thickness_mm": 200.0, "load_bearing": True},
        ],
        "openings": [], "fixed_obstacles": [],
        "rooms": [{"id": "r1", "name": "主卧", "polygon": [[200.0, 200.0], [3800.0, 200.0], [3800.0, 2480.0], [200.0, 2680.0]]}],
    }
    (base_dir / "base_shell.json").write_text(json.dumps(base), encoding="utf-8")
    state = {
        "schema_version": "1.0", "variant_id": "v1", "base_shell_path": "../../base/base_shell.json",
        "items": [wedge_fw.model_dump(mode="json"), thin_tri.model_dump(mode="json")],
    }
    sp = var_dir / "state.json"
    sp.write_text(json.dumps(state), encoding="utf-8")
    scene = solve_scene(load_scene(sp))
    assert export_layered_dxf(scene, tmp_path / "exp_dxf")["dxf_path"]
    assert export_skp_bridge(scene, tmp_path / "exp_skp")["quad_component_count"] >= 2


def test_explicit_item_symbol_and_open_shelf() -> None:
    from hd.dwg.item_symbols import render_item_symbol
    from hd.schema import CabinetLOD200, PlacementSpec, SceneItem, Transform3D

    sy = lambda y: 5000.0 - y  # noqa: E731
    # Generic English/plain names driven strictly by explicit `symbol` + `front_style`
    shelf = SceneItem(
        id="bk1", name="Shelf A", symbol="open_shelf", category="cabinet", room_id="r1",
        size_mm=(1600.0, 380.0, 2200.0), lod200=CabinetLOD200(front_style="open_shelf"),
        placement=PlacementSpec(mode="center"), computed_transform=Transform3D(x_mm=1000.0, y_mm=1000.0),
    )
    svg_sh = "\n".join(render_item_symbol(shelf, False, sy))
    assert 'stroke-dasharray="35,25"' in svg_sh and svg_sh.count("<line ") >= 3

    curt = SceneItem(
        id="c_sym", name="Drape", symbol="sheer", category="other", room_id="r1",
        size_mm=(2000.0, 100.0, 2400.0), placement=PlacementSpec(mode="center"),
        computed_transform=Transform3D(x_mm=1000.0, y_mm=1000.0),
    )
    svg_cu = "\n".join(render_item_symbol(curt, False, sy))
    assert "#EDE9FE" in svg_cu and " Q " in svg_cu and "Drape" not in svg_cu

    shw = SceneItem(
        id="sh_sym", name="Zone", symbol="shower_l", category="sanitary", room_id="r1",
        size_mm=(1000.0, 1000.0, 2100.0), placement=PlacementSpec(mode="center"),
        computed_transform=Transform3D(x_mm=1000.0, y_mm=1000.0),
    )
    svg_sw = "\n".join(render_item_symbol(shw, False, sy))
    assert "A 520 520" in svg_sw and 'r="78"' in svg_sw


def test_folding_door_4panel_center_sliding_and_no_demolished_red_dashes(tmp_path: Path) -> None:
    """Layout SVG renders folding doors, 4-panel center-open sliders, and omits demolished wall red dashes."""
    base_dir = tmp_path / "base"
    var_dir = tmp_path / "variants" / "v1"
    base_dir.mkdir(parents=True)
    var_dir.mkdir(parents=True)
    base = {
        "schema_version": "1.0",
        "unit": "mm",
        "outer_boundary": [[0.0, 0.0], [5000.0, 0.0], [5000.0, 4000.0], [0.0, 4000.0]],
        "walls": [
            {"id": "w_s", "start": [100.0, 100.0], "end": [4900.0, 100.0], "thickness_mm": 200.0, "load_bearing": True},
            {"id": "w_e", "start": [4900.0, 100.0], "end": [4900.0, 3900.0], "thickness_mm": 200.0, "load_bearing": True},
            {"id": "w_n", "start": [4900.0, 3900.0], "end": [100.0, 3900.0], "thickness_mm": 200.0, "load_bearing": True},
            {"id": "w_w", "start": [100.0, 3900.0], "end": [100.0, 100.0], "thickness_mm": 200.0, "load_bearing": True},
            {"id": "w_old", "start": [2500.0, 200.0], "end": [2500.0, 3800.0], "thickness_mm": 120.0, "load_bearing": False},
        ],
        "openings": [],
        "fixed_obstacles": [],
        "rooms": [{"id": "r1", "name": "客厅", "polygon": [[200.0, 200.0], [4800.0, 200.0], [4800.0, 3800.0], [200.0, 3800.0]]}],
    }
    (base_dir / "base_shell.json").write_text(json.dumps(base), encoding="utf-8")
    state = {
        "schema_version": "1.0",
        "variant_id": "v1",
        "base_shell_path": "../../base/base_shell.json",
        "demolished_wall_ids": ["w_old"],
        "new_walls": [
            {"id": "nw_mid", "start": [2600.0, 200.0], "end": [2600.0, 3800.0], "thickness_mm": 160.0, "load_bearing": False}
        ],
        "new_openings": [
            {"id": "op_4p", "kind": "sliding_door", "wall_id": "nw_mid", "offset_mm": 100.0, "width_mm": 2000.0, "height_mm": 2400.0, "style": "center_open", "panels": 4},
            {"id": "op_fold", "kind": "sliding_door", "wall_id": "nw_mid", "offset_mm": 2300.0, "width_mm": 1200.0, "height_mm": 2400.0, "style": "folding", "panels": 4},
        ],
        "items": [],
    }
    sp = var_dir / "state.json"
    sp.write_text(json.dumps(state), encoding="utf-8")
    rep = run_solve_check(sp)
    assert rep.ok
    svg_text = Path(rep.layout_svg_path).read_text(encoding="utf-8")
    assert 'id="demo_w_old"' not in svg_text
    assert 'id="op_4p_leaf4"' in svg_text
    assert 'id="op_fold_fold"' in svg_text
