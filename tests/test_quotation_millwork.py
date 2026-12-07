"""Unit tests for custom millwork projection takeoff, craft/hardware/stone add-ons, and LOD-350 factory sheet cost audit."""

from __future__ import annotations

from pathlib import Path

import pytest

from hd.quotation.millwork_takeoff import compute_millwork_takeoff
from hd.schema import (
    BaseShell,
    CabinetLOD200,
    MillworkBaySpec,
    PlacementSpec,
    RoomPoly,
    SceneItem,
    Transform3D,
    VariantState,
)
from hd.spatial.solver import ResolvedScene, load_scene, solve_scene

REPO_ROOT = Path(__file__).resolve().parent.parent
PROJECT_01_STATE = REPO_ROOT / "projects" / "project_01" / "variants" / "v1_default" / "state.json"

CANONICAL_RATE_UNITS: dict[str, str] = {
    "mw_base_wardrobe": "㎡",
    "mw_base_bookcase_curio": "㎡",
    "mw_base_kitchen_lower": "㎡",
    "mw_base_wall_upper": "㎡",
    "mw_base_tatami_platform": "㎡",
    "mw_base_study_desk": "m",
    "mw_base_vanity_cabinet": "m",
    "mw_base_mirror_cabinet": "㎡",
    "mw_add_fluted_door": "㎡",
    "mw_add_roman_pilaster": "根",
    "mw_add_pearl_back": "㎡",
    "mw_add_luxury_stone_top": "m",
    "mw_add_glass_brass_shelf": "m",
    "mw_add_led_shelf_strip": "m",
    "mw_add_blum_drawer": "只",
    "mw_add_hinge_pull_upgrade": "扇",
    "mw_add_upholstered_pad": "㎡",
}


def _make_synthetic_scene(items: list[SceneItem]) -> ResolvedScene:
    poly = [(0.0, 0.0), (5000.0, 0.0), (5000.0, 4000.0), (0.0, 4000.0)]
    rooms = [
        RoomPoly(id="r_dining", name="餐厅", polygon=poly),
        RoomPoly(id="r_bath", name="主卫", polygon=poly),
        RoomPoly(id="r_study", name="书房", polygon=poly),
    ]
    base = BaseShell(outer_boundary=poly, rooms=rooms)
    variant = VariantState(variant_id="v_synth", base_shell_path="base.json", items=items)
    return ResolvedScene(
        state_path=Path("/nonexistent/synthetic_state.json"),
        base_shell_path=Path("/nonexistent/base.json"),
        base_shell=base,
        variant=variant,
        active_walls=[],
        demolished_walls=[],
        active_openings=[],
        rooms=rooms,
        items=items,
    )


def _abs_placement(z_mm: float = 0.0) -> PlacementSpec:
    return PlacementSpec(mode="absolute", position_mm=(1000.0, 1000.0, z_mm))


def test_synthetic_millwork_bays_mirror_tatami_sill_and_loose_exclusion() -> None:
    items = [
        # 1. Stacked MillworkBaySpec water-bar sideboard (drawers + backlit stone open_niche + upper_doors)
        SceneItem(
            id="cab_synth_waterbar",
            name="西厨水吧高柜",
            category="cabinet",
            room_id="r_dining",
            size_mm=(1800.0, 560.0, 2400.0),
            placement=_abs_placement(),
            computed_transform=Transform3D(x_mm=1000.0, y_mm=1000.0, z_mm=0.0),
            lod200=CabinetLOD200(
                door_count=3,
                bays=[
                    MillworkBaySpec(kind="drawers", height_mm=760.0),
                    MillworkBaySpec(kind="open_niche", height_mm=540.0, backlit=True, stone_backsplash=True),
                    MillworkBaySpec(kind="upper_doors", height_mm=1000.0, depth_mm=350.0, door_count=4),
                ],
            ),
        ),
        # 2. Standalone MillworkBaySpec(kind="mirror_cabinet")
        SceneItem(
            id="cab_synth_mirror",
            name="独立定制镜柜",
            category="cabinet",
            room_id="r_bath",
            size_mm=(1200.0, 155.0, 920.0),
            placement=_abs_placement(1100.0),
            computed_transform=Transform3D(x_mm=1000.0, y_mm=500.0, z_mm=1100.0),
            lod200=CabinetLOD200(
                door_count=2,
                bays=[MillworkBaySpec(kind="mirror_cabinet", height_mm=920.0, depth_mm=155.0, door_count=2)],
            ),
        ),
        # 3. Cushioned bay-window bench (included) vs narrow stone window sill (excluded)
        SceneItem(
            id="bay_synth_bench",
            name="书房飘窗软包坐榻",
            category="other",
            room_id="r_study",
            size_mm=(2000.0, 650.0, 450.0),
            placement=_abs_placement(),
            symbol="sill",
        ),
        SceneItem(
            id="sill_narrow_stone",
            name="普通窗台石",
            category="other",
            room_id="r_study",
            size_mm=(2000.0, 60.0, 500.0),
            placement=_abs_placement(),
            symbol="sill",
        ),
        # 4. Loose furniture with asset_id (MUST BE EXCLUDED even though category == "cabinet")
        SceneItem(
            id="loose_sideboard",
            name="成品餐边斗柜",
            category="cabinet",
            room_id="r_dining",
            size_mm=(1600.0, 450.0, 820.0),
            placement=_abs_placement(),
            asset_id="om_sideboard_walnut",
        ),
    ]
    scene = _make_synthetic_scene(items)
    cabinets, lines = compute_millwork_takeoff(scene)
    by_id = {c.item_id: c for c in cabinets}

    assert "loose_sideboard" not in by_id
    assert "sill_narrow_stone" not in by_id
    assert set(by_id) == {"cab_synth_waterbar", "cab_synth_mirror", "bay_synth_bench"}

    wb = by_id["cab_synth_waterbar"]
    assert wb.base_rate_key == "mw_base_bookcase_curio"
    assert wb.projection_area_m2 == pytest.approx(round(1.8 * 2.4, 2))
    assert wb.elevation_svg_rel == "../06_全屋定制柜2D立面展开图/r_dining_elevations.svg"
    wb_addons = {a.rate_key: a for a in wb.addons}
    assert wb_addons["mw_add_blum_drawer"].quantity == 3.0
    assert wb_addons["mw_add_luxury_stone_top"].quantity == pytest.approx(1.80)
    assert wb_addons["mw_add_led_shelf_strip"].quantity == pytest.approx(1.80)
    assert wb_addons["mw_add_hinge_pull_upgrade"].quantity == 4.0

    mir = by_id["cab_synth_mirror"]
    assert mir.base_rate_key == "mw_base_mirror_cabinet"
    assert mir.projection_area_m2 == pytest.approx(round(1.2 * 0.92, 2))
    mir_addons = {a.rate_key: a for a in mir.addons}
    assert mir_addons["mw_add_led_shelf_strip"].quantity == pytest.approx(round(2.0 * (1.2 + 0.92), 2))
    assert mir_addons["mw_add_hinge_pull_upgrade"].quantity == 2.0

    bay = by_id["bay_synth_bench"]
    assert bay.base_rate_key == "mw_base_tatami_platform"
    assert bay.projection_kind == "horizontal_wd"
    assert bay.projection_area_m2 == pytest.approx(1.30)
    bay_addons = {a.rate_key: a for a in bay.addons}
    assert bay_addons["mw_add_upholstered_pad"].quantity == pytest.approx(1.30)

    for ln in lines:
        assert ln.pillar == "millwork"
        assert CANONICAL_RATE_UNITS[ln.rate_key] == ln.unit
        assert len(ln.source_ids) == 1 and ln.source_ids[0] in by_id


def test_unknown_room_id_raises_loud_value_error() -> None:
    bad_item = SceneItem(
        id="cab_bad_room",
        name="未知房间衣柜",
        category="wardrobe",
        room_id="r_ghost",
        size_mm=(1200.0, 600.0, 2400.0),
        placement=_abs_placement(),
    )
    scene = _make_synthetic_scene([bad_item])
    with pytest.raises(ValueError, match="r_ghost"):
        compute_millwork_takeoff(scene)


def test_project_01_millwork_takeoff_scope_addons_and_lod350_factory_audit() -> None:
    scene = solve_scene(load_scene(PROJECT_01_STATE))
    cabinets, lines = compute_millwork_takeoff(scene)
    by_id = {c.item_id: c for c in cabinets}

    # 1. Loose furniture with asset_id & non-millwork items MUST NOT be double-billed
    excluded_ids = {
        "cab_master_tv",
        "cab_nw_tv",
        "cab_master_ns_l",
        "cab_master_ns_r",
        "cab_nw_ns_r",
        "desk_nw",
        "bed_master",
        "bed_nw",
        "sofa_living_w",
        "sofa_living_e",
        "table_dining",
        "san_mbath_wc",
        "san_pub_wc",
        "san_se_wc",
        "san_mbath_shower",
        "cab_living_fireplace",
        "panel_mb_headboard",
        "sill_mb_east",
        "app_kit_fridge",
        "app_laundry_1",
        "cab_walkin_n_filler",
    }
    assert excluded_ids.isdisjoint(set(by_id))
    for item in scene.items:
        if item.asset_id:
            assert item.id not in by_id, f"Loose asset item {item.id} ({item.asset_id}) leaked into millwork takeoff"

    # 2. Living center hero bookcase (`cab_living_book_center`): full craft add-ons + LOD-350 factory sheet audit
    hero = by_id["cab_living_book_center"]
    assert hero.base_rate_key == "mw_base_bookcase_curio"
    assert hero.projection_area_m2 == pytest.approx(round((2146.0 * 2480.0) / 1e6, 2))
    assert hero.elevation_svg_rel == "../06_全屋定制柜2D立面展开图/r_living_elevations.svg"
    hero_addons = {a.rate_key: a for a in hero.addons}
    assert hero_addons["mw_add_pearl_back"].quantity == pytest.approx(round(2.146 * 1.65, 2))
    assert hero_addons["mw_add_glass_brass_shelf"].quantity == pytest.approx(round(3.0 * 2.146, 2))
    assert hero_addons["mw_add_fluted_door"].quantity == pytest.approx(round(2.146 * 0.62, 2))
    assert hero_addons["mw_add_roman_pilaster"].quantity == 2.0
    assert hero_addons["mw_add_led_shelf_strip"].quantity == pytest.approx(round(4.0 * 2.146, 2))
    assert hero_addons["mw_add_hinge_pull_upgrade"].quantity == 4.0

    for liv_id in ("cab_living_book_center", "cab_living_curio_w", "cab_living_curio_e", "cab_living_south_w", "cab_living_south_e"):
        ref = by_id[liv_id].factory_sheet_ref
        assert ref is not None, f"Expected LOD-350 factory_sheet_ref on {liv_id}"
        assert int(ref["nested_sheets_1220x2440"]) >= 3  # type: ignore[arg-type]
        assert 20.0 <= float(ref["utilization_pct"]) <= 100.0  # type: ignore[arg-type]
        assert float(ref["board_18_25_m2"]) > 2.0  # type: ignore[arg-type]
        assert float(ref["edge_band_m"]) > 5.0  # type: ignore[arg-type]
        assert int(ref["hinges"]) >= 4  # type: ignore[arg-type]
        assert float(ref["est_factory_cost_rmb"]) >= 1200.0  # type: ignore[arg-type]

    # 3. Kitchen, west-kitchen dining water-bar, and all 3 bathroom vanities + paired mirror cabinets
    for stone_cab_id in ("cab_kit_west", "cab_kit_north", "cab_dining_s", "cab_dining_n", "san_mbath_vanity", "san_pub_vanity", "san_se_vanity"):
        cab = by_id[stone_cab_id]
        stone_add = {a.rate_key: a for a in cab.addons}
        assert "mw_add_luxury_stone_top" in stone_add, f"Expected luxury stone top on {stone_cab_id}"
        assert stone_add["mw_add_luxury_stone_top"].quantity == pytest.approx(round(cab.width_mm / 1000.0, 2))

    for van_id in ("san_mbath_vanity", "san_pub_vanity", "san_se_vanity"):
        van = by_id[van_id]
        assert van.base_rate_key == "mw_base_vanity_cabinet"
        assert van.projection_area_m2 == pytest.approx(round(van.width_mm / 1000.0, 2))
        van_add = {a.rate_key: a for a in van.addons}
        assert "mw_add_fluted_door" in van_add

        mir = by_id[f"{van_id}_mirror"]
        assert mir.base_rate_key == "mw_base_mirror_cabinet"
        assert mir.projection_area_m2 == pytest.approx(round((van.width_mm / 1000.0) * 0.92, 2))
        mir_add = {a.rate_key: a for a in mir.addons}
        assert mir_add["mw_add_led_shelf_strip"].quantity == pytest.approx(round(2.0 * (van.width_mm / 1000.0 + 0.92), 2))

    # 4. Tatami suite, integrated study desk, study wall cabinet, and NW bay cushion bench
    tat = by_id["bed_se_tatami"]
    assert tat.base_rate_key == "mw_base_tatami_platform" and tat.projection_kind == "horizontal_wd"
    tat_add = {a.rate_key: a for a in tat.addons}
    assert tat_add["mw_add_upholstered_pad"].quantity == pytest.approx(round(((1650.0 + 2410.0) / 1000.0) * 0.58, 2))
    assert tat_add["mw_add_blum_drawer"].quantity == 3.0

    desk = by_id["desk_se"]
    assert desk.base_rate_key == "mw_base_study_desk"
    assert desk.projection_area_m2 == pytest.approx(round(desk.width_mm / 1000.0, 2))
    assert {a.rate_key: a for a in desk.addons}["mw_add_blum_drawer"].quantity == 2.0

    assert by_id["wallcab_se_study"].base_rate_key == "mw_base_wall_upper"
    assert by_id["platform_nw_bay"].base_rate_key == "mw_base_tatami_platform"
    assert "mw_add_upholstered_pad" in {a.rate_key for a in by_id["platform_nw_bay"].addons}

    # 5. RawTakeoffLine 1-to-1 integrity, canonical rate_keys & units, unique line_ids, and rate-card pricing match
    from hd.quotation.engine import assemble_project_quotation
    from hd.quotation.rate_card_sh import load_shanghai_rate_card

    rate_card = load_shanghai_rate_card()
    line_ids = [ln.line_id for ln in lines]
    assert len(line_ids) == len(set(line_ids))
    expected_line_count = sum(1 + len(c.addons) for c in cabinets)
    assert len(lines) == expected_line_count
    for ln in lines:
        assert ln.pillar == "millwork"
        assert ln.rate_key in CANONICAL_RATE_UNITS
        assert ln.rate_key in rate_card
        assert ln.unit == CANONICAL_RATE_UNITS[ln.rate_key] == rate_card[ln.rate_key].unit
        assert ln.quantity > 0.0
        assert len(ln.source_ids) == 1 and ln.source_ids[0] in by_id

    rooms_meta = [(r.id, r.name, 10.0) for r in scene.rooms]
    quote = assemble_project_quotation(
        scene.variant.variant_id,
        scene.variant.style.palette_name,
        160.0,
        rooms_meta,
        rate_card,
        [],
        cabinets,
        lines,
        active_tier="premium",
    )
    assert len(quote.cabinets) == len(cabinets)
    assert quote.millwork_base_total > 50_000.0
    assert quote.millwork_addon_total > 20_000.0
    for row in quote.cabinets:
        assert row.base_cost == pytest.approx(round(row.projection_area_m2 * row.base_unit_price, 2), abs=0.05)


def test_millwork_takeoff_passes_arch_guard() -> None:
    import importlib.util

    guard_path = REPO_ROOT / "scripts" / "arch_guard.py"
    spec = importlib.util.spec_from_file_location("arch_guard", guard_path)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)

    target = REPO_ROOT / "src" / "hd" / "quotation" / "millwork_takeoff.py"
    violations = mod.check_file(target, check_line_limit=True)
    assert violations == []
    assert len(target.read_text(encoding="utf-8").splitlines()) <= 275
