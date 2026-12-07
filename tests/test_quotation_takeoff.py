"""Unit tests for Shanghai 2026 3-tier rate card and hardscape/material takeoff."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from hd.quotation.rate_card_sh import load_shanghai_rate_card
from hd.quotation.takeoff import compute_hardscape_and_material_takeoff
from hd.schema import (
    BaseShell,
    CabinetLOD200,
    Opening,
    PlacementSpec,
    RoomPoly,
    SceneItem,
    VariantState,
    Wall,
)
from hd.spatial.solver import ResolvedScene, load_scene, room_target_soffit_mm, solve_scene

REPO_ROOT = Path(__file__).resolve().parent.parent

EXPECTED_51_KEYS = {
    # Hardscape (1..16)
    "hs_wall_demo",
    "hs_wall_new",
    "hs_mep_plumb_elec",
    "hs_floor_leveling",
    "hs_waterproof",
    "hs_wall_ceil_putty",
    "hs_ceil_paint",
    "hs_wall_finish",
    "hs_ceil_gypsum_coffer",
    "hs_ceil_wet_flat",
    "hs_ceil_cove_trough",
    "hs_curtain_box",
    "hs_tile_lay_floor",
    "hs_tile_lay_wall",
    "hs_pipe_wrap",
    "hs_protection_clean",
    # Main Material (17..34)
    "mm_wood_parquet",
    "mm_skirting",
    "mm_wet_slab_tile",
    "mm_threshold_stone",
    "mm_window_sill_stone",
    "mm_interior_door",
    "mm_sliding_glass_door",
    "mm_shower_enclosure",
    "mm_fireplace_stone",
    "mm_fluted_wall_panel",
    "mm_toilet_unit",
    "mm_basin_faucet_set",
    "mm_shower_rain_set",
    "mm_kitchen_sink_faucet",
    "mm_downlight_cob",
    "mm_cove_led_strip",
    "mm_ac_linear_diffuser",
    "mm_switch_socket_pkg",
    # Millwork (35..51)
    "mw_base_wardrobe",
    "mw_base_bookcase_curio",
    "mw_base_kitchen_lower",
    "mw_base_wall_upper",
    "mw_base_tatami_platform",
    "mw_base_study_desk",
    "mw_base_vanity_cabinet",
    "mw_base_mirror_cabinet",
    "mw_add_fluted_door",
    "mw_add_roman_pilaster",
    "mw_add_pearl_back",
    "mw_add_luxury_stone_top",
    "mw_add_glass_brass_shelf",
    "mw_add_led_shelf_strip",
    "mw_add_blum_drawer",
    "mw_add_hinge_pull_upgrade",
    "mw_add_upholstered_pad",
}


def test_shanghai_rate_card_all_51_keys_and_tier_monotonicity() -> None:
    card = load_shanghai_rate_card()
    assert set(card.keys()) == EXPECTED_51_KEYS
    assert len(card) == 51

    for key, entry in card.items():
        assert entry.rate_key == key
        assert entry.title.strip()
        assert entry.category.strip()
        assert entry.unit in {"㎡", "m", "根", "樘", "套", "盏", "点位", "只", "扇"}
        std = entry.tiers["standard"].unit_total
        prem = entry.tiers["premium"].unit_total
        lux = entry.tiers["luxury"].unit_total
        assert 0.0 < std < prem < lux, f"Tier monotonicity failed for {key}: {std}, {prem}, {lux}"
        for tier_name in ("standard", "premium", "luxury"):
            assert entry.spec_notes[tier_name].strip(), f"Missing spec_note on {key}/{tier_name}"
        if entry.pillar == "hardscape" and key not in {"hs_ceil_paint", "hs_wall_finish"}:
            for tier_name in ("standard", "premium", "luxury"):
                assert entry.tiers[tier_name].main == 0.0, f"{key} should keep main=0 for clean half-pack"


def test_shanghai_rate_card_custom_json_override(tmp_path: Path) -> None:
    override_path = tmp_path / "custom_rates.json"
    override_path.write_text(
        json.dumps(
            {
                "rates": {
                    "hs_wall_finish": {
                        "title": "定制进口微水泥墙面",
                        "tiers": {"premium": {"labor": 70.0, "aux": 30.0, "main": 160.0}},
                        "spec_notes": {"premium": "上海老洋房微水泥样板工艺"},
                    },
                    "mm_interior_door": {
                        "tiers": {"luxury": [350.0, 90.0, 5560.0]},
                    },
                }
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    card = load_shanghai_rate_card(override_path)
    assert card["hs_wall_finish"].title == "定制进口微水泥墙面"
    assert card["hs_wall_finish"].tiers["premium"].unit_total == 260.0
    assert card["hs_wall_finish"].tiers["standard"].unit_total == 48.0
    assert card["hs_wall_finish"].spec_notes["premium"] == "上海老洋房微水泥样板工艺"
    assert card["mm_interior_door"].tiers["luxury"].unit_total == 6000.0

    with pytest.raises(FileNotFoundError):
        load_shanghai_rate_card(tmp_path / "nonexistent.json")

    bad_key_path = tmp_path / "bad_key.json"
    bad_key_path.write_text(json.dumps({"not_a_rate_key": {"title": "x"}}), encoding="utf-8")
    with pytest.raises(ValueError, match="unknown rate_key"):
        load_shanghai_rate_card(bad_key_path)


def _build_synthetic_scene(tmp_path: Path) -> ResolvedScene:
    """Build a 4-room synthetic flat: corridor + living + master bedroom + bathroom + kitchen."""
    # Layout (mm):
    # South row (y: 0..4000): corridor (x: 0..1600), living (x: 1800..6200), kitchen (x: 6400..9000)
    # North row (y: 4200..7600): bath (x: 0..2400), master bed (x: 2600..6200)
    walls = [
        Wall(id="w_s_corr", start=(0.0, -100.0), end=(1700.0, -100.0), thickness_mm=200.0, room_ids=["r_corr"]),
        Wall(id="w_s_liv", start=(1700.0, -100.0), end=(6300.0, -100.0), thickness_mm=200.0, room_ids=["r_liv"]),
        Wall(id="w_s_kit", start=(6300.0, -100.0), end=(9100.0, -100.0), thickness_mm=200.0, room_ids=["r_kit"]),
        Wall(id="w_w_ext", start=(-100.0, 0.0), end=(-100.0, 7600.0), thickness_mm=200.0, room_ids=["r_corr", "r_bath"]),
        Wall(id="w_e_kit", start=(9100.0, 0.0), end=(9100.0, 4000.0), thickness_mm=200.0, room_ids=["r_kit"]),
        Wall(id="w_n_kit", start=(6300.0, 4100.0), end=(9100.0, 4100.0), thickness_mm=200.0, room_ids=["r_kit"]),
        Wall(id="w_n_top", start=(0.0, 7700.0), end=(6200.0, 7700.0), thickness_mm=200.0, room_ids=["r_bath", "r_bed"]),
        Wall(id="w_e_bed", start=(6300.0, 4100.0), end=(6300.0, 7600.0), thickness_mm=200.0, room_ids=["r_bed"]),
        Wall(id="w_corr_liv", start=(1700.0, 0.0), end=(1700.0, 4000.0), thickness_mm=200.0, room_ids=["r_corr", "r_liv"]),
        Wall(id="w_liv_kit", start=(6300.0, 0.0), end=(6300.0, 4000.0), thickness_mm=200.0, room_ids=["r_liv", "r_kit"]),
        Wall(id="w_mid_h", start=(0.0, 4100.0), end=(6200.0, 4100.0), thickness_mm=200.0, room_ids=["r_corr", "r_liv", "r_bath", "r_bed"]),
        Wall(id="w_bath_bed", start=(2500.0, 4200.0), end=(2500.0, 7600.0), thickness_mm=200.0, room_ids=["r_bath", "r_bed"]),
        Wall(id="w_old_demo", start=(3000.0, 1000.0), end=(3000.0, 2500.0), thickness_mm=120.0, height_mm=2800.0, room_ids=["r_liv"]),
    ]
    openings = [
        Opening(id="d_entry_main", kind="door", wall_id="w_s_corr", offset_mm=350.0, width_mm=950.0, height_mm=2200.0),
        Opening(id="d_bath", kind="door", wall_id="w_mid_h", offset_mm=400.0, width_mm=800.0, height_mm=2100.0),
        Opening(id="d_bed", kind="door", wall_id="w_mid_h", offset_mm=3000.0, width_mm=850.0, height_mm=2100.0),
        Opening(id="sd_kit", kind="sliding_door", wall_id="w_liv_kit", offset_mm=1100.0, width_mm=1600.0, height_mm=2400.0),
        Opening(id="win_liv", kind="window", wall_id="w_s_liv", offset_mm=800.0, width_mm=2600.0, height_mm=2100.0, sill_mm=300.0),
        Opening(id="win_bed_bay", kind="window", wall_id="w_e_bed", offset_mm=600.0, width_mm=2000.0, height_mm=1900.0, sill_mm=450.0),
        Opening(id="win_bath", kind="window", wall_id="w_n_top", offset_mm=600.0, width_mm=600.0, height_mm=1200.0, sill_mm=1050.0),
    ]
    rooms = [
        RoomPoly(id="r_corr", name="玄关走廊", polygon=[(0, 0), (1600, 0), (1600, 4000), (0, 4000)]),
        RoomPoly(id="r_liv", name="客厅", polygon=[(1800, 0), (6200, 0), (6200, 4000), (1800, 4000)]),
        RoomPoly(id="r_kit", name="厨房", polygon=[(6400, 0), (9000, 0), (9000, 4000), (6400, 4000)]),
        RoomPoly(id="r_bath", name="主卫", polygon=[(0, 4200), (2400, 4200), (2400, 7600), (0, 7600)]),
        RoomPoly(id="r_bed", name="主卧", polygon=[(2600, 4200), (6200, 4200), (6200, 7600), (2600, 7600)]),
    ]
    base = BaseShell(
        project_name="synthetic_flat",
        ceiling_height_mm=2800.0,
        outer_boundary=[(-200, -200), (9200, -200), (9200, 4200), (6400, 4200), (6400, 7800), (-200, 7800)],
        walls=walls,
        openings=openings,
        fixed_obstacles=[],
        rooms=rooms,
    )
    abs_p = lambda x, y: PlacementSpec(mode="absolute", position_mm=(x, y, 0.0))
    items = [
        # Loose furniture (MUST be excluded from hardscape/material takeoff!)
        SceneItem(id="sofa_1", name="真皮三人沙发", category="sofa", room_id="r_liv", size_mm=(2200, 900, 820), placement=abs_p(4000, 2000)),
        SceneItem(id="table_1", name="茶几", category="table", room_id="r_liv", size_mm=(1200, 650, 420), placement=abs_p(4000, 1100)),
        SceneItem(id="chair_1", name="单椅", category="chair", room_id="r_liv", size_mm=(700, 700, 780), placement=abs_p(2600, 2000)),
        SceneItem(id="bed_1", name="主卧双人床", category="bed", room_id="r_bed", size_mm=(1800, 2100, 1050), placement=abs_p(4400, 6300)),
        SceneItem(id="desk_1", name="书桌", category="desk", room_id="r_bed", size_mm=(1200, 600, 750), placement=abs_p(3200, 4800)),
        # Built-in feature items & tall millwork
        SceneItem(id="fp_liv", name="冷翡翠壁炉", category="cabinet", room_id="r_liv", size_mm=(1400, 380, 2480), symbol="fireplace", placement=abs_p(2200, 3750)),
        SceneItem(id="fw_bed", name="胡桃木格栅护墙板", category="other", room_id="r_bed", size_mm=(3000, 50, 1200), symbol="feature_wall", placement=abs_p(4400, 7550)),
        SceneItem(id="wd_bed", name="通顶衣柜", category="wardrobe", room_id="r_bed", size_mm=(2000, 600, 2480), lod200=CabinetLOD200(door_count=4), placement=abs_p(2950, 6000)),
        SceneItem(id="pad_bay", name="飘窗软包地台", category="other", room_id="r_bed", size_mm=(650, 2000, 450), symbol="sill", placement=abs_p(5850, 5800)),
        # Plumbing & appliances
        SceneItem(id="sh_bath", name="主卫淋浴隔断", category="sanitary", room_id="r_bath", size_mm=(1600, 900, 2100), symbol="shower_3panel", placement=abs_p(1200, 7100)),
        SceneItem(id="wc_bath", name="智能马桶", category="sanitary", room_id="r_bath", size_mm=(380, 650, 760), placement=abs_p(400, 5800)),
        SceneItem(id="van_bath", name="双盆浴室柜", category="sanitary", room_id="r_bath", size_mm=(1700, 550, 820), placement=abs_p(1400, 4550)),
        SceneItem(id="sink_kit", name="厨房水槽柜", category="cabinet", room_id="r_kit", size_mm=(1600, 600, 850), symbol="sink_cabinet", placement=abs_p(7700, 3650)),
        SceneItem(id="app_fridge", name="嵌入式冰箱", category="appliance", room_id="r_kit", size_mm=(900, 600, 2400), placement=abs_p(8500, 500)),
    ]
    variant = VariantState(
        variant_id="v_synth",
        base_shell_path="base_shell.json",
        demolished_wall_ids=["w_old_demo"],
        new_walls=[Wall(id="w_new_part", start=(1800.0, 3000.0), end=(1800.0, 4000.0), thickness_mm=100.0, height_mm=2600.0, room_ids=["r_liv"])],
        items=items,
    )
    base_p = tmp_path / "base_shell.json"
    state_p = tmp_path / "state.json"
    base_p.write_text(base.model_dump_json(indent=2), encoding="utf-8")
    state_p.write_text(variant.model_dump_json(indent=2), encoding="utf-8")
    return solve_scene(load_scene(state_p))


def test_takeoff_synthetic_scene_doors_deductions_and_loose_exclusion(tmp_path: Path) -> None:
    scene = _build_synthetic_scene(tmp_path)
    lines = compute_hardscape_and_material_takeoff(scene)
    card = load_shanghai_rate_card()

    assert len({ln.line_id for ln in lines}) == len(lines)
    for ln in lines:
        assert ln.quantity > 0.001
        assert ln.formula.strip()
        assert ln.unit == card[ln.rate_key].unit
        assert ln.pillar in {"hardscape", "main_material"}

    by_key: dict[str, list] = {}
    for ln in lines:
        by_key.setdefault(ln.rate_key, []).append(ln)

    # Demolished + new wall + fallback pipe wrap (1 bath, 0 fixed_obstacles)
    assert by_key["hs_wall_demo"][0].quantity == pytest.approx(1.5 * 2.8, abs=0.02)
    assert by_key["hs_wall_new"][0].quantity == pytest.approx(1.0 * 2.6, abs=0.02)
    assert by_key["hs_pipe_wrap"][0].quantity == 1.0

    # Zero double-counted interior doors: d_bath -> r_bath, d_bed -> r_bed, d_entry_main excluded
    door_lines = by_key["mm_interior_door"]
    assert sum(ln.quantity for ln in door_lines) == 2.0
    assert {ln.room_id for ln in door_lines} == {"r_bath", "r_bed"}

    # Sliding glass door assigned solely to r_kit (kitchen > living)
    sl_lines = by_key["mm_sliding_glass_door"]
    assert len(sl_lines) == 1 and sl_lines[0].room_id == "r_kit"
    assert sl_lines[0].quantity == pytest.approx(1.6 * 2.4, abs=0.02)

    # Window sill stone: win_liv (2.6m) included; win_bed_bay covered by pad_bay -> excluded; win_bath -> excluded
    sill_lines = by_key["mm_window_sill_stone"]
    assert len(sill_lines) == 1 and sill_lines[0].room_id == "r_liv"
    assert sill_lines[0].quantity == pytest.approx(2.60, abs=0.02)

    # Positive wall deductions on both sides of shared walls/openings
    for rid in ("r_corr", "r_liv", "r_bed"):
        wf = next(ln for ln in by_key["hs_wall_finish"] if ln.room_id == rid)
        rpoly_len_m = (2 * (1.6 + 4.0)) if rid == "r_corr" else ((2 * (4.4 + 4.0)) if rid == "r_liv" else (2 * (3.6 + 3.4)))
        soffit_m = room_target_soffit_mm(wf.room_name, rid, scene.base_shell) / 1000.0
        assert wf.quantity < rpoly_len_m * soffit_m

    # Feature items & sanitary fixtures (including 2-basin vanity w=1700 >= 1650)
    assert by_key["mm_fireplace_stone"][0].quantity == 1.0
    assert by_key["mm_fluted_wall_panel"][0].quantity == pytest.approx(3.0 * 1.2, abs=0.02)
    assert by_key["mm_shower_enclosure"][0].quantity == pytest.approx(1.6 * 2.1, abs=0.02)
    assert by_key["mm_shower_rain_set"][0].quantity == 1.0
    assert by_key["mm_toilet_unit"][0].quantity == 1.0
    assert by_key["mm_basin_faucet_set"][0].quantity == 2.0
    assert by_key["mm_kitchen_sink_faucet"][0].quantity == 1.0

    # Strict exclusion of loose furniture
    loose_ids = {"sofa_1", "table_1", "chair_1", "bed_1", "desk_1"}
    referenced_ids = {sid for ln in lines for sid in ln.source_ids}
    assert loose_ids.isdisjoint(referenced_ids)


def test_takeoff_project_01_v1_default_invariants() -> None:
    state_path = REPO_ROOT / "projects" / "project_01" / "variants" / "v1_default" / "state.json"
    scene = solve_scene(load_scene(state_path))
    lines = compute_hardscape_and_material_takeoff(scene)
    card = load_shanghai_rate_card()

    assert len(lines) >= 80
    assert len({ln.line_id for ln in lines}) == len(lines)
    for ln in lines:
        assert ln.quantity > 0.001
        assert ln.formula.strip()
        assert ln.rate_key in card
        assert ln.pillar in {"hardscape", "main_material"}
        assert ln.unit == card[ln.rate_key].unit

    # Zero double-counted interior doors across all 14 rooms (exact 6 interior doors)
    door_lines = [ln for ln in lines if ln.rate_key == "mm_interior_door"]
    seen_door_ids: list[str] = [sid for ln in door_lines for sid in ln.source_ids]
    assert len(seen_door_ids) == len(set(seen_door_ids)) == 6
    assert sum(ln.quantity for ln in door_lines) == 6.0
    assert "d_entry_main" not in seen_door_ids and "d_entry_sub" not in seen_door_ids
    assert {ln.room_id for ln in door_lines} == {
        "r_bed_se",
        "r_bath_se",
        "r_bed_master",
        "r_bath_master",
        "r_bed_nw",
        "r_bath_pub",
    }

    # Zero double-counted threshold stones or window sills
    for rk in ("mm_threshold_stone", "mm_window_sill_stone", "mm_sliding_glass_door"):
        sids = [sid for ln in lines if ln.rate_key == rk for sid in ln.source_ids]
        assert len(sids) == len(set(sids)), f"Duplicate opening attribution on {rk}: {sids}"

    # Bay platform in r_bed_nw suppresses window sill stone; r_bed_master east window emits 3.20m sill stone
    sill_by_room = {ln.room_id: ln.quantity for ln in lines if ln.rate_key == "mm_window_sill_stone"}
    assert "r_bed_nw" not in sill_by_room
    assert sill_by_room["r_bed_master"] == pytest.approx(3.20, abs=0.02)

    # Positive wall deductions in dry rooms with doors/windows/wardrobes
    from shapely.geometry import Polygon

    rpoly_map = {r.id: Polygon(r.polygon) for r in scene.rooms}
    for ln in lines:
        if ln.rate_key == "hs_wall_finish":
            perim_m = rpoly_map[ln.room_id].length / 1000.0
            soffit_m = room_target_soffit_mm(ln.room_name, ln.room_id, scene.base_shell) / 1000.0
            assert ln.quantity < perim_m * soffit_m, f"Expected wall deduction in {ln.room_id}"

    # Key architectural & MEP quantities on project_01
    key_totals: dict[str, float] = {}
    for ln in lines:
        key_totals[ln.rate_key] = round(key_totals.get(ln.rate_key, 0.0) + ln.quantity, 2)
    assert key_totals["hs_wall_new"] == pytest.approx(12.64, abs=0.05)
    assert key_totals["hs_pipe_wrap"] == 4.0
    assert key_totals["mm_fireplace_stone"] == 1.0
    assert key_totals["mm_fluted_wall_panel"] == pytest.approx(4.83, abs=0.05)
    assert key_totals["mm_toilet_unit"] == 3.0
    assert key_totals["mm_shower_rain_set"] == 3.0
    assert key_totals["mm_basin_faucet_set"] == 3.0
    assert key_totals["hs_ceil_cove_trough"] > 10.0
    assert key_totals["mm_cove_led_strip"] == pytest.approx(key_totals["hs_ceil_cove_trough"], abs=0.01)
    assert key_totals["hs_curtain_box"] > 10.0

    # Strict exclusion of all loose furniture (sofa / bed / chair / table / desk)
    loose_item_ids = {
        it.id for it in scene.items if it.category in {"sofa", "bed", "chair", "table", "desk"}
    }
    assert loose_item_ids, "Expected loose furniture in project_01"
    all_source_ids = {sid for ln in lines for sid in ln.source_ids}
    assert loose_item_ids.isdisjoint(all_source_ids)
